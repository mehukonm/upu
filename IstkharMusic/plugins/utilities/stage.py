# ==============================================================================
# stage.py - SINGER STAGE (VC me baari-baari gaana)
# ==============================================================================
# /stage       : stage kholo                       (group owner/admins + bot sudo)
# /join        : kisi ke message par REPLY karke -> wo singer list me   (owner/admins/sudo)
# /nextsinger  : abhi wale singer ki baari khatam, agla                  (owner/admins/sudo)
# /endstage    : stage band, list saaf                                   (owner/admins/sudo)
# /stagelist   : abhi kaun ga raha hai + aage kaun hai                   (sab)
#
# Kaise chalta hai:
#   - List ke kram se baari. Har singer ko 5 minute.
#   - Baari aate hi bot dekhta hai singer VC me hai ya nahi (assistant VC ki list padhta hai).
#     5 second me na aaye -> naam list me sabse neeche. Doosri baar bhi na aaye -> list se bahar.
#   - Singer beech me VC chhod de -> uski baari wahin khatam.
#   - VC band ho jaye -> stage ruk jata hai. VC dobara shuru -> wahin se, kate hue singer
#     ko uska BACHA hua time.
#   - Stage ke dauraan list wale logon ke message padhe jaate hain (Hindi/English/Bengali):
#       "aaj nahi aa paunga" jaisa -> button se poocha jata hai "list se hata dun?"
#                                     (button sirf wahi insaan daba sakta hai)
#       "net slow hai" jaisa       -> naam apne aap list me sabse neeche
#   - Koi voting nahi. Stage band -> list mit jaati hai.
# ==============================================================================

import asyncio
import html
import re
import time

from pyrogram import filters, raw, types

from IstkharMusic import app, db, lang, logger
from IstkharMusic.helpers import admin_check

# ---- SETTINGS (yahin se badlo) ------------------------------------------------
TURN_SECONDS = 5 * 60        # ek singer ka time
JOIN_WAIT = 5                # baari aane par VC me aane ke liye kitne second
MAX_MISSES = 2               # itni baar na aaye to list se bahar
POLL = 3                     # VC kitni der me check ho
RESUME_GRACE = 20            # VC dobara shuru hone par singer ko lautne ka time
WARN_AT = 60                 # itna time bachne par "1 minute left"
ASK_TIMEOUT = 90             # "hata dun?" button kitni der tak

# ---- bahane pehchanna (keyword) ----------------------------------------------
# 1) Nahi aa sakta -> button se poocho, phir list se hatao
CANT_COME = [
    # English
    r"can'?t come", r"cannot come", r"can not come", r"won'?t come", r"not coming", r"can'?t join",
    r"cannot join", r"won'?t join", r"not joining", r"can'?t sing", r"cannot sing", r"won'?t sing",
    r"not singing", r"skip me", r"remove me", r"remove my name", r"cancel my (name|turn)",
    r"not available", r"unavailable", r"busy today", r"i'?m busy", r"leave me out", r"count me out",
    r"next time", r"some other day", r"maybe tomorrow", r"have to go", r"gotta go",
    # Hinglish
    r"nahi? aa (paunga|paungi|paaunga|paaungi|sakta|sakti|sakunga|sakungi|raha|rahi|payenge|pauga)",
    r"nhi aa (paunga|paungi|sakta|sakti|raha|rahi|pauga)", r"aa nahi? (paunga|paungi|sakta|sakti|pauga)",
    r"nahi? aaunga", r"nahi? aaungi", r"nhi aaunga", r"nhi aaungi", r"nahi? aunga", r"nahi? aungi",
    r"aaj nahi?", r"aaj nhi", r"abhi nahi? aa", r"abhi nhi aa", r"nahi? ga (paunga|paungi|sakta|sakti)",
    r"nhi ga (paunga|paungi|sakta|sakti)", r"gaa? nahi? (paunga|paungi|sakta|sakti)",
    r"mera naam (hata|kaat|kat)", r"mujhe (hata|nikal)", r"naam hata", r"naam kaat", r"list se hata",
    r"chhutti", r"busy (hu|hoon|hun)", r"time nahi? hai", r"time nhi hai", r"mood nahi? hai", r"mood nhi",
    r"kal (aaunga|aaungi|gaunga|gaungi)", r"phir kabhi", r"nahi? hoga aaj", r"aaj nahi? hoga",
    r"jaana (hai|padega)", r"jana (hai|padega)", r"so raha", r"so rahi", r"sone ja",
    # Banglish
    r"asbo na", r"aste parbo na", r"aste parbona", r"asbona", r"ashbo na", r"ashte parbo na",
    r"gaite parbo na", r"gaibo na", r"gan gaibo na", r"aj hobe na", r"aaj hobe na", r"ajke hobe na",
    r"amake bad (dao|de|diye)", r"amar naam (kete|kato|bad)", r"naam kete dao", r"list theke (bad|kete)",
    r"ami (busy|byasto)", r"somoy nei", r"shomoy nei", r"mood nei", r"porer bar", r"onno din",
    r"kal asbo", r"jete hobe", r"ghumate", r"ghumabo",
    # Hindi lipi
    r"नहीं आ (पाऊंगा|पाऊँगा|पाउंगा|पाऊंगी|पाऊँगी|सकता|सकती|रहा|रही|पाएंगे)", r"नहीं आऊंगा", r"नहीं आऊँगा",
    r"नहीं आऊंगी", r"नहीं आऊँगी", r"आज नहीं", r"अभी नहीं आ", r"नहीं गा (पाऊंगा|पाऊँगा|पाऊंगी|सकता|सकती)",
    r"मेरा नाम (हटा|काट)", r"मुझे (हटा|निकाल)", r"नाम हटा", r"नाम काट", r"लिस्ट से हटा", r"समय नहीं",
    r"टाइम नहीं", r"मूड नहीं", r"व्यस्त", r"बिज़ी", r"बिजी", r"फिर कभी", r"जाना है", r"सोने जा",
    # Bengali lipi
    r"আসব না", r"আসবো না", r"আসতে পারব না", r"আসতে পারবো না", r"গাইতে পারব না", r"গাইতে পারবো না",
    r"গাইব না", r"গাইবো না", r"আজ হবে না", r"আজকে হবে না", r"আমাকে বাদ", r"আমার নাম (কেটে|বাদ)",
    r"নাম কেটে", r"লিস্ট থেকে (বাদ|কেটে)", r"সময় নেই", r"মুড নেই", r"ব্যস্ত", r"পরের বার", r"অন্য দিন",
    r"যেতে হবে", r"ঘুমাতে",
]
# 2) Network / thodi der -> apne aap list me sabse neeche
NETWORK = [
    # English
    r"network (issue|problem|error|slow|down|gone)", r"net (issue|problem|slow|down|gone|off|is slow)",
    r"slow net", r"bad network", r"no network", r"weak signal", r"no signal", r"low signal",
    r"internet (issue|problem|slow|down|gone)", r"connection (issue|problem|lost|slow)", r"lagging",
    r"mic (issue|problem|not working|is not working|broken|off)", r"headphone (issue|problem)",
    r"earphone (issue|problem)", r"one min", r"1 min", r"two min", r"2 min", r"five min", r"5 min",
    r"give me (a )?(min|minute|sec|second)", r"wait (a )?(min|minute|sec|second)", r"hold on", r"brb",
    r"be right back", r"battery (low|dead|khatam)", r"low battery", r"charging", r"on (a )?call",
    r"phone call", r"later please", r"put me (last|later|at the end)", r"after (some|everyone)",
    # Hinglish
    r"net (nahi?|nhi|chala|gaya|slow hai|kharab|kharap|aa nahi)", r"network (nahi?|nhi|kharab|gaya|chala)",
    r"net slow", r"slow hai net", r"signal (nahi?|nhi|kam)", r"mic (kharab|kharap|kaam nahi|nahi chal|nhi chal)",
    r"ek minute", r"ek min", r"do minute", r"do min", r"thoda (wait|ruko|ruk|der)", r"ruko",
    r"ruk ja", r"ruk jao", r"baad me", r"baad mein", r"bad me", r"last me", r"sabse last", r"aakhir me",
    r"call (aa|pe|par) ", r"call aaya", r"call aayi", r"charge (ho|par|pe)", r"battery (khatam|kam)",
    r"2 sec", r"ek sec",
    # Banglish
    r"net nei", r"net slow", r"net kharap", r"network nei", r"network kharap", r"signal nei",
    r"mic kharap", r"mic kaj korche na", r"ek minit", r"ek minute", r"ektu (daran|darao|wait|por)",
    r"pore (dio|dao|debo)", r"amake pore", r"sobar sese", r"sesh e", r"charge e", r"call e achi",
    # Hindi lipi
    r"नेट (नहीं|स्लो|खराब|ख़राब|चला|गया)", r"नेटवर्क", r"सिग्नल", r"माइक (खराब|ख़राब|नहीं चल)",
    r"एक मिनट", r"दो मिनट", r"थोड़ा (रुको|रुक|वेट)", r"रुको", r"बाद में", r"लास्ट में", r"आखिर में",
    r"कॉल पर", r"कॉल पे", r"चार्ज", r"बैटरी",
    # Bengali lipi
    r"নেট নেই", r"নেট স্লো", r"নেট খারাপ", r"নেটওয়ার্ক", r"সিগন্যাল", r"মাইক খারাপ", r"এক মিনিট",
    r"একটু দাঁড়াও", r"একটু অপেক্ষা", r"পরে দাও", r"পরে দিও", r"আমাকে পরে", r"সবার শেষে", r"চার্জ",
    r"ব্যাটারি", r"কলে আছি",
]
_CANT_RE = re.compile("|".join(f"(?:{p})" for p in CANT_COME), re.I)
_NET_RE = re.compile("|".join(f"(?:{p})" for p in NETWORK), re.I)


def classify(text: str) -> str | None:
    """'cant' / 'net' / None. Nahi aa sakta pehle check (wo zyada bada faisla hai)."""
    t = re.sub(r"\s+", " ", (text or "").lower().replace("’", "'")).strip()
    t = re.sub(r"([a-z])\1{2,}", r"\1\1", t)          # "nahiiiii" -> "nahii"
    if _CANT_RE.search(t):
        return "cant"
    if _NET_RE.search(t):
        return "net"
    return None


# ---- state ------------------------------------------------------------------------
class Stage:
    def __init__(self, chat_id: int, opened_by: str):
        self.chat_id = chat_id
        self.opened_by = opened_by
        self.queue: list[dict] = []          # {"id", "mention", "misses"}
        self.current: dict | None = None     # {"id", "mention", "left": seconds}
        self.task: asyncio.Task | None = None
        self.skip = asyncio.Event()          # /nextsinger, network, hatna
        self.skip_note = ""                  # baari kyu khatam hui (message)
        self.wake = asyncio.Event()          # list me koi naya juda
        self.asked: set[int] = set()         # jinse "hata dun?" pooch rakha hai

    def find(self, uid: int) -> dict | None:
        return next((s for s in self.queue if s["id"] == uid), None)

    def to_bottom(self, uid: int) -> bool:
        s = self.find(uid)
        if not s:
            return False
        self.queue.remove(s)
        self.queue.append(s)
        return True

    def remove(self, uid: int) -> bool:
        s = self.find(uid)
        if s:
            self.queue.remove(s)
            return True
        return False


STAGES: dict[int, Stage] = {}


# ---- VC me kaun hai (assistant account se) ---------------------------------------------
async def _peer(ub, chat_id: int):
    try:
        return await ub.resolve_peer(chat_id)
    except Exception:
        try:
            async for d in ub.get_dialogs(limit=100):
                if d.chat and d.chat.id == chat_id:
                    break
            return await ub.resolve_peer(chat_id)
        except Exception:
            return None


async def vc_state(chat_id: int) -> tuple[bool, set[int]] | None:
    """(VC chal rahi hai?, VC me kin user ids hain). Pata na chale to None."""
    try:
        ub = await db.get_client(chat_id)
        peer = await _peer(ub, chat_id)
        if peer is None:
            return None
        full = await ub.invoke(raw.functions.channels.GetFullChannel(channel=peer))
        call = getattr(full.full_chat, "call", None)
        if not call:
            return False, set()
        res = await ub.invoke(raw.functions.phone.GetGroupParticipants(
            call=call, ids=[], sources=[], offset="", limit=500))
        ids = {p.peer.user_id for p in res.participants
               if isinstance(p.peer, raw.types.PeerUser) and not getattr(p, "left", False)}
        return True, ids
    except Exception as ex:
        logger.debug(f"Stage: VC check failed in {chat_id}: {ex}")
        return None


def _fmt(sec: float) -> str:
    sec = max(0, int(sec))
    return f"{sec // 60}:{sec % 60:02d}"


async def _say(chat_id: int, text: str):
    try:
        return await app.send_message(chat_id, f"<blockquote>{text}</blockquote>")
    except Exception:
        return None


async def _wait_vc_back(st: Stage) -> bool:
    """VC band hai: dobara shuru hone tak ruko. False = stage band ho gaya."""
    await _say(st.chat_id, "⏸ <b>The voice chat ended. Stage paused.</b>\nIt will continue from the same place when the voice chat starts again.")
    while STAGES.get(st.chat_id) is st:
        await asyncio.sleep(5)
        state = await vc_state(st.chat_id)
        if state and state[0]:
            return True
    return False


# ---- ek singer ki baari ---------------------------------------------------------
async def _turn(st: Stage, singer: dict) -> None:
    """singer ki baari: (left = bacha time). VC band -> rukna, wapas -> bacha time."""
    st.current = singer
    st.skip.clear()
    st.skip_note = ""
    await _say(st.chat_id, f"🎤 <b>Now on stage:</b> {singer['mention']}\n⏱ {_fmt(singer['left'])}\n<i>Sing in the voice chat!</i>")
    warned = singer["left"] <= WARN_AT
    last = time.monotonic()
    grace_until = 0.0
    while STAGES.get(st.chat_id) is st and singer["left"] > 0:
        try:
            await asyncio.wait_for(st.skip.wait(), timeout=POLL)
            if st.skip_note:
                await _say(st.chat_id, st.skip_note)
            return
        except asyncio.TimeoutError:
            pass
        now = time.monotonic()
        singer["left"] -= now - last
        last = now
        state = await vc_state(st.chat_id)
        if state is None:
            continue                                  # pata nahi chala -> agle check tak
        running, ids = state
        if not running:
            # VC band: time rok do, wapas aane par bacha time
            if not await _wait_vc_back(st):
                return
            last = time.monotonic()
            grace_until = last + RESUME_GRACE
            await _say(st.chat_id, f"▶️ <b>Stage resumed.</b>\n🎤 {singer['mention']} — {_fmt(singer['left'])} left")
            continue
        if singer["id"] not in ids:
            if time.monotonic() < grace_until:
                continue
            await _say(st.chat_id, f"👋 {singer['mention']} left the voice chat. Turn over.")
            return
        if not warned and singer["left"] <= WARN_AT:
            warned = True
            await _say(st.chat_id, f"⏳ {singer['mention']} — 1 minute left")
    if STAGES.get(st.chat_id) is st:
        await _say(st.chat_id, f"⏰ Time's up for {singer['mention']}! 👏")


async def _run(st: Stage) -> None:
    try:
        while STAGES.get(st.chat_id) is st:
            # VC band ho to pehle uska intezaar
            state = await vc_state(st.chat_id)
            if state is not None and not state[0]:
                if not await _wait_vc_back(st):
                    break
                await _say(st.chat_id, "▶️ <b>Stage resumed.</b>")

            if not st.queue:
                st.current = None
                st.wake.clear()
                try:
                    await asyncio.wait_for(st.wake.wait(), timeout=30)
                except asyncio.TimeoutError:
                    pass
                continue

            nxt = st.queue[0]
            await _say(st.chat_id, f"🔔 <b>Next singer:</b> {nxt['mention']}\nJoin the voice chat now! ({JOIN_WAIT}s)")
            here = False
            for _ in range(JOIN_WAIT):
                await asyncio.sleep(1)
                state = await vc_state(st.chat_id)
                if state and nxt["id"] in state[1]:
                    here = True
                    break
            if STAGES.get(st.chat_id) is not st:
                break
            if nxt not in st.queue:
                continue                                       # beech me hata diya gaya
            if not here:
                nxt["misses"] += 1
                if nxt["misses"] >= MAX_MISSES:
                    st.remove(nxt["id"])
                    await _say(st.chat_id, f"❌ {nxt['mention']} didn't join twice. Removed from the list.")
                else:
                    st.to_bottom(nxt["id"])
                    await _say(st.chat_id, f"↘️ {nxt['mention']} isn't in the voice chat. Moved to the end of the list.")
                continue
            st.queue.remove(nxt)
            singer = {"id": nxt["id"], "mention": nxt["mention"], "left": float(TURN_SECONDS)}
            await _turn(st, singer)
            st.current = None
    except asyncio.CancelledError:
        raise
    except Exception as ex:
        logger.error(f"Stage crashed in {st.chat_id}: {ex}", exc_info=True)
        await _say(st.chat_id, "❌ Stage stopped because of an error.")
        if STAGES.get(st.chat_id) is st:
            STAGES.pop(st.chat_id, None)


def _list_text(st: Stage) -> str:
    lines = ["<u><b>🎤 STAGE LIST</b></u>\n"]
    body = []
    if st.current:
        body.append(f"🎙 <b>Now:</b> {st.current['mention']} — {_fmt(st.current['left'])} left")
    for i, s in enumerate(st.queue, 1):
        body.append(f"{i}. {s['mention']}")
    if not body:
        body.append("The list is empty. Admins can add singers by replying /join to their message.")
    lines.append("<blockquote>" + "\n".join(body) + "</blockquote>")
    return "\n".join(lines)


# ---- commands -------------------------------------------------------------------------
async def _del(m: types.Message) -> None:
    try:
        await m.delete()
    except Exception:
        pass


@app.on_message(filters.command(["stage"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _open_stage(_, m: types.Message):
    await _del(m)
    if m.chat.id in STAGES:
        return await m.reply_text("<blockquote>🎤 The stage is already open. Use /stagelist or /endstage.</blockquote>")
    # VC padhne ke liye assistant group me hona chahiye
    try:
        from IstkharMusic.plugins.utilities.music_game import _ensure_assistant
        problem = await _ensure_assistant(m.chat.id, m.chat.username)
    except Exception:
        problem = None
    if problem:
        return await m.reply_text(f"<blockquote>❌ {problem}</blockquote>")
    who = m.from_user.mention if m.from_user else "Admin"
    st = Stage(m.chat.id, who)
    STAGES[m.chat.id] = st
    await m.reply_text(
        f"<b>🎤 STAGE IS OPEN</b>\n"
        f"<blockquote>Opened by {who}\n\n"
        f"➕ Admins: reply <code>/join</code> to someone's message to add them.\n"
        f"⏱ Each singer gets {TURN_SECONDS // 60} minutes.\n"
        f"🔔 When your turn comes, be in the voice chat within {JOIN_WAIT} seconds.\n"
        f"📋 /stagelist shows who's next.</blockquote>"
    )
    st.task = asyncio.create_task(_run(st))


@app.on_message(filters.command(["join"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _join_singer(_, m: types.Message):
    await _del(m)
    st = STAGES.get(m.chat.id)
    if not st:
        return await m.reply_text("<blockquote>The stage is not open. Use /stage first.</blockquote>")
    target = m.reply_to_message.from_user if m.reply_to_message else None
    if not target or target.is_bot:
        return await m.reply_text("<blockquote>Reply <code>/join</code> to the singer's message.</blockquote>")
    if st.find(target.id) or (st.current and st.current["id"] == target.id):
        return await m.reply_text(f"<blockquote>{target.mention} is already on the list.</blockquote>")
    st.queue.append({"id": target.id, "mention": target.mention, "misses": 0})
    st.wake.set()
    await m.reply_text(f"<blockquote>✅ {target.mention} added to the stage. Position: <b>{len(st.queue)}</b></blockquote>")


@app.on_message(filters.command(["nextsinger"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _next_singer(_, m: types.Message):
    await _del(m)
    st = STAGES.get(m.chat.id)
    if not st or not st.current:
        return await m.reply_text("<blockquote>Nobody is singing right now.</blockquote>")
    st.skip_note = f"⏭ {st.current['mention']}'s turn was ended by an admin."
    st.skip.set()


@app.on_message(filters.command(["endstage"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _end_stage(_, m: types.Message):
    await _del(m)
    st = STAGES.pop(m.chat.id, None)
    if not st:
        return await m.reply_text("<blockquote>The stage is not open.</blockquote>")
    if st.task:
        st.task.cancel()
    who = m.from_user.mention if m.from_user else "Admin"
    await m.reply_text(f"<blockquote>🎤 <b>Stage closed</b> by {who}. Thanks everyone for singing! 👏</blockquote>")


@app.on_message(filters.command(["stagelist"]) & filters.group & ~app.bl_users)
@lang.language()
async def _stage_list(_, m: types.Message):
    await _del(m)
    st = STAGES.get(m.chat.id)
    if not st:
        return await m.reply_text("<blockquote>The stage is not open.</blockquote>")
    await m.reply_text(_list_text(st))


# ---- list wale logon ke message padhna ---------------------------------------------
@app.on_message(filters.group & filters.text & ~filters.via_bot, group=12)
async def _scan(_, m: types.Message):
    st = STAGES.get(m.chat.id)
    if not st or not m.from_user or not m.text or m.text.startswith("/"):
        return
    uid = m.from_user.id
    is_current = bool(st.current and st.current["id"] == uid)
    if not st.find(uid) and not is_current:
        return
    kind = classify(m.text)
    if kind == "net":
        if is_current:
            st.queue.append({"id": uid, "mention": m.from_user.mention, "misses": 0})
            st.skip_note = f"📶 {m.from_user.mention}, no problem. You're moved to the end of the list."
            st.skip.set()
        elif st.to_bottom(uid):
            await _say(m.chat.id, f"📶 {m.from_user.mention}, no problem. You're moved to the end of the list.")
    elif kind == "cant" and uid not in st.asked:
        st.asked.add(uid)
        kb = types.InlineKeyboardMarkup([[
            types.InlineKeyboardButton("✅ Yes, remove me", callback_data=f"stg:rm:{uid}"),
            types.InlineKeyboardButton("❌ No, keep me", callback_data=f"stg:keep:{uid}"),
        ]])
        try:
            ask = await m.reply_text(f"<blockquote>{m.from_user.mention}, should I remove you from the stage list?</blockquote>",
                                     reply_markup=kb)
        except Exception:
            st.asked.discard(uid)
            return

        async def _expire():
            await asyncio.sleep(ASK_TIMEOUT)
            st.asked.discard(uid)
            try:
                await ask.delete()
            except Exception:
                pass
        asyncio.create_task(_expire())


@app.on_callback_query(filters.regex(r"^stg:(rm|keep):\d+$") & ~app.bl_users)
async def _stage_button(_, q: types.CallbackQuery):
    _, action, uid = q.data.split(":")
    uid = int(uid)
    if not q.from_user or q.from_user.id != uid:
        return await q.answer("This button is not for you.", show_alert=True)
    st = STAGES.get(q.message.chat.id)
    if st:
        st.asked.discard(uid)
    if action == "keep" or not st:
        await q.answer("Okay, you stay on the list.")
    else:
        removed = st.remove(uid)
        note = f"🚪 {q.from_user.mention} was removed from the stage list."
        if st.current and st.current["id"] == uid:
            st.skip_note = note
            st.skip.set()
            note = ""
            removed = True
        await q.answer("Removed from the stage list." if removed else "You were not on the list.")
        if removed and note:
            await _say(q.message.chat.id, note)
    try:
        await q.message.delete()
    except Exception:
        pass
