"""Resilient Telegram message delivery shared by presentation handlers."""

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputRichMessage,
    Message,
)

from mood_tracker.application.ports import NotificationResult
from mood_tracker.application.ports.notifications import NotificationRateLimited
from mood_tracker.domain.entities import UserProfile
from mood_tracker.presentation.callbacks.navigation import (
    MenuCallback,
    MenuSection,
)

logger = logging.getLogger(__name__)


class Sender:
    """Handle Telegram API failures for outgoing messages."""

    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def answer(
        self,
        message: Message,
        text: str,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> Message | None:
        """Send a reply while applying Telegram error handling."""
        return await self._send(message.chat.id, text, reply_markup)

    async def answer_rich(
        self,
        message: Message,
        rich_message: InputRichMessage,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> Message | None:
        """Send a structured rich message with optional interactive controls."""
        try:
            return await self._bot.send_rich_message(
                chat_id=message.chat.id,
                rich_message=rich_message,
                reply_markup=reply_markup,
            )
        except TelegramBadRequest, TelegramForbiddenError:
            logger.exception(
                "Telegram rejected rich message for chat %s", message.chat.id
            )
            return None

    async def send_daily_reminder(self, user: UserProfile) -> NotificationResult:
        """Send a reminder directly to a registered Telegram chat."""
        for attempt in range(3):
            try:
                async with asyncio.timeout(30):
                    await self._bot.send_message(
                        chat_id=user.telegram_id,
                        text=(
                            "📝 Напоминание: запись о сегодняшнем состоянии "
                            "ещё не завершена."
                        ),
                        reply_markup=InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        callback_data=MenuCallback(
                                            section=MenuSection.TODAY
                                        ).pack(),
                                        text="Заполнить",
                                    )
                                ]
                            ]
                        ),
                    )
                logger.info("Reminder sent for user %s", user.id)
                return NotificationResult.SENT
            except TelegramForbiddenError as error:
                if error.message.removeprefix("Forbidden: ").strip() == (
                    "bot was blocked by the user"
                ):
                    logger.warning("Reminder disabled: bot blocked by user %s", user.id)
                    return NotificationResult.BLOCKED
                logger.warning("Telegram forbids reminder for user %s", user.id)
                return NotificationResult.FAILED
            except TelegramRetryAfter as error:
                delay = error.retry_after
                if delay > 30 or attempt == 2:
                    logger.warning("Reminder rate limited for user %s", user.id)
                    raise NotificationRateLimited(delay) from error
            except (TelegramNetworkError, TelegramServerError, TimeoutError) as error:
                if attempt == 2:
                    logger.warning(
                        "Reminder failed for user %s: %s", user.id, type(error).__name__
                    )
                    return NotificationResult.FAILED
                delay = attempt + 1
            except TelegramBadRequest:
                logger.warning("Telegram rejected reminder for user %s", user.id)
                return NotificationResult.FAILED
            await asyncio.sleep(delay)
        raise AssertionError("Reminder retry loop must return")

    async def edit(
        self,
        message: Message,
        text: str,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> Message | bool | None:
        """Edit an existing bot message, returning None when it cannot be changed."""
        return await self.edit_by_id(
            message.chat.id, message.message_id, text, reply_markup
        )

    async def edit_by_id(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> Message | bool | None:
        """Edit a known interactive message in one chat."""
        try:
            return await self._bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=reply_markup,
            )
        except TelegramBadRequest as error:
            if _is_not_modified(error):
                return True
            return None

    async def edit_rich_by_id(
        self,
        chat_id: int,
        message_id: int,
        rich_message: InputRichMessage,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> Message | bool | None:
        """Replace the content of a known message with a rich message."""
        try:
            return await self._bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                rich_message=rich_message,
                reply_markup=reply_markup,
            )
        except TelegramBadRequest as error:
            if _is_not_modified(error):
                return True
            return None

    async def delete(self, message: Message) -> None:
        """Remove a user message after its content has been processed."""
        await self.delete_by_id(message.chat.id, message.message_id)

    async def delete_by_id(self, chat_id: int, message_id: int) -> None:
        """Remove a message when the bot is allowed to do so."""
        try:
            await self._bot.delete_message(chat_id=chat_id, message_id=message_id)
        except TelegramBadRequest:
            return

    async def _send(
        self, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None
    ) -> Message | None:
        for _ in range(3):
            try:
                return await self._bot.send_message(
                    chat_id, text, reply_markup=reply_markup
                )
            except TelegramRetryAfter as error:
                logger.warning(
                    "Telegram flood wait for chat %s: %s", chat_id, error.retry_after
                )
                return None
            except TelegramForbiddenError:
                logger.info("Bot is blocked by chat %s", chat_id)
                return None
            except TelegramBadRequest:
                logger.exception("Telegram rejected message for chat %s", chat_id)
                return None
        return None


def _is_not_modified(error: TelegramBadRequest) -> bool:
    """Whether Telegram rejected an edit solely because it was a no-op."""
    return "message is not modified" in str(error).casefold()
