# ==============================================================================
# karaoke.py - /karaoke
# ==============================================================================
# /karaoke [gaana / link / reply] : gaana bina awaaz (instrumental) chalta hai aur
#                                    uske bol (lyrics) group me aa jate hain.
# /karaoke                        : chalte gaane par karaoke on karo.
# /karaoke stop                   : karaoke band, gaana normal ho jata hai.
# Sirf group admins / owner / auth / sudo, aur sirf group me.
#
# Note: awaaz hatana FFmpeg filter se hota hai (AI model nahi), isliye kuch gaano me
# thodi awaaz bach sakti hai. Karaoke tab tak on rehta hai jab tak /karaoke stop na ho
# ya stream band (/stop) na ho jaye.
# ==============================================================================

import aiohttp
from pyrogram import filters, types

from IstkharMusic import app, db, lang, queue
from IstkharMusic.helpers import can_manage_vc
from IstkharMusic.plugins.utilities.fx import apply_now

LRCLIB = "https://lrclib.net/api/search"


async def _lyrics(title: str) -> str | None:
    """Gaane ke bol laao (lrclib.net). Na mile ya net na ho to None."""
    try:
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.get(LRCLIB, params={"q": title}) as r:
                if r.status != 200:
                    return None
                data = await r.json()
        for item in data or []:
            if item.get("plainLyrics"):
                return item["plainLyrics"].strip()
    except Exception:
        return None
    return None


@app.on_message(filters.command(["karaoke"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _karaoke(client, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass

    chat_id = m.chat.id
    effects = db.effects.setdefault(chat_id, set())
    arg = m.command[1].lower() if len(m.command) > 1 else ""

    if arg == "stop":
        effects.discard("karaoke")
        await apply_now(chat_id)
        return await m.reply_text("<blockquote>🎙 Karaoke is off.</blockquote>")

    # naya gaana karaoke ke saath
    if len(m.command) > 1 or m.reply_to_message:
        from IstkharMusic.plugins.playback.play import play_hndlr

        effects.add("karaoke")
        m.command = ["play"] + m.command[1:]
        await play_hndlr(client, m)

        current = queue.get_current(chat_id)
        if current and len(queue.get_queue(chat_id)) == 1:
            text = await _lyrics(current.title)
            if text:
                await app.send_message(
                    chat_id,
                    f"<u><b>LYRICS — {current.title}</b></u>\n\n<blockquote expandable>{text[:3500]}</blockquote>",
                )
        return

    # bina argument: chalte gaane par toggle
    if not await db.get_call(chat_id):
        return await m.reply_text("<blockquote>Nothing is playing. Use <code>/karaoke [song]</code>.</blockquote>")
    effects.add("karaoke")
    await apply_now(chat_id)
    await m.reply_text("<blockquote>🎙 Karaoke is on. Use <code>/karaoke stop</code> to turn it off.</blockquote>")
