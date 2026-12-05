# ==============================================================================
# play.py - Core Playback (Direct Streaming Mode)
# ==============================================================================

from pyrogram import filters
from pyrogram import types
from pyrogram.errors import FloodWait, MessageIdInvalid, MessageDeleteForbidden, ChatSendPlainForbidden, ChatWriteForbidden

from IstkharMusic import tune, app, applemusic, config, db, lang, queue, spotify, tg, yt
from IstkharMusic.helpers import buttons, utils
from IstkharMusic.helpers._play import checkUB
from IstkharMusic.helpers._dataclass import Media, Track
import asyncio
import logging
import re

_YT_LINK = re.compile(r"(https?://)?(www\.|m\.|music\.)?(youtube\.com/|youtu\.be/)", re.IGNORECASE)
_STREAM_LINK = re.compile(
    r"https?://[^\s]+\.(?:m3u8|mpd|ts)(\?[^\s]*)?"
    r"|https?://[^\s]*/(?:stream|live|hls|dash)[^\s]*",
    re.IGNORECASE,
)

_YT_ID = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#\s]*&)?v=|shorts/|live/|embed/|v/))([A-Za-z0-9_-]{11})",
    re.IGNORECASE,
)

def _yt_video_id(url: str) -> str | None:
    m = _YT_ID.search(url or "")
    return m.group(1) if m else None

async def _yt_meta_ytdlp(link: str) -> dict | None:
    try:
        import yt_dlp
    except Exception:
        return None
    cookie = None
    try:
        getter = getattr(yt, "get_cookies", None)
        cookie = getter() if callable(getter) else None
    except Exception:
        cookie = None

    def _x():
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
        if cookie:
            opts["cookiefile"] = cookie
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(link, download=False)

    try:
        return await asyncio.wait_for(asyncio.to_thread(_x), timeout=20)
    except Exception:
        return None

async def _yt_meta_oembed(link: str) -> dict | None:
    try:
        import aiohttp
        api = "https://www.youtube.com/oembed?format=json&url=" + link
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
            async with s.get(api) as r:
                if r.status != 200:
                    return None
                return await r.json(content_type=None)
    except Exception:
        return None

async def _track_from_yt_link(url: str, m_id: int):
    vid = _yt_video_id(url)
    if not vid:
        return None
    link = f"https://www.youtube.com/watch?v={vid}"
    data = await _yt_meta_ytdlp(link)
    if data and data.get("id") == vid:
        dur = data.get("duration")
        live = bool(data.get("is_live"))
        return Track(
            id=vid,
            channel_name=data.get("uploader") or data.get("channel") or "",
            duration="LIVE" if (live and not dur) else (utils.format_duration(int(dur)) if dur else "0:00"),
            duration_sec=int(dur) if dur else 0,
            message_id=m_id,
            title=(data.get("title") or "YouTube")[:25],
            thumbnail=data.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            url=link,
            view_count=str(data.get("view_count") or ""),
            is_live=live,
        )
    o = await _yt_meta_oembed(link) or {}
    return Track(
        id=vid,
        channel_name=o.get("author_name") or "",
        duration="0:00",
        duration_sec=0,
        message_id=m_id,
        title=(o.get("title") or "YouTube")[:25],
        thumbnail=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
        url=link,
        view_count="",
        is_live=False,
    )

def _is_direct_stream(url: str) -> bool:
    fn = getattr(yt, "is_direct_stream", None)
    if callable(fn):
        return fn(url)
    if _YT_LINK.match(url):
        return False
    return bool(_STREAM_LINK.match(url))

logger = logging.getLogger(__name__)

async def safe_edit(message, text, **kwargs):
    try:
        await message.edit_text(text, **kwargs)
        return True
    except FloodWait as e:
        await asyncio.sleep(e.value)
        try:
            await message.edit_text(text, **kwargs)
            return True
        except (MessageIdInvalid, MessageDeleteForbidden, Exception):
            return False
    except (MessageIdInvalid, MessageDeleteForbidden):
        return False
    except Exception:
        return False

async def safe_reply(message, text, **kwargs):
    try:
        return await message.reply_text(text, **kwargs)
    except (ChatSendPlainForbidden, ChatWriteForbidden):
        logger.warning(f"Cannot send text in chat {message.chat.id}")
        return None
    except Exception as e:
        logger.error(f"Error in safe_reply: {e}")
        return None

@app.on_message(
    filters.command([
        "play", "playforce", "vplay", "vplayforce",
        "cplay", "cplayforce", "cvplay", "cvplayforce",
    ])
    & filters.group
    & ~app.bl_users
)
@lang.language()
@checkUB
async def play_hndlr(
    _,
    m: types.Message,
    force: bool = False,
    url: str = None,
    video: bool = False,
) -> None:
    try:
        await m.delete()
    except Exception:
        pass

    chat_id = getattr(m, "play_chat_id", m.chat.id)
    play_emoji = m.lang["play_emoji"]

    try:
        sent = await safe_reply(m, m.lang["play_searching"].format(play_emoji))
    except Exception:
        return

    mention = m.from_user.mention
    media = tg.get_media(m.reply_to_message) if m.reply_to_message else None
    tracks = []
    file = None

    if media:
        setattr(sent, "lang", m.lang)
        file = await tg.download(m.reply_to_message, sent)
    elif url:
        if _is_direct_stream(url):
            stream_title = url.split("/")[-1].split("?")[0] or "Live Stream"
            file = Media(
                id=url,
                title=stream_title,
                duration="🔴 Live",
                duration_sec=0,
                file_path=url,
                message_id=sent.id,
                url=url,
                is_live=True,
                video=video,
            )
        elif applemusic.valid(url):
            try:
                tracks = await applemusic.tracks(url, min(config.PLAYLIST_LIMIT, 100), mention, sent.id)
            except Exception:
                tracks = []
            if not tracks:
                await safe_edit(sent, m.lang["play_not_found"].format(config.SUPPORT_CHAT))
                return
            file = tracks.pop(0)
            file.message_id = sent.id
        elif spotify.valid(url):
            if spotify.is_playlist(url):
                try:
                    tracks = await spotify.playlist(min(config.PLAYLIST_LIMIT, 100), mention, url)
                except Exception:
                    await safe_edit(sent, "❌ Failed to fetch Spotify playlist.")
                    return
                if not tracks:
                    await safe_edit(sent, m.lang["playlist_error"])
                    return
                file = tracks[0]
                tracks.remove(file)
                file.message_id = sent.id
            else:
                file = await spotify.search(url, sent.id)
        else:
            file = await _track_from_yt_link(url, sent.id) or await yt.search(url, sent.id)

        if not file:
            await safe_edit(sent, m.lang["play_not_found"].format(config.SUPPORT_CHAT))
            return
    elif len(m.command) >= 2:
        args = m.command[2:] if m.command[1] == "-f" else m.command[1:]
        query = " ".join(args)
        file = await yt.search(query, sent.id)
        if not file:
            await safe_edit(sent, m.lang["play_not_found"].format(config.SUPPORT_CHAT))
            return

    if not file:
        return

    file.video = getattr(file, "video", False) or video
    if not file.is_live and file.duration_sec > config.DURATION_LIMIT:
        await safe_edit(sent, m.lang["play_duration_limit"].format(config.DURATION_LIMIT // 60))
        return

    file.user = mention
    if force:
        queue.force_add(chat_id, file)
    else:
        position = queue.add(chat_id, file)
        if await db.get_call(chat_id) or position > 0:
            await safe_edit(
                sent,
                m.lang["play_queued"].format(position, file.url, file.title, file.duration, mention),
                reply_markup=buttons.play_queued(chat_id, file.id, m.lang["play_now"]),
            )
            if tracks:
                for track in tracks:
                    queue.add(chat_id, track)
            return

    # সরাসরি স্ট্রিম ইউআরএল নেওয়ার অংশ (ডাউনলোড বাদ দেওয়া হয়েছে)
    if not file.file_path and getattr(file, "id", None):
        try:
            file.file_path = await yt.stream_url(file.id, is_live=file.is_live, video=file.video)
        except Exception as e:
            logger.error(f"Error fetching stream URL for {file.id}: {e}")

    if not file.file_path:
        # `await` ke bina db.get_call() ek coroutine lautata hai, jo hamesha
        # "sach" hota hai -> `not` kabhi sach nahi hota -> queue kabhi saaf nahi
        # hoti thi, aur RuntimeWarning aata tha.
        if not await db.get_call(chat_id):
            queue.clear(chat_id)
        await safe_edit(sent, "❌ Failed to retrieve direct stream URL for playback.")
        return

    try:
        await tune.play_media(chat_id=chat_id, message=sent, media=file)
        try:
            await m.react(m.lang["play_emoji"])
        except Exception:
            pass
    except Exception as e:
        if not await db.get_call(chat_id):   # yahan bhi await chhoot gaya tha
            queue.clear(chat_id)
        await safe_edit(sent, f"❌ Playback error:\n{str(e)[:100]}")
        return

    if tracks:
        for track in tracks:
            queue.add(chat_id, track)