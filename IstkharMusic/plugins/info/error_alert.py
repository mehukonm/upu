# ==============================================================================
# error_alert.py - Har error seedha LOG channel par
# ==============================================================================
# Bot me kahin bhi ERROR aaye (command, VC, radio, game, background kaam), to
# LOG_CHANNEL_ID par message jata hai (wo na ho to LOG_GROUP_ID par):
#   - kaun si file, line aur function
#   - kaun sa command, kis group me, kis user ne chalaya
#   - poori error (traceback ke aakhri hisse ke saath)
# Ek hi error baar-baar aaye to har baar nahi jata: 15 minute me ek baar,
# aur agle message me likha hota hai ki beech me kitni baar aaya.
# Ek ghante me zyada se zyada 30 alert (channel spam na ho).
# Bot ka koi aur hissa ye file nahi chhooti, ye sirf logs sunti hai.
# ==============================================================================

import asyncio
import contextvars
import html
import logging
import time
import traceback

from pyrogram import filters, types

from IstkharMusic import app, config, logger

REPEAT_WINDOW = 15 * 60       # ek hi error dobara kitni der baad bheje
HOURLY_LIMIT = 30             # ek ghante me max alerts
# ye logs network ki chhoti-moti halchal hain, inka alert nahi
IGNORE_LOGGERS = ("pyrogram.session", "pyrogram.connection", "asyncio.selector")

_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("err_ctx", default=None)
_seen: dict[str, list] = {}           # key -> [last_sent_time, skipped_count]
_sent_times: list[float] = []
_queue: asyncio.Queue | None = None
_loop: asyncio.AbstractEventLoop | None = None


# ---- har update ka context yaad rakho (sabse pehle chalta hai, kuch rokta nahi) ----
@app.on_message(filters.all, group=-100)
async def _remember_message(_, m: types.Message):
    try:
        who = f"{m.from_user.first_name} ({m.from_user.id})" if m.from_user else "anonymous"
        where = f"{m.chat.title or m.chat.first_name or ''} ({m.chat.id})" if m.chat else "?"
        text = (m.text or m.caption or "")[:80]
        _ctx.set(f"💬 <code>{html.escape(text) or '[media]'}</code>\n"
                 f"👥 {html.escape(where)}\n👤 {html.escape(who)}")
    except Exception:
        pass


@app.on_callback_query(filters.all, group=-100)
async def _remember_button(_, q: types.CallbackQuery):
    try:
        chat = q.message.chat if q.message else None
        where = f"{chat.title or chat.first_name or ''} ({chat.id})" if chat else "?"
        who = f"{q.from_user.first_name} ({q.from_user.id})" if q.from_user else "?"
        _ctx.set(f"🔘 button <code>{html.escape(q.data or '')[:60]}</code>\n"
                 f"👥 {html.escape(where)}\n👤 {html.escape(who)}")
    except Exception:
        pass


# ---- logging handler -------------------------------------------------------------
class _TelegramErrorHandler(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.ERROR)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if record.name.startswith(IGNORE_LOGGERS) or record.name == __name__:
                return
            if _loop is None or _queue is None:
                return
            err = ""
            if record.exc_info and record.exc_info[1] is not None:
                etype, evalue, tb = record.exc_info
                err = f"{etype.__name__}: {evalue}"
                frames = traceback.extract_tb(tb)
                last = frames[-1] if frames else None
                place = f"{last.filename.split('IstkharMusic')[-1]}:{last.lineno} in {last.name}" if last else \
                        f"{record.pathname.split('IstkharMusic')[-1]}:{record.lineno}"
                tb_text = "".join(traceback.format_exception(etype, evalue, tb)[-6:])
            else:
                place = f"{record.pathname.split('IstkharMusic')[-1]}:{record.lineno} in {record.funcName}"
                tb_text = ""
            msg = record.getMessage()
            item = {
                "key": f"{place}|{err or msg[:120]}",
                "place": place, "msg": msg, "err": err, "tb": tb_text,
                "logger": record.name, "ctx": _ctx.get(),
            }
            _loop.call_soon_threadsafe(_queue.put_nowait, item)
        except Exception:
            pass


def _format(item: dict, repeats: int) -> str:
    parts = [f"<b>🚨 ERROR</b>  <code>{html.escape(item['logger'])}</code>",
             f"📄 <code>{html.escape(item['place'])}</code>"]
    if item["ctx"]:
        parts.append(item["ctx"])
    if item["err"]:
        parts.append(f"⚠️ <b>{html.escape(item['err'][:500])}</b>")
    if item["msg"] and item["msg"] != item["err"]:
        parts.append(f"📝 {html.escape(item['msg'][:400])}")
    if repeats:
        parts.append(f"🔁 <i>same error {repeats} more time(s) in the last {REPEAT_WINDOW // 60} min</i>")
    text = "\n".join(parts)
    if item["tb"]:
        room = 3900 - len(text)
        if room > 200:
            text += f"\n<pre>{html.escape(item['tb'][-room:])}</pre>"
    return text[:4000]


async def _worker() -> None:
    target = config.LOG_CHANNEL_ID or config.LOG_GROUP_ID
    while True:
        item = await _queue.get()
        try:
            now = time.time()
            seen = _seen.get(item["key"])
            if seen and now - seen[0] < REPEAT_WINDOW:
                seen[1] += 1                      # chup-chap gino, baad me batayenge
                continue
            _sent_times[:] = [t for t in _sent_times if now - t < 3600]
            if len(_sent_times) >= HOURLY_LIMIT:
                continue
            repeats = seen[1] if seen else 0
            _seen[item["key"]] = [now, 0]
            _sent_times.append(now)
            await app.send_message(target, _format(item, repeats))
        except Exception:
            pass                                  # alert bhejne me dikkat -> chup (loop nahi)


def _install() -> None:
    global _queue, _loop
    _loop = asyncio.get_running_loop() if _has_loop() else asyncio.get_event_loop()
    _queue = asyncio.Queue()
    root = logging.getLogger()
    if not any(isinstance(h, _TelegramErrorHandler) for h in root.handlers):
        root.addHandler(_TelegramErrorHandler())
    _loop.create_task(_worker())
    logger.info("Error alerts -> log channel enabled.")


def _has_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


_install()
