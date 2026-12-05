# ==============================================================================
# fx.py - /studio (Karaoke Studio effects menu)
# ==============================================================================
# Group me /studio -> effects ka menu khulta hai (Reverb, Bass Boost, Echo, ...).
# Sirf group admins / owner / auth users / sudo. DM me kaam nahi karta.
# Effect lagte hi gaana usi jagah se naye effect ke saath chalta rehta hai.
# ==============================================================================

from pyrogram import filters, types

from IstkharMusic import app, db, lang, queue, tune
from IstkharMusic.helpers import can_manage_vc
from IstkharMusic.helpers._audio_effects import LABELS, STUDIO_EFFECTS, toggle

NOT_ALLOWED = "⚠️ Only admins can use the studio."


def studio_markup(chat_id: int) -> types.InlineKeyboardMarkup:
    on = db.effects.get(chat_id, set())
    btns = [
        types.InlineKeyboardButton(
            text=f"{label} ✅" if key in on else label,
            callback_data=f"studio {key} {chat_id}",
        )
        for key, label, _ in STUDIO_EFFECTS
    ]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    rows.append([types.InlineKeyboardButton(text="♻️ RESET", callback_data=f"studio reset {chat_id}")])
    rows.append([types.InlineKeyboardButton(text="✖ CLOSE", callback_data=f"studio close {chat_id}")])
    return types.InlineKeyboardMarkup(rows)


def studio_text(chat_id: int) -> str:
    on = db.effects.get(chat_id, set())
    names = [LABELS[k] for k, _, _ in STUDIO_EFFECTS if k in on]
    state = ", ".join(names) if names else "none"
    if "karaoke" in on:
        state = "🎙 Karaoke" + (f", {state}" if names else "")
    return (
        "<u><b>KARAOKE STUDIO</b></u>\n\n"
        "<blockquote>Tap an effect to turn it on or off. "
        "It is applied to the song that is playing right now.\n\n"
        f"<b>Active:</b> {state}</blockquote>"
    )


async def apply_now(chat_id: int) -> None:
    """Chalu gaane ko naye effects ke saath usi position se dobara chalao."""
    media = queue.get_current(chat_id)
    if media and await db.get_call(chat_id):
        await tune.seek_stream(chat_id, int(getattr(media, "time", 0) or 0))


async def allowed(chat_id: int, user_id: int) -> bool:
    return (
        user_id in app.sudoers
        or await db.is_auth(chat_id, user_id)
        or user_id in await db.get_admins(chat_id)
    )


@app.on_message(filters.command(["studio"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _studio(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass
    await m.reply_text(studio_text(m.chat.id), reply_markup=studio_markup(m.chat.id))


@app.on_callback_query(filters.regex(r"^studio ") & ~app.bl_users)
async def _studio_cb(_, q: types.CallbackQuery):
    _, action, chat_id = q.data.split()
    chat_id = int(chat_id)

    if not await allowed(chat_id, q.from_user.id):
        return await q.answer(NOT_ALLOWED, show_alert=True)

    if action == "close":
        await q.answer()
        try:
            return await q.message.delete()
        except Exception:
            return

    if not await db.get_call(chat_id):
        return await q.answer("Nothing is playing right now.", show_alert=True)

    effects = db.effects.setdefault(chat_id, set())
    if action == "reset":
        keep_karaoke = "karaoke" in effects
        effects.clear()
        if keep_karaoke:
            effects.add("karaoke")
        await q.answer("All effects removed")
    else:
        on = toggle(effects, action)
        await q.answer(f"{LABELS.get(action, action)} {'ON' if on else 'OFF'}")

    try:
        await q.edit_message_text(studio_text(chat_id), reply_markup=studio_markup(chat_id))
    except Exception:
        pass
    await apply_now(chat_id)
