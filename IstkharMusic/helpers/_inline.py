# ==============================================================================
# _inline.py - Keyboard Buttons
# ==============================================================================
# Helper methods to generate all the inline keyboards (play controls, help menus, etc).
# ==============================================================================

import random

from pyrogram import enums, types

from IstkharMusic import app, config, db, lang



from IstkharMusic.helpers._btn import blue, green
from IstkharMusic.helpers._helpui import INDEX_PAGES, SECTION_PAGE


class Inline:
    def __init__(self):
        self.ikm = types.InlineKeyboardMarkup
        self.ikb = types.InlineKeyboardButton

    def gb(self, **kw) -> types.InlineKeyboardButton:
        """Green (rich) button."""
        text = kw.pop("text")
        return green(text, **kw)

    def _rand_style(self):
        """Ab koi random colour nahi - sab buttons green."""
        return None

    def cb(self, text: str, style=None, **kw) -> types.InlineKeyboardButton:
        """Play panel ka blue button (style argument ignore hota hai)."""
        return blue(text, **kw)

    @staticmethod
    def progress_bar(played: int, duration: int, size: int = 12) -> str:
        """Hindi bot ka bar:  ───▷─────────"""
        ratio = (played / duration) if duration else 0
        pos = min(size - 1, max(0, int(ratio * size)))
        return "─" * pos + "▷" + "─" * (size - 1 - pos)

    def cancel_dl(self, text) -> types.InlineKeyboardMarkup:
        return self.ikm([[self.gb(text=text, callback_data=f"cancel_dl")]])

    def controls(
        self,
        chat_id: int,
        status: str = None,
        timer: str = None,
        remove: bool = False,
        is_playing: bool = True,
    ) -> types.InlineKeyboardMarkup:
        """Play panel (Hindi/Shivi bot ka layout). Har render par random colour -
        timer har 20 sec me panel edit karta hai, isliye colour badalta rehta hai.

            [ 00:42 ───▷───────── 03:30 ]
            [ ▷ ][ II ][ ➕ ][ ‣‣I ][ ▢ ]
            [   🔁 ᴀᴜᴛᴏᴘʟᴀʏ: ᴏɴ/ᴏꜰꜰ   ]
            [        • ᴄʟᴏsє •        ]
        """
        style = self._rand_style()
        keyboard = []
        if status:
            keyboard.append(
                [self.cb(status, style, callback_data=f"controls status {chat_id}")]
            )
        elif timer:
            keyboard.append(
                [self.cb(timer, style, callback_data=f"controls status {chat_id}")]
            )

        if not remove:
            keyboard.append(
                [
                    self.cb("▷", style, callback_data=f"controls resume {chat_id}"),
                    self.cb("II", style, callback_data=f"controls pause {chat_id}"),
                    self.cb(
                        "➕", style,
                        url=f"https://t.me/{app.username}?startgroup=true",
                    ),
                    self.cb("‣‣I", style, callback_data=f"controls skip {chat_id}"),
                    self.cb("▢", style, callback_data=f"controls stop {chat_id}"),
                ]
            )
            on = db.autoplay_state.get(chat_id, False)
            keyboard.append(
                [
                    self.cb(
                        "🔁 ᴀᴜᴛᴏᴘʟᴀʏ: ᴏɴ ✅" if on else "🔁 ᴀᴜᴛᴏᴘʟᴀʏ: ᴏꜰꜰ",
                        style,
                        callback_data=f"controls autoplay {chat_id}",
                    )
                ]
            )
            keyboard.append(
                [self.cb("• ᴄʟᴏsє •", style, callback_data=f"controls close {chat_id}")]
            )
        return self.ikm(keyboard)

    def help_markup(
        self, _lang: dict = None, back: bool = False, page: int = 1, section: str = None
    ) -> types.InlineKeyboardMarkup:
        """back=True -> section screen (sirf BACK TO INDEX, usi page par).
        back=False -> Command Index grid ka page 1 ya 2."""
        if back:
            to = "help_page2" if SECTION_PAGE.get(section) == 2 else "help_main"
            return self.ikm([[self.gb(text="‹ BACK TO INDEX", callback_data=to)]])
        page = 2 if page == 2 else 1
        rows = [
            [self.gb(text=label, callback_data=f"help_{key}") for key, label in row]
            for row in INDEX_PAGES[page - 1]
        ]
        if page == 1:
            rows.append([self.gb(text="NEXT ›", callback_data="help_page2")])
            rows.append([self.gb(text="‹ BACK", callback_data="start")])
        else:
            rows.append([self.gb(text="‹ PREV", callback_data="help_main")])
        return self.ikm(rows)

    def ping_markup(self, text: str) -> types.InlineKeyboardMarkup:
        return self.ikm([
            [
                self.gb(text="📢 Channel", url=config.SUPPORT_CHANNEL),
                self.gb(text="🆘 Support", url=config.SUPPORT_CHAT),
            ],
            [
                self.gb(text="➕ Add Me to Your Group", url=f"https://t.me/{app.username}?startgroup=true"),
            ]
        ])

    def play_queued(
        self, chat_id: int, item_id: str, _text: str
    ) -> types.InlineKeyboardMarkup:
        style = self._rand_style()
        return self.ikm(
            [
                [
                    self.cb("▷", style, callback_data=f"controls resume {chat_id}"),
                    self.cb("II", style, callback_data=f"controls pause {chat_id}"),
                    self.cb("‣‣I", style, callback_data=f"controls skip {chat_id}"),
                    self.cb("▢", style, callback_data=f"controls stop {chat_id}"),
                ],
                [
                    self.cb("• ᴄʟᴏsє •", style, callback_data=f"controls close {chat_id}"),
                ],
            ]
        )

    def queue_markup(
        self, chat_id: int, _text: str, playing: bool
    ) -> types.InlineKeyboardMarkup:
        _action = "pause" if playing else "resume"
        return self.ikm(
            [[self.cb(
                _text, callback_data=f"controls {_action} {chat_id} q")]]
        )

    def settings_markup(
        self, lang: dict, admin_only: bool, language: str, chat_id: int
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.gb(
                        text=lang["play_mode"] + " ➜",
                        callback_data=f"controls status {chat_id}",
                    ),
                    self.gb(
                        text="✅ ON" if admin_only else "❌ OFF",
                        callback_data="playmode",
                    ),
                ],
            ]
        )

    def start_key(
        self, lang: dict = None, private: bool = False
    ) -> types.InlineKeyboardMarkup:
        rows = [
            [self.gb(text="+ Add to Group",
                     url=f"https://t.me/{app.username}?startgroup=true")],
            [self.gb(text="⌘ ❓ help & Commands", callback_data="help")],
        ]
        link_row = []
        if config.SUPPORT_CHAT:
            link_row.append(self.gb(text="💬 Support", url=config.SUPPORT_CHAT))
        if config.SUPPORT_CHANNEL:
            link_row.append(self.gb(text="📣 Updates", url=config.SUPPORT_CHANNEL))
        if link_row:
            rows.append(link_row)
        if config.DEV_LINK:
            rows.append([self.gb(text="🧑‍💻 Developer", url=config.DEV_LINK)])
        return self.ikm(rows)

    def yt_key(self, link: str) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.gb(text="Copy Link", copy_text=link),
                    self.gb(text="Open in Youtube", url=link),
                ],
            ]
        )
