# ==============================================================================
# _audio_effects.py - Pro Silky-Soft Mastering Engine + Phase-Safe Karaoke
# ==============================================================================
# Signature: Zero sharpness, velvety analog softness, deep tight mono sub-bass.
# FFmpeg 6 & 7 compatible | 32-bit float | Tanh Soft-Clip | Single-pass Analysis
# ==============================================================================

import asyncio
from collections import OrderedDict
import os
import re

# Studio menu effects: (key, label, ffmpeg filter)
# Tuned to stay smooth & non-fatiguing even when active.
STUDIO_EFFECTS = [
    ("reverb",     "🏛 Reverb",       "aecho=0.85:0.82:30|58|92|135|180:0.30|0.24|0.18|0.12|0.07,lowpass=f=9500"),
    ("bass",       "🔊 Bass Boost",   "equalizer=f=55:t=q:w=1.0:g=5.5,equalizer=f=105:t=q:w=1.2:g=1.6"),
    ("echo",       "🌀 Echo",         "aecho=0.82:0.88:420|840:0.30|0.16,lowpass=f=10000"),
    ("vocal",      "🎤 Vocal Boost",  "equalizer=f=220:t=q:w=1.2:g=-1.2,equalizer=f=1200:t=q:w=1.1:g=2.2,equalizer=f=2400:t=q:w=1.3:g=2.5"),
    ("treble",     "✨ Treble Boost", "treble=g=3.5:f=5500:w=0.7"),
    ("nightcore",  "⚡ Nightcore",    "asetrate=60000,aresample=48000"),
    ("slowed",     "🐌 Slowed",       "asetrate=40800,aresample=48000"),
    ("8d",         "🎧 8D Audio",     "apulsator=hz=0.125:amount=0.85:width=1,aecho=0.85:0.85:25|50:0.20|0.12"),
    ("pitch_up",   "⬆️ Pitch Up",     "asetrate=50880,aresample=48000,atempo=0.9434"),
    ("pitch_down", "⬇️ Pitch Down",   "asetrate=45120,aresample=48000,atempo=1.0638"),
]
_FILTERS = {k: f for k, _, f in STUDIO_EFFECTS}
LABELS = {k: l for k, l, _ in STUDIO_EFFECTS}

# Mutually exclusive effects
EXCLUSIVE = [{"nightcore", "slowed", "pitch_up", "pitch_down"}]

# Phase-Safe 2-Band Studio Karaoke:
# Keeps sub-bass (<160Hz) full & mono, attenuates center vocals (>160Hz) cleanly.
_KARAOKE = (
    "asplit[k_hi][k_lo];"
    "[k_hi]highpass=f=160:p=2,stereotools=mlev=0.05:slev=1.25[kv];"
    "[k_lo]lowpass=f=160:p=2,pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1[kl];"
    "[kv][kl]amix=inputs=2:normalize=0"
)

# 2-Band Pro Stereo Mastering:
# Tight mono sub-bass (<115Hz) for deep punch + smooth widened highs (>115Hz).
_PRO_STEREO = (
    "asplit[ms_hi][ms_lo];"
    "[ms_hi]highpass=f=115:p=2,stereotools=mlev=1.0:slev=1.15[mh];"
    "[ms_lo]lowpass=f=115:p=2,pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1[ml];"
    "[mh][ml]amix=inputs=2:normalize=0"
)


# ---- Silky-Soft Zero-Sharpness Mastering Base Chain --------------------------
def _base_chain(kick_db: float) -> str:
    parts = [
        "aformat=sample_fmts=fltp:channel_layouts=stereo",  # 32-bit float internal headroom
        "highpass=f=28:p=2",                                # Clean subsonic & DC-offset cut
    ]
    if kick_db >= 0.3:
        # Deep, rounded adaptive sub-kick punch
        parts.append(f"equalizer=f=56:t=q:w=1.1:g={kick_db:.1f}")
        if kick_db >= 1.2:
            parts.append(f"equalizer=f=100:t=q:w=1.4:g={kick_db * 0.25:.1f}")
    parts += [
        "equalizer=f=165:t=q:w=1.3:g=0.8",                  # Subtle analog warmth & body
        "equalizer=f=260:t=q:w=1.2:g=-1.3",                 # Clear boxiness/mud without thinning
        "equalizer=f=4000:t=q:w=1.6:g=-1.2",                # Eliminate ear-fatiguing sharpness
        "equalizer=f=6600:t=q:w=1.8:g=-2.0",                # Silky de-essing (zero harsh s/sh)
        "treble=g=-1.6:f=9500:w=0.6",                       # Velvety analog top-end softness
        "lowpass=f=15500:p=1",                              # Gentle 6dB/oct roll-off (no Opus hiss)
    ]
    return ",".join(parts)


TARGET_I = -16.0            # Apple Music Sound Check standard
TARGET_TP = -2.0            # True-peak ceiling (extra headroom for Telegram Opus)
GAIN_MIN_DB = -12.0         # Safety clamp for extreme files
GAIN_MAX_DB = 12.0

# Ultra-smooth mastering glue compressor (soft knee=6, zero pumping)
_GLUE = "acompressor=threshold=-18dB:ratio=1.35:attack=30:release=180:knee=6:makeup=1"

# Analog Tanh Soft-Clipper: rounds off sharp digital transients into silky warmth
_SOFT_CLIP = "asoftclip=type=tanh:threshold=0.92"

# Fallback dynamic loudness when effects are active or pre-analysis unavailable
_NORMALIZE = f"loudnorm=I={TARGET_I:g}:TP={TARGET_TP:g}:LRA=15,aresample=48000"

# Adaptive Soft-Clipping (ASC) Limiter: gentle attack/release for zero harshness
_LIMITER = "alimiter=limit=0.82:attack=8:release=220:asc=1:asc_level=0.6:level=disabled"

# Smooth 0.4s fade-in to prevent abrupt transient clicks on start/seek
_FADE_IN = "afade=t=in:st=0:d=0.4"

KICK_MAX_DB = 3.2           # Max adaptive punch for light/vintage tracks
KICK_DEFAULT_DB = 1.0       # Default when analysis is skipped
ANALYZE_TIMEOUT = 5.0       # Max seconds to wait before playback
CACHE_MAX_SIZE = 500

# LRU cache: path -> {"kick": float (dB), "ln": float | None (Sound Check gain dB)}
_cache: OrderedDict[str, dict] = OrderedDict()
_running: dict[str, asyncio.Task] = {}


# ---- Resampler (swr + psychoacoustic Shibata dither; avoids soxr EOF hang) ---
def _resampler() -> str:
    return "aresample=48000:resampler=swr:dither_method=shibata"


# ---- Background Single-Pass Track Analysis (lowest CPU priority, 1 thread) ---
async def _ffmpeg_stderr(args: list[str], timeout: float) -> str:
    args = [args[0], "-threads", "1", *args[1:]]
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
        preexec_fn=lambda: os.setpriority(os.PRIO_PROCESS, 0, 19),
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout)
    except BaseException:
        try:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
        raise
    return err.decode(errors="ignore")


async def _measure_track(path: str, timeout: float) -> tuple[float, float | None]:
    """Single-pass measurement of both sub-bass profile and EBU R128 loudness."""
    graph = (
        "[0:a]asplit=3[s_lo][s_al][s_ln];"
        "[s_lo]aformat=channel_layouts=mono,lowpass=f=105,lowpass=f=105,"
        "astats=measure_overall=RMS_level:measure_perchannel=none[lo];"
        "[s_al]aformat=channel_layouts=mono,"
        "astats=measure_overall=RMS_level:measure_perchannel=none[al];"
        f"[s_ln]{_base_chain(KICK_DEFAULT_DB)},ebur128=peak=true[ln]"
    )
    err = await _ffmpeg_stderr(
        [
            "ffmpeg", "-nostdin", "-hide_banner", "-i", path, "-vn",
            "-filter_complex", graph,
            "-map", "[lo]", "-f", "null", "-",
            "-map", "[al]", "-f", "null", "-",
            "-map", "[ln]", "-f", "null", "-",
        ],
        timeout,
    )

    # 1. Kick ratio from the two astats instances
    levels = {
        int(n): float(v)
        for n, v in re.findall(
            r"Parsed_astats_(\d+).*?RMS level dB: (-?[\d.]+|-inf)",
            err.replace("\n", " "),
        )
        if v != "-inf"
    }
    if len(levels) == 2:
        low, full = (levels[k] for k in sorted(levels))
        kick = round(max(0.0, min(KICK_MAX_DB, (-6.0 - (low - full)) * 0.45)), 1)
    else:
        kick = KICK_DEFAULT_DB

    # 2. Integrated loudness & true peak from ebur128
    ln = None
    summary = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    mi = re.search(r"I:\s+(-?[\d.]+) LUFS", summary)
    mp = re.search(r"True peak:\s+Peak:\s+(-?[\d.]+) dBFS", summary)
    if mi and mp:
        loud, peak = float(mi.group(1)), float(mp.group(1))
        if loud >= -60:
            kick_delta = max(0.0, (kick - KICK_DEFAULT_DB) * 0.35)
            raw_gain = min(TARGET_I - loud, TARGET_TP - (peak + kick_delta))
            ln = round(max(GAIN_MIN_DB, min(GAIN_MAX_DB, raw_gain)), 2)

    return kick, ln


async def _analyze(path: str) -> None:
    kick, ln = KICK_DEFAULT_DB, None
    try:
        kick, ln = await _measure_track(path, ANALYZE_TIMEOUT)
    except asyncio.CancelledError:
        raise
    except Exception:
        pass
    _cache[path] = {"kick": kick, "ln": ln}
    _cache.move_to_end(path)
    while len(_cache) > CACHE_MAX_SIZE:
        _cache.popitem(last=False)


async def analyze(path: str | None) -> None:
    """Pre-analyzes track loudness & bass profile (cached per path, non-blocking)."""
    if not path or "://" in path:
        return
    if path in _cache:
        _cache.move_to_end(path)
        return
    task = _running.get(path)
    if task is None:
        task = asyncio.create_task(_analyze(path))
        _running[path] = task
        task.add_done_callback(lambda _t, p=path: _running.pop(p, None))
    try:
        await asyncio.wait_for(asyncio.shield(task), ANALYZE_TIMEOUT + 0.5)
    except Exception:
        pass


def kick_for(path: str | None) -> float:
    """Returns cached adaptive kick boost (dB) or default."""
    info = _cache.get(path) if path else None
    return info["kick"] if info else KICK_DEFAULT_DB


def _sound_check(path: str | None) -> str | None:
    """Returns linear Sound Check gain filter for transparent, pump-free loudness."""
    info = _cache.get(path) if path else None
    gain = info.get("ln") if info else None
    if gain is None:
        return None
    return f"volume={gain:+.2f}dB,aresample=48000"


def toggle(effects: set, key: str) -> bool:
    """Toggles an effect in the chat's active set, enforcing exclusions."""
    if key in effects:
        effects.discard(key)
        return False
    for group in EXCLUSIVE:
        if key in group:
            effects -= group
    effects.add(key)
    return True


def build_filter(effects: set | None, path: str | None = None) -> str | None:
    """Builds the complete FFmpeg silky-soft mastering + studio/karaoke filtergraph."""
    effects = effects or set()
    parts = [_base_chain(kick_for(path))]
    if "karaoke" in effects:
        parts.append(_KARAOKE)
    parts.extend(_FILTERS[k] for k, _, _ in STUDIO_EFFECTS if k in effects)
    if "karaoke" not in effects:
        parts.append(_PRO_STEREO)
    parts.append(_GLUE)
    parts.append(_SOFT_CLIP)
    parts.append((not effects and _sound_check(path)) or _NORMALIZE)
    parts.append(_LIMITER)
    parts.append(_FADE_IN)
    return ",".join(parts).replace("aresample=48000", _resampler())