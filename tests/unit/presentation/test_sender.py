from unittest.mock import AsyncMock, patch

import pytest
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.methods import EditMessageText, SendMessage

from mood_tracker.application.ports import NotificationResult
from mood_tracker.application.ports.notifications import NotificationRateLimited
from mood_tracker.presentation.utils.sender import Sender, _is_not_modified


def test_not_modified_error_is_a_successful_noop() -> None:
    error = TelegramBadRequest(
        EditMessageText(chat_id=1, message_id=1, text="same"),
        "Bad Request: message is not modified",
    )

    assert _is_not_modified(error)


def test_other_bad_request_is_not_a_noop() -> None:
    error = TelegramBadRequest(
        EditMessageText(chat_id=1, message_id=1, text="same"),
        "Bad Request: message to edit not found",
    )

    assert not _is_not_modified(error)


async def test_reminder_retries_transient_error_then_succeeds(user_factory) -> None:
    bot = AsyncMock()
    error = TelegramNetworkError(SendMessage(chat_id=1, text="test"), "network")
    bot.send_message.side_effect = [error, error, object()]
    with patch(
        "mood_tracker.presentation.utils.sender.asyncio.sleep", new_callable=AsyncMock
    ) as sleep:
        result = await Sender(bot).send_daily_reminder(user_factory.build())
    assert result is NotificationResult.SENT
    assert bot.send_message.await_count == 3
    assert [call.args[0] for call in sleep.await_args_list] == [1, 2]


async def test_reminder_only_identifies_exact_block(user_factory) -> None:
    for message, expected in (
        ("Forbidden: bot was blocked by the user", NotificationResult.BLOCKED),
        ("Forbidden: user is deactivated", NotificationResult.FAILED),
    ):
        bot = AsyncMock()
        bot.send_message.side_effect = TelegramForbiddenError(
            SendMessage(chat_id=1, text="test"), message
        )
        assert await Sender(bot).send_daily_reminder(user_factory.build()) is expected
        assert bot.send_message.await_count == 1


async def test_reminder_respects_long_rate_limit(user_factory) -> None:
    bot = AsyncMock()
    bot.send_message.side_effect = TelegramRetryAfter(
        SendMessage(chat_id=1, text="test"), "rate limit", retry_after=31
    )
    with pytest.raises(NotificationRateLimited) as error:
        await Sender(bot).send_daily_reminder(user_factory.build())
    assert error.value.retry_after == 31
    assert bot.send_message.await_count == 1


async def test_reminder_exhausts_three_attempts(user_factory) -> None:
    bot = AsyncMock()
    bot.send_message.side_effect = TimeoutError()
    with patch(
        "mood_tracker.presentation.utils.sender.asyncio.sleep", new_callable=AsyncMock
    ):
        result = await Sender(bot).send_daily_reminder(user_factory.build())
    assert result is NotificationResult.FAILED
    assert bot.send_message.await_count == 3


async def test_reminder_waits_for_short_rate_limit(user_factory) -> None:
    bot = AsyncMock()
    bot.send_message.side_effect = [
        TelegramRetryAfter(SendMessage(chat_id=1, text="test"), "limit", retry_after=7),
        object(),
    ]
    with patch(
        "mood_tracker.presentation.utils.sender.asyncio.sleep", new_callable=AsyncMock
    ) as sleep:
        result = await Sender(bot).send_daily_reminder(user_factory.build())
    assert result is NotificationResult.SENT
    sleep.assert_awaited_once_with(7)
