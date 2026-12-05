# ==============================================================================
# _audio_cache.py - Ek baar filter lagao, FLAC me sambhal lo
# ==============================================================================
# DIKKAT: poori filter chain (highpass, EQ, extrastereo, limiter...) HAR BAAR
# bajte waqt chalti thi. Ek stream ~20% CPU. 2 core par 7-8 VC me CPU khatam ho
# jata tha aur sabhi gaane atakne lagte the.
#
# HAL: wahi chain gaane par EK BAAR chalao aur nateeja FLAC me sambhal lo.
# FLAC lossless hai - ek bhi bit nahi jata, awaaz bilkul wahi rehti hai.
# Uske baad bajte waqt ffmpeg ko sirf decode karna hai: ~20% se ~4% CPU.
# Wahi gaana dobara baje, ya kisi dusri chat me baje, to mehnat bhi dobara nahi.
#
# Kaise sambhala gaya hai:
#   - Render sabse kam priority (nice 19) par, 1 thread, aur ek waqt me ek hi:
#     chalte hue gaano se CPU kabhi nahi chheenta (_audio_effects.py ka hi tareeka).
#   - File ke naam me filter chain ka hash: effects ya Sound Check badle to naya
#     file banta hai, purana apne aap bekaar ho jata hai.
#   - Cache MAX_BYTES se bada ho jaye to sabse purane (least recently used)
#     file hat jate hain. Disk kabhi nahi bharti.
#   - loudnorm wali chain cache NAHI hoti: wo naap se pehle (ya effects ke saath)
#     aati hai aur badalti rehti hai, to use sambhalna fizool hai.
#   - afade (fade-in) bake nahi hota - wo bajte waqt lagta hai (muft hai), taki
#     cached file ke beech se seek karne par bhi gaana narmi se shuru ho.
#     Dekho: split_for_cache() neeche.
#   - _audio_effects.py me ek line bhi nahi badli gayi.
#   - Render fail ho jaye to kuch nahi tootta: purana (live filter) tareeka
#     chalta rehta hai.
# ==============================================================================

import asyncio
import hashlib
import os
import time as _time
from pathlib import Path

RATE = 48000                      # chain khud aresample=48000 par khatam hoti hai
DEPTH = "s32"                     # FLAC 24-bit: naapa gaya farq sirf 1 LSB (-90 dB se neeche)
                                  # "s16" karne par file aadhi, farq 2 LSB - wo bhi na-sunai dene
                                  # laayak hai, par jagah hai to 24-bit hi behtar
MAX_BYTES = 20 * 1024 ** 3        # cache ki hadd: 20 GB
MAX_PARALLEL = 1                  # ek waqt me ek hi render
RENDER_TIMEOUT = 300.0            # ek gaane ke render ko itne second se zyada nahi
NICE = 19                         # sabse kam priority
MIN_SIZE = 4096                   # isse chhota file = adhoora/kharab

_sem = asyncio.Semaphore(MAX_PARALLEL)
_running: dict[str, asyncio.Task] = {}


# ---- naam aur jagah ----------------------------------------------------------

def _folder(src: str) -> Path:
    """Cache gaane ke saath hi rehta hai: downloads/_rendered/"""
    return Path(src).resolve().parent / "_rendered"


def _key(fx: str) -> str:
    return hashlib.sha1(f"{RATE}|{DEPTH}|{fx}".encode()).hexdigest()[:10]


def path_for(src: str, fx: str) -> Path:
    return _folder(src) / f"{Path(src).stem}.{_key(fx)}.flac"


def split_for_cache(fx: str) -> tuple[str, str]:
    """Chain ko do hisso me baanto: (bake, live).

    bake = FLAC me sambhalne wala hissa.
    live = bajte waqt lagne wala hissa, filhal sirf fade-in.

    Fade bake kyun nahi karte: cached file ke beech se seek karne par fade
    gaayab ho jata aur gaana achanak "dhap" se shuru hota. afade lagbhag muft
    hai, isliye wo bajte waqt hi lagta hai.
    """
    try:
        from IstkharMusic.helpers._audio_effects import _FADE_IN
    except Exception:
        return fx, ""
    tail = "," + _FADE_IN
    if fx.endswith(tail):
        return fx[: -len(tail)], _FADE_IN
    if fx == _FADE_IN:
        return "", _FADE_IN
    return fx, ""


def cacheable(src: str | None, fx: str | None) -> bool:
    """loudnorm wali chain aur live/URL stream cache nahi hote."""
    if not src or not fx:
        return False
    if "://" in str(src):
        return False
    return "loudnorm" not in fx


# ---- taiyar file dhoondho ----------------------------------------------------

def get(src: str | None, fx: str | None) -> str | None:
    """Taiyar FLAC ka path lautata hai, warna None. Kabhi block nahi karta."""
    if not cacheable(src, fx):
        return None
    try:
        p = path_for(src, fx)          # type: ignore[arg-type]
        if p.stat().st_size < MIN_SIZE:
            return None
        os.utime(p, None)              # LRU: "aaj istemaal hua" ka nishaan
        return str(p)
    except OSError:
        return None


# ---- render ------------------------------------------------------------------

async def _render(src: str, fx: str, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    # Pehle adhoore naam par likhte hain, poora hone par hi asli naam deta hai.
    # Naam me ".flac" rehna zaroori hai + "-f flac" bhi diya hai, warna ffmpeg
    # extension se format nahi pehchaanta aur "Invalid argument" deta hai.
    tmp = out.with_name(out.name + ".part")
    try:
        tmp.unlink()                   # pichhli baar ka adhoora file
    except OSError:
        pass

    args = [
        "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y",
        "-threads", "1", "-filter_threads", "1",
        "-i", src, "-vn",
        "-filter_complex", fx,
        "-ar", str(RATE), "-ac", "2", "-sample_fmt", DEPTH,
        "-f", "flac", "-c:a", "flac", "-compression_level", "5",
        str(tmp),
    ]

    async with _sem:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
            preexec_fn=lambda: os.setpriority(os.PRIO_PROCESS, 0, NICE),
        )
        try:
            _, err = await asyncio.wait_for(proc.communicate(), RENDER_TIMEOUT)
        except BaseException:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
            try:
                tmp.unlink()
            except OSError:
                pass
            raise

    ok = proc.returncode == 0
    try:
        ok = ok and tmp.stat().st_size >= MIN_SIZE
    except OSError:
        ok = False

    if not ok:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise RuntimeError((err.decode(errors="ignore")[-300:] or "ffmpeg failed").strip())

    tmp.replace(out)                   # ek hi jhatke me (aadha file kabhi nahi dikhega)
    _prune(out.parent)


def _prune(folder: Path) -> None:
    """MAX_BYTES se upar gaya to sabse purane file hatao."""
    try:
        # Kisi marre hue render ka adhoora file (1 ghante se purana) hatao
        cutoff = _time.time() - 3600
        for p in folder.glob("*.part"):
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
            except OSError:
                pass

        items, total = [], 0
        for p in folder.glob("*.flac"):
            try:
                st = p.stat()
            except OSError:
                continue
            items.append((st.st_mtime, st.st_size, p))
            total += st.st_size
        if total <= MAX_BYTES:
            return
        items.sort()                   # sabse purana pehle
        for _mtime, size, p in items:
            if total <= MAX_BYTES:
                break
            try:
                p.unlink()
                total -= size
            except OSError:
                pass
    except Exception:
        pass


async def _run(src: str, fx: str, out: Path) -> None:
    try:
        await _render(src, fx, out)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        # Cache na bane to kuch nahi bigadta: live filter wala tareeka chalta rahega
        try:
            from IstkharMusic import logger
            logger.debug(f"Audio cache render failed for {src}: {e}")
        except Exception:
            pass


def ensure(src: str | None, fx: str | None) -> None:
    """Background me render shuru karo. Kabhi block nahi karta, kabhi raise nahi karta."""
    if not cacheable(src, fx):
        return
    try:
        out = path_for(src, fx)         # type: ignore[arg-type]
    except Exception:
        return
    key = str(out)
    if key in _running or get(src, fx):
        return
    task = asyncio.create_task(_run(src, fx, out))   # type: ignore[arg-type]
    _running[key] = task
    task.add_done_callback(lambda _t, k=key: _running.pop(k, None))


# ---- aage waale gaane pehle hi taiyar karo -----------------------------------

async def warm(paths: list[str], effects: set | None) -> None:
    """Queue me aage waale gaano ki naap + render pehle hi karwa do, ek ek karke.

    Isse NAYA gaana bhi pehli baar bajte waqt sasta bajta hai - render us se
    pehle hi ho chuka hota hai (preload gaane ko pehle download kar deta hai).
    """
    from IstkharMusic.helpers._audio_effects import analyze, build_filter
    for src in paths:
        try:
            await analyze(src)
            fx = build_filter(effects, src)
            if not fx:
                continue
            bake, _live = split_for_cache(fx)
            if not cacheable(src, bake) or get(src, bake):
                continue
            await _run(src, bake, path_for(src, bake))
        except asyncio.CancelledError:
            raise
        except Exception:
            continue


# ---- hisaab (status report ke liye) ------------------------------------------

def stats(src: str) -> tuple[int, int]:
    """(kitne gaane cache me hain, kitne byte)"""
    try:
        n = b = 0
        for p in _folder(src).glob("*.flac"):
            try:
                b += p.stat().st_size
                n += 1
            except OSError:
                continue
        return n, b
    except Exception:
        return 0, 0
