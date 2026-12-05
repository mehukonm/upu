# ==============================================================================
# vc_notify.py - Voice chat me kaun aaya / kaun gaya (#VcJoined / #LeftVc)
# ==============================================================================
# Kaise chalta hai:
#   Assistant account group ka member hota hai. Member Telegram se pooch sakta hai
#   ki "abhi voice chat me kaun-kaun hai" (use VC ke andar jaane ki zaroorat nahi).
#   Hum ye list baar-baar lete hain aur pichhli list se milate hain:
#       naya naam  -> #VcJoined          gayab naam -> #LeftVc
#   Saath me Telegram jo khabar khud bhejta hai (UpdateGroupCall...) use bhi sunte
#   hain, taaki message jitna ho sake turant aaye.
#
# - Hamesha chalu. Koi on/off command nahi.
# - Message DELETE_AFTER second baad apne aap mit jata hai.
# - Assistant aur bots ke liye message nahi aata.
# - Shart: assistant us group me hona chahiye (pehli /play par aa jata hai).
# - Bot ki kisi aur file ko nahi chhuta. Is file ko hata do to feature band.
# ==============================================================================

import asyncio
import html
import time
from collections import deque

from pyrogram import enums, errors, raw
from pyrogram.handlers import RawUpdateHandler

from IstkharMusic import app, db, logger, userbot

# ---- settings (zaroorat ho to yahin badlo) -----------------------------------
DELETE_AFTER = 4          # message kitne second baad mite
POLL_BUSY = 1.2           # jis VC me log hain use har itne second me dekho
POLL_EMPTY = 2.5          # chalu par khaali VC ko har itne second me dekho
MAX_RPS = 1.6             # ek assistant Telegram se 1 second me itni baar hi poochhe
SWEEP_MIN = 6             # "kis group me VC chalu hai" wali jaanch ka kam se kam gap
GROUPS_EVERY = 600        # assistant ke groups ki list itne second me dobara
PER_CHAT_PER_MIN = 14     # ek group me 1 minute me zyada se zyada itne message
COMBINE_FROM = 4          # ek saath itne ya zyada log -> ek hi message me naam
BIG_ROOM = 400            # isse bade VC me message nahi (galat khabar se bachne ko)
MUTE_ON_FAIL = 1800       # bot message na bhej paye to us group ko itni der chhodo
# ------------------------------------------------------------------------------

JOIN, LEFT = "#VcJoined", "#LeftVc"
# supergroup (aur jis library me alag se "forum" type hai, wo bhi)
_GROUP_TYPES = {t for t in (enums.ChatType.SUPERGROUP, getattr(enums.ChatType, "FORUM", None)) if t is not None}
_tasks: set = set()


def _spawn(coro):
    """Background kaam; reference rakhte hain taaki beech me gayab na ho."""
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return t


class _Room:
    """Ek group ka chalu voice chat."""
    __slots__ = ("chat_id", "ub", "call", "members", "next_poll", "gap", "busy")

    def __init__(self, chat_id, ub, call, members):
        self.chat_id = chat_id
        self.ub = ub
        self.call = call            # raw InputGroupCall
        self.members = members      # {peer_id: info} ya None (None = abhi pehli list nahi li)
        self.next_poll = 0.0
        self.gap = POLL_BUSY
        self.busy = True


class _State:
    """Ek assistant ki haalat."""

    def __init__(self, ub):
        self.ub = ub
        self.groups: dict[int, object] = {}    # chat_id -> raw InputChannel
        self.no_call: set[int] = set()         # jin groups me pichhli baar VC nahi tha
        self.first_sweep = True
        self.next_sweep = 0.0
        self.sweep_gap = float(SWEEP_MIN)
        self.next_groups = 0.0
        self.pause_until = 0.0
        self.slow = 1.0                        # FloodWait aaye to raftaar ghatane ka guna
        self.slow_until = 0.0
        self.wake = asyncio.Event()


_rooms: dict[int, _Room] = {}                  # chat_id -> room (sab assistants ka saajha)
_call_chat: dict[int, int] = {}                # call id -> chat_id
_states: dict[int, _State] = {}                # id(ub) -> state
_muted: dict[int, float] = {}                  # chat_id -> kab tak message mat bhejo
_sent: dict[int, deque] = {}                   # chat_id -> pichhle message ke waqt
_recent: dict[tuple, float] = {}               # (chat, user, kind) -> kab bataya (dohrav roko)
_send_pause = 0.0                              # bot par FloodWait -> tab tak sab chup


def _now() -> float:
    return time.monotonic()


def _skip_ids() -> set:
    ids = {getattr(c, "id", None) for c in (getattr(userbot, "clients", []) or [])}
    ids.add(getattr(app, "id", None))
    ids.discard(None)
    return ids


def _peer_id(peer) -> int | None:
    """raw Peer -> Telegram wali id (group/channel ke liye -100...)."""
    if isinstance(peer, raw.types.PeerUser):
        return peer.user_id
    if isinstance(peer, raw.types.PeerChannel):
        return int(f"-100{peer.channel_id}")
    if isinstance(peer, raw.types.PeerChat):
        return -peer.chat_id
    return None


def _user_info(u) -> dict:
    name = " ".join(x for x in (getattr(u, "first_name", None), getattr(u, "last_name", None)) if x)
    username = getattr(u, "username", None)
    if not username:
        for un in getattr(u, "usernames", None) or []:
            if getattr(un, "active", True):
                username = un.username
                break
    return {
        "name": name or "Deleted Account",
        "username": username,
        "bot": bool(getattr(u, "bot", False)),
        "user": True,
    }


def _chat_info(c) -> dict:
    return {
        "name": getattr(c, "title", None) or "Channel",
        "username": getattr(c, "username", None),
        "bot": False,
        "user": False,
    }


def _infos(users, chats) -> dict:
    """Telegram ke jawab me aaye users/chats -> {id: info}."""
    out = {}
    for u in (users.values() if isinstance(users, dict) else users or []):
        try:
            out[u.id] = _user_info(u)
        except Exception:
            pass
    for c in (chats.values() if isinstance(chats, dict) else chats or []):
        try:
            cid = int(f"-100{c.id}") if isinstance(c, (raw.types.Channel, raw.types.ChannelForbidden)) else -c.id
            out[cid] = _chat_info(c)
        except Exception:
            pass
    return out


# ---- message bhejna -----------------------------------------------------------
def _one(kind: str, pid: int, info: dict) -> str:
    name = html.escape(info.get("name") or "Unknown")
    who = f'<a href="tg://user?id={pid}">{name}</a>' if info.get("user") else name
    uname = f"@{info['username']}" if info.get("username") else "not set"
    return (
        f"<b>{kind}</b>\n\n"
        f"👤 <b>Name:</b> {who}\n"
        f"🔗 <b>Username:</b> {uname}\n"
        f"🆔 <b>ID:</b> <code>{pid}</code>"
    )


def _many(kind: str, people: list) -> str:
    lines = []
    for pid, info in people[:8]:
        name = html.escape(info.get("name") or "Unknown")
        who = f'<a href="tg://user?id={pid}">{name}</a>' if info.get("user") else name
        lines.append(f"👤 {who} (<code>{pid}</code>)")
    more = len(people) - 8
    if more > 0:
        lines.append(f"… +{more}")
    return f"<b>{kind}</b>\n\n" + "\n".join(lines)


async def _delete_later(chat_id: int, mid: int):
    await asyncio.sleep(DELETE_AFTER)
    try:
        await app.delete_messages(chat_id=chat_id, message_ids=mid)
    except Exception:
        pass


def _allowed(chat_id: int) -> bool:
    """Is group me abhi ek aur message bhej sakte hain? (Telegram ki seema se bachav)"""
    now = _now()
    if now < _send_pause or now < _muted.get(chat_id, 0):
        return False
    q = _sent.setdefault(chat_id, deque())
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= PER_CHAT_PER_MIN:
        return False
    q.append(now)
    return True


async def _send(chat_id: int, text: str):
    global _send_pause
    if not _allowed(chat_id):
        return
    try:
        msg = await app.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode=enums.ParseMode.HTML,
            disable_notification=True,
        )
    except errors.FloodWait as fw:
        _send_pause = _now() + int(getattr(fw, "value", 5) or 5) + 1
        logger.warning(f"VC notify: bot FloodWait {getattr(fw, 'value', '?')}s, messages paused")
        return
    except Exception as ex:
        # bot us group me nahi hai / likh nahi sakta -> kuch der us group ko chhod do
        _muted[chat_id] = _now() + MUTE_ON_FAIL
        logger.debug(f"VC notify: can't send in {chat_id}: {type(ex).__name__}: {ex}")
        return
    if msg is not None:
        _spawn(_delete_later(chat_id, msg.id))


def _fresh(chat_id: int, pid: int, kind: str) -> bool:
    """Wahi khabar 3 second ke andar dobara na jaaye (push + poll dono dekh lein to)."""
    now = _now()
    key = (chat_id, pid, kind)
    if now - _recent.get(key, -99) < 3:
        return False
    _recent[key] = now
    if len(_recent) > 5000:
        for k in [k for k, t in _recent.items() if now - t > 30]:
            _recent.pop(k, None)
    return True


def _announce(chat_id: int, kind: str, people: list):
    skip = _skip_ids()
    people = [(pid, info) for pid, info in people
              if pid not in skip and not info.get("bot") and _fresh(chat_id, pid, kind)]
    if not people:
        return
    if len(people) >= COMBINE_FROM:
        _spawn(_send(chat_id, _many(kind, people)))
    else:
        for pid, info in people:
            _spawn(_send(chat_id, _one(kind, pid, info)))


# ---- Telegram se poochhna -------------------------------------------------------
async def _load_groups(st: _State):
    """Assistant kin supergroups me hai (isse assistant ko group ki pehchaan bhi ho jaati hai)."""
    found: dict[int, object] = {}
    try:
        async for d in st.ub.get_dialogs():
            chat = getattr(d, "chat", None)
            if chat is None or chat.type not in _GROUP_TYPES:
                continue
            try:
                peer = await st.ub.resolve_peer(chat.id)
                found[chat.id] = raw.types.InputChannel(channel_id=peer.channel_id, access_hash=peer.access_hash)
            except Exception:
                continue
    except errors.FloodWait:
        raise
    except Exception as ex:
        logger.warning(f"VC notify: could not list groups of assistant: {ex}")
        if not st.groups:
            return
        found = dict(st.groups)
    st.groups = found
    for cid in list(st.no_call):
        if cid not in found:
            st.no_call.discard(cid)


async def _add_playing_groups(st: _State):
    """Jahan abhi gaana chal raha hai wo group list me na ho to jod lo (naya join hua group)."""
    for chat_id in list(getattr(db, "active_calls", {}) or {}):
        if chat_id in st.groups:
            continue
        try:
            if await db.get_client(chat_id) is not st.ub:
                continue
            peer = await st.ub.resolve_peer(chat_id)
            st.groups[chat_id] = raw.types.InputChannel(channel_id=peer.channel_id, access_hash=peer.access_hash)
        except Exception:
            continue


def _drop_room(chat_id: int):
    room = _rooms.pop(chat_id, None)
    if room is not None:
        _call_chat.pop(getattr(room.call, "id", None), None)


async def _open_room(st: _State, chat_id: int, new_call: bool):
    """Is group ke VC ka pata (InputGroupCall) lo aur nazar rakhna shuru karo."""
    full = await st.ub.invoke(raw.functions.channels.GetFullChannel(channel=st.groups[chat_id]))
    call = getattr(full.full_chat, "call", None)
    if call is None:
        return
    # new_call=True: VC abhi-abhi shuru hua -> jo pehla aaye uska bhi message jaaye
    # new_call=False: bot abhi chalu hua aur log pehle se andar hain -> unka message nahi
    room = _Room(chat_id, st.ub, call, {} if new_call else None)
    _rooms[chat_id] = room
    _call_chat[call.id] = chat_id


def _retune(st: _State):
    """Kitne VC chalu hain uske hisaab se jaanch ki raftaar (Telegram ki seema ke andar)."""
    mine = [r for r in _rooms.values() if r.ub is st.ub]
    busy = sum(1 for r in mine if r.busy)
    empty = len(mine) - busy
    pages = max(1, -(-len(st.groups) // 100))
    st.sweep_gap = max(SWEEP_MIN, 3.0 * pages) * st.slow
    load = busy / POLL_BUSY + empty / POLL_EMPTY + pages / st.sweep_gap
    scale = max(1.0, load / MAX_RPS) * st.slow
    for r in mine:
        r.gap = (POLL_BUSY if r.busy else POLL_EMPTY) * scale


async def _sweep(st: _State):
    """Assistant ke sab groups: kahan VC chalu hai, kahan band ho gaya."""
    await _add_playing_groups(st)
    ids = list(st.groups.items())
    active: dict[int, bool] = {}
    gone: list[int] = []
    for i in range(0, len(ids), 100):
        part = ids[i:i + 100]
        res = await st.ub.invoke(raw.functions.channels.GetChannels(id=[ic for _, ic in part]))
        seen = set()
        for c in getattr(res, "chats", []) or []:
            cid = int(f"-100{c.id}")
            seen.add(cid)
            if not isinstance(c, raw.types.Channel) or getattr(c, "left", False):
                gone.append(cid)                       # assistant ab us group me nahi
                continue
            if getattr(c, "call_active", False):
                active[cid] = bool(getattr(c, "call_not_empty", False))
        for cid, _ in part:
            if cid not in seen:
                gone.append(cid)
    for cid in gone:
        st.groups.pop(cid, None)
        st.no_call.discard(cid)
        if cid in _rooms and _rooms[cid].ub is st.ub:
            _drop_room(cid)

    # jo VC band ho gaye
    for cid, room in list(_rooms.items()):
        if room.ub is st.ub and cid not in active:
            _drop_room(cid)
    # naye chalu VC
    for cid, not_empty in active.items():
        room = _rooms.get(cid)
        if room is None:
            if _now() < _muted.get(cid, 0):
                continue                               # is group me bot likh nahi sakta
            try:
                await _open_room(st, cid, new_call=(cid in st.no_call) and not st.first_sweep)
            except errors.FloodWait:
                raise
            except Exception as ex:
                logger.debug(f"VC notify: can't open call in {cid}: {ex}")
                continue
            room = _rooms.get(cid)
            if room is None:
                continue
        if room.ub is st.ub:
            if not_empty and not room.busy:
                room.next_poll = 0.0                   # khaali VC me koi aaya -> turant dekho
            room.busy = not_empty or bool(room.members)
    st.no_call = {cid for cid in st.groups if cid not in active}
    st.first_sweep = False
    _retune(st)


async def _poll(st: _State, room: _Room):
    """Ek VC ki poori list lo aur pichhli se milao."""
    people: dict[int, dict] = {}
    offset, total = "", 0
    for _ in range(5):
        res = await st.ub.invoke(raw.functions.phone.GetGroupParticipants(
            call=room.call, ids=[], sources=[], offset=offset, limit=100))
        total = int(getattr(res, "count", 0) or 0)
        info = _infos(getattr(res, "users", []), getattr(res, "chats", []))
        for p in getattr(res, "participants", []) or []:
            if getattr(p, "left", False):
                continue
            pid = _peer_id(getattr(p, "peer", None))
            if pid is not None:
                people[pid] = info.get(pid) or {"name": "Unknown", "username": None, "bot": False, "user": pid > 0}
        offset = getattr(res, "next_offset", "") or ""
        if not offset or not getattr(res, "participants", None):
            break

    if _rooms.get(room.chat_id) is not room:
        return                                         # is beech VC band ho gaya
    room.busy = bool(people)
    if total > BIG_ROOM or offset:
        room.members = None                            # bahut bada VC: list adhoori -> message nahi
        return
    old = room.members
    room.members = people
    if old is None:
        return                                         # pehli list: sirf yaad rakho
    joined = [(pid, info) for pid, info in people.items() if pid not in old]
    left = [(pid, info) for pid, info in old.items() if pid not in people]
    if joined:
        _announce(room.chat_id, JOIN, joined)
    if left:
        _announce(room.chat_id, LEFT, left)


async def _run(st: _State):
    """Ek assistant ka hamesha chalne wala chakkar."""
    await asyncio.sleep(10)                            # bot ko poora chalu ho jane do
    while True:
        try:
            now = _now()
            if now < st.pause_until:
                await asyncio.sleep(min(5, st.pause_until - now))
                continue
            if st.slow > 1 and now > st.slow_until:
                st.slow = 1.0
            if now >= st.next_groups:
                await _load_groups(st)
                st.next_groups = _now() + GROUPS_EVERY
                st.next_sweep = 0.0
            if now >= st.next_sweep:
                await _sweep(st)
                st.next_sweep = _now() + st.sweep_gap
            due = None
            for r in _rooms.values():
                if r.ub is st.ub and (due is None or r.next_poll < due.next_poll):
                    due = r
            now = _now()
            if due is not None and due.next_poll <= now:
                due.next_poll = now + due.gap
                try:
                    await _poll(st, due)
                except errors.FloodWait:
                    raise
                except errors.RPCError as ex:
                    # GROUPCALL_INVALID waghera: VC band ho gaya ya pahunch nahi -> agli jaanch dobara kholegi
                    logger.debug(f"VC notify: poll failed in {due.chat_id}: {ex}")
                    _drop_room(due.chat_id)
                    st.next_sweep = min(st.next_sweep, _now() + 2)
                continue
            wait = min(st.next_sweep, due.next_poll if due else st.next_sweep) - now
            st.wake.clear()
            try:
                await asyncio.wait_for(st.wake.wait(), timeout=max(0.05, min(wait, 1.0)))
            except asyncio.TimeoutError:
                pass
        except errors.FloodWait as fw:
            secs = int(getattr(fw, "value", 10) or 10)
            st.pause_until = _now() + secs + 2
            st.slow = min(st.slow * 2, 8.0)            # Telegram ne roka -> kuch der dheere chalo
            st.slow_until = _now() + 600
            logger.warning(f"VC notify: assistant FloodWait {secs}s, slowing down x{st.slow:g}")
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            logger.warning(f"VC notify loop error: {type(ex).__name__}: {ex}")
            await asyncio.sleep(3)


# ---- Telegram ki apni khabar (turant) -------------------------------------------
def _make_handler(st: _State):
    async def _on_raw(_, update, users, chats):
        try:
            if isinstance(update, raw.types.UpdateGroupCallParticipants):
                chat_id = _call_chat.get(getattr(update.call, "id", None))
                room = _rooms.get(chat_id) if chat_id else None
                if room is None or room.ub is not st.ub or room.members is None:
                    return
                info = _infos(users, chats)
                joined, left = [], []
                for p in update.participants:
                    pid = _peer_id(getattr(p, "peer", None))
                    if pid is None:
                        continue
                    if getattr(p, "left", False):
                        old = room.members.pop(pid, None)
                        if old is not None:
                            left.append((pid, old))
                    elif pid not in room.members:
                        who = info.get(pid) or {"name": "Unknown", "username": None, "bot": False, "user": pid > 0}
                        room.members[pid] = who
                        joined.append((pid, who))
                room.busy = bool(room.members)
                if joined:
                    _announce(room.chat_id, JOIN, joined)
                if left:
                    _announce(room.chat_id, LEFT, left)
                return

            if isinstance(update, raw.types.UpdateGroupCall):
                # VC shuru / band / ginti badli -> turant jaanch
                call = getattr(update, "call", None)
                chat_id = _call_chat.get(getattr(call, "id", None))
                if isinstance(call, raw.types.GroupCallDiscarded):
                    if chat_id:
                        _drop_room(chat_id)
                elif chat_id and chat_id in _rooms and _rooms[chat_id].ub is st.ub:
                    _rooms[chat_id].next_poll = 0.0
                else:
                    st.next_sweep = 0.0                # naya VC: turant dhoondho
                st.wake.set()
        except Exception as ex:
            logger.debug(f"VC notify raw handler: {ex}")
    return _on_raw


def _start():
    asyncio.get_running_loop()               # chalte loop ke bina shuru mat karo
    for ub in list(getattr(userbot, "clients", []) or []):
        try:
            st = _State(ub)
            _states[id(ub)] = st
            ub.add_handler(RawUpdateHandler(_make_handler(st)), group=56)
            _spawn(_run(st))
        except Exception as ex:
            logger.warning(f"VC notify not attached to assistant: {ex}")
    if _states:
        logger.info(f"🔔 VC join/leave notify started on {len(_states)} assistant(s).")


try:
    _start()
except Exception as _ex:
    logger.warning(f"VC notify could not start: {_ex}")
