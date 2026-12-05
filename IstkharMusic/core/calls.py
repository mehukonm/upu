import asyncio
import logging

try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from pytgcalls import PyTgCalls

try:
    from IstkharMusic.core.call_manager import (
        CallsUtils, PyTgCallsErrorFilter, CallsManager, CallPlayer, CallControls, CallQueue,
    )
except ModuleNotFoundError as exc:
    if exc.name != "IstkharMusic.core.call_manager":
        raise
    try:
        from IstkharMusic.call_manager import (
            CallsUtils, PyTgCallsErrorFilter, CallsManager, CallPlayer, CallControls, CallQueue,
        )
    except ModuleNotFoundError as exc2:
        if exc2.name != "IstkharMusic.call_manager":
            raise
        from call_manager import (
            CallsUtils, PyTgCallsErrorFilter, CallsManager, CallPlayer, CallControls, CallQueue,
        )

from pyrogram.types import Message
from IstkharMusic.helpers import Media, Track


logging.getLogger('pyrogram.dispatcher').addFilter(PyTgCallsErrorFilter())


class TgCall(PyTgCalls):
    def __init__(self):
        self.clients = []
        self._chat_locks = {}
        self._session_gen = {}
        self._track_index = {}
        self._pending_transitions = set()

        self._utils = CallsUtils(self)
        self._manager = CallsManager(self)
        self._player = CallPlayer(self)
        self._controls = CallControls(self)
        self._queue = CallQueue(self)

    def get_lock(self, chat_id: int) -> asyncio.Lock:
        if chat_id not in self._chat_locks:
            self._chat_locks[chat_id] = asyncio.Lock()
        return self._chat_locks[chat_id]

    async def boot(self) -> None:
        return await self._manager.boot()

    async def ping(self) -> float:
        return await self._manager.ping()

    async def pause(self, chat_id: int) -> bool:
        return await self._controls.pause(chat_id)

    async def resume(self, chat_id: int) -> bool:
        return await self._controls.resume(chat_id)

    async def stop(self, chat_id: int) -> None:
        return await self._controls.stop(chat_id)

    async def seek_stream(self, chat_id: int, seconds: int) -> bool:
        return await self._controls.seek_stream(chat_id, seconds)

    async def play_media(
        self,
        chat_id: int,
        message: Message | None,
        media: Media | Track,
        seek_time: int = 0,
    ) -> None:
        return await self._player.play_media(chat_id, message, media, seek_time)

    async def replay(self, chat_id: int) -> None:
        return await self._queue.replay(chat_id)

    async def play_next(self, chat_id: int, expected_index: int | None = None) -> None:
        return await self._queue.play_next(chat_id, expected_index)

    async def play_previous(self, chat_id: int) -> bool:
        return await self._queue.play_previous(chat_id)