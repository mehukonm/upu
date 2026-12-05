# ==============================================================================
# bot.py - Main Bot Client Manager
# ==============================================================================
# This file manages the main Telegram bot client.
# Features:
# - Extends the Pyrogram client
# - Handles bot login and connection
# - Starts and stops the bot
# - Sets owner, logger, and sudo filters
# - Stores bot details
# ==============================================================================

import pyrogram
from typing import Optional

from IstkharMusic import config, logger


class Bot(pyrogram.Client):

    # Sets up the bot and handles starting and stopping it.

    def __init__(self):
        # Initialize the bot client.
        super().__init__(
            name="IstkharMusic",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
            parse_mode=pyrogram.enums.ParseMode.HTML,
            max_concurrent_transmissions=7,
            link_preview_options=pyrogram.types.LinkPreviewOptions(
                is_disabled=True),
        )

        self.owner: int = config.OWNER_ID
        self.logger: int = config.LOG_GROUP_ID
        self.bl_users: pyrogram.filters.Filter = pyrogram.filters.user()
        self.sudoers: set = {self.owner}  # keep track of sudo users
        self.sudo_filter: pyrogram.filters.Filter = pyrogram.filters.user(
            self.owner)

        # These will be set after boot()
        self.id: Optional[int] = None
        self.name: Optional[str] = None
        self.username: Optional[str] = None
        self.mention: Optional[str] = None

    async def boot(self) -> None:

        # Start the bot and complete the setup.

        await super().start()

        # Set bot information
        self.id = self.me.id
        self.name = self.me.first_name
        self.username = self.me.username
        self.mention = self.me.mention

        # Verify logger group access when a logger group is configured.
        if not self.logger:
            logger.warning("Logger group is not configured; continuing without startup log-group validation.")
            logger.info(f"🤖 Bot started successfully as @{self.username}")
            return

        try:
            await self.send_message(self.logger, "🤖 Bot Started")
            member = await self.get_chat_member(self.logger, self.id)
        except Exception as ex:
            logger.warning(
                "Logger group %s is unavailable or inaccessible during startup; continuing without it. Reason: %s",
                self.logger,
                ex,
            )
            logger.info(f"🤖 Bot started successfully as @{self.username}")
            return

        # Verify admin status
        if member.status != pyrogram.enums.ChatMemberStatus.ADMINISTRATOR:
            logger.warning(
                "Bot is not an administrator in logger group %s; continuing without logger-group validation.",
                self.logger,
            )
            logger.info(f"🤖 Bot started successfully as @{self.username}")
            return

        logger.info(f"🤖 Bot started successfully as @{self.username}")

    async def exit(self) -> None:

        # Stop the bot.
        await super().stop()
        logger.info("🤖 Bot client stopped.")
