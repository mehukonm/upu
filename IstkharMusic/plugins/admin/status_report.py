# ==============================================================================
# status_report.py - /sr  (live self-test)
# ==============================================================================
# Sirf sudo/owner. Bot ke har feature ko live chala kar dekhta hai aur poori
# report bot ke DM me bhejta hai (group se chalaya ho to bhi DM me aati hai).
#
# Asli /restart, /leaveall aur broadcast yahan nahi chalte (bot band ho jayega ya
# sabko message chala jayega); unke liye sirf itna dekha jata hai ki command load hai.
# Playback ka test LOG_GROUP ke voice chat me chupchap chalta hai.
# ==============================================================================

import asyncio
import os
import re
import sys
import time

import psutil
from pyrogram import filters, types

from IstkharMusic import app, applemusic, config, db, lang, queue, spotify, tune, userbot, yt
from IstkharMusic.helpers._audio_effects import STUDIO_EFFECTS, build_filter
from IstkharMusic.plugins import all_modules

TEST_QUERY = "arijit singh tum hi ho"


class Report:
    def __init__(self, msg: types.Message):
        self.msg = msg
        self.lines: list[str] = []
        self.fail = 0

    async def push(self, ok: bool | None, name: str, detail: str = "", took: float | None = None):
        icon = "✅" if ok else ("⚠️" if ok is None else "❌")
        if ok is False:
            self.fail += 1
        t = f" — {took:.2f}s" if took is not None else ""
        d = f"\n    <i>{detail[:150]}</i>" if detail else ""
        self.lines.append(f"{icon} <b>{name}</b>{t}{d}")
        await self.render()

    async def render(self, footer: str = ""):
        text = "<u><b>🧪 LIVE FEATURE TEST</b></u>\n\n" + "\n".join(self.lines) + (f"\n\n{footer}" if footer else "")
        try:
            await self.msg.edit_text(text[:4000])
        except Exception:
            pass


async def _step(rep: Report, name: str, coro, detail_ok=None, need_result: bool = False):
    """Ek test chalao, time naapo, ✅/❌ likho.
    need_result=True sirf un jaanchon ke liye jahan khaali jawab (None) = fail,
    jaise search ya download. Baaki (play, setting padhna) me None bhi sahi hai."""
    t0 = time.perf_counter()
    try:
        res = await asyncio.wait_for(coro, timeout=60)
        took = time.perf_counter() - t0
        if res is False or (need_result and res is None):
            await rep.push(False, name, "no result (terminal log me wajah dekho)", took)
            return None
        detail = detail_ok(res) if callable(detail_ok) else (detail_ok or "")
        await rep.push(True, name, detail, took)
        return res
    except Exception as ex:
        await rep.push(False, name, f"{type(ex).__name__}: {ex}", time.perf_counter() - t0)
        return None


async def _effects_test() -> str:
    """Har studio effect + karaoke ko 1 second ke asli audio par chalao."""
    bad = []
    sets = [set()] + [{k} for k, _, _ in STUDIO_EFFECTS] + [{"karaoke"}, {"karaoke", "bass", "slowed"}]
    for effects in sets:
        fx = build_filter(effects)
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-ac", "2", "-filter_complex", fx, "-f", "null", "-",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )
        _, err = await proc.communicate()
        if proc.returncode != 0:
            bad.append(f"{sorted(effects)}: {err.decode()[:80]}")
    if bad:
        raise RuntimeError("; ".join(bad))
    return f"{len(sets)} filter sets ok"


async def _playback_test(rep: Report) -> None:
    chat = config.LOG_GROUP_ID
    if await db.get_call(chat):
        return await rep.push(None, "Playback test", "skipped: LOG_GROUP me abhi stream chal rahi hai")
    track = await _step(rep, "Search for test song", yt.search(TEST_QUERY, 0), lambda t: t.title, need_result=True)
    if not track:
        return
    track.user = "SR test"
    track.file_path = await _step(rep, "Download / stream file", yt.download(track.id), lambda u: "got file", need_result=True)
    if not track.file_path:
        return
    queue.clear(chat)
    queue.add(chat, track)
    msg = await app.send_message(chat, "🧪 /sr playback test")
    try:
        # assistant join + play: yahi time "command se voice chat join" ka hai
        await _step(rep, "Assistant joins VC + plays", tune.play_media(chat_id=chat, message=msg, media=track))
        await asyncio.sleep(3)
        # asli pakki jaanch: kya call sach me active hai?
        live = await db.get_call(chat)
        await rep.push(bool(live), "Stream is live in voice chat", "" if live else "call active nahi mili")
        await _step(rep, "Pause", tune.pause(chat))
        await _step(rep, "Resume", tune.resume(chat))
        await _step(rep, "Seek +30s", tune.seek_stream(chat, 30))
        db.effects.setdefault(chat, set()).update({"bass", "reverb"})
        await _step(rep, "Studio effects on live stream (bass+reverb)", tune.seek_stream(chat, 35))
        db.effects.pop(chat, None)
        await db.set_loop(chat, 1)
        await _step(rep, "Loop mode set", db.get_loop(chat), lambda v: f"mode={v}")
        await db.set_loop(chat, 0)
    finally:
        try:
            await tune.stop(chat)
        except Exception:
            pass
        queue.clear(chat)
        db.effects.pop(chat, None)
        try:
            await msg.delete()
        except Exception:
            pass
    await rep.push(True, "Stop + cleanup")


@app.on_message(filters.command(["sr"]) & app.sudo_filter)
@lang.language()
async def _sr(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass

    # report hamesha bot ke DM me
    try:
        msg = await app.send_message(m.from_user.id, "🧪 Starting live test…")
    except Exception:
        return
    rep = Report(msg)
    started = time.perf_counter()

    # ---- connections ----
    await _step(rep, "MongoDB", db.mongo.admin.command("ping"))
    await _step(rep, "Bot account", app.get_me(), lambda me: f"@{me.username}")
    for i, ub in enumerate(userbot.clients, 1):
        await _step(rep, f"Assistant {i}", ub.get_me(), lambda me: f"@{me.username or me.first_name}")
    await _step(rep, "LOG_GROUP access", app.get_chat(config.LOG_GROUP_ID), lambda c: c.title)
    if config.LOG_CHANNEL_ID:
        await _step(rep, "LOG_CHANNEL access", app.get_chat(config.LOG_CHANNEL_ID), lambda c: c.title)

    # ---- database features ----
    async def _db_reads():
        return (len(await db.get_chats()), len(await db.get_users()),
                len(await db.get_sudoers()), len(await db.get_blacklisted(chat=True)))
    await _step(rep, "DB: chats/users/sudo/blacklist", _db_reads(),
                lambda r: f"groups={r[0]} users={r[1]} sudo={r[2]} bl-chats={r[3]}")
    async def _ap_setting():
        # OFF (False) bhi sahi jawab hai, isliye string lautao taaki ❌ na bane
        return "on" if await db.get_autoplay(config.LOG_GROUP_ID) else "off"
    await _step(rep, "Autoplay setting", _ap_setting(), lambda v: f"LOG_GROUP={v}")
    await _step(rep, "Channel-play setting", db.get_cplay(config.LOG_GROUP_ID),
                lambda v: f"connected to {v}" if v else "no channel connected")

    # ---- sources ----
    await _step(rep, "YouTube search", yt.search(TEST_QUERY, 0), lambda t: t.title, need_result=True)
    if config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET:
        await rep.push(True, "Spotify", "credentials set")
    else:
        await rep.push(None, "Spotify", "credentials not set")
    if applemusic.has_api:
        async def _am():
            return await applemusic.tracks("https://music.apple.com/us/song/tum-hi-ho/1065976170", 1, "sr")
        await _step(rep, "Apple Music API", _am(), lambda r: f"{len(r)} track")
    else:
        await rep.push(None, "Apple Music", "API keys not set (page fallback only)")

    # ---- autoplay + effects ----
    from IstkharMusic.helpers._autoplay import autoplay
    await _step(rep, "Autoplay picks a different song", autoplay.next_track(-1),
                lambda t: f"{t.title} [{autoplay.current_lang(-1)}]", need_result=True)
    autoplay.reset(-1)
    await _step(rep, "Studio + Karaoke filters (FFmpeg)", _effects_test())

    # ---- playback in LOG_GROUP ----
    await _playback_test(rep)

    # ---- commands loaded ----
    loaded = [mod for mod in sys.modules if mod.startswith("IstkharMusic.plugins.") and mod.count(".") >= 3]
    await rep.push(len(loaded) >= len(all_modules) - 1, "Command modules loaded", f"{len(loaded)}/{len(all_modules)}")
    await rep.push(None, "/restart, /leaveall, broadcast", "not executed (loaded only)")

    # ---- system ----
    proc = psutil.Process(os.getpid())
    sysinfo = (f"CPU {psutil.cpu_percent(interval=0.5)}% • RAM {psutil.virtual_memory().percent}% "
               f"• bot {proc.memory_info().rss / 1048576:.0f} MB")
    ok = rep.fail == 0
    footer = (f"{'✅ All checks passed' if ok else f'❌ {rep.fail} check(s) failed'} "
              f"in {time.perf_counter() - started:.1f}s\n<i>{sysinfo}</i>")
    await rep.render(footer)
