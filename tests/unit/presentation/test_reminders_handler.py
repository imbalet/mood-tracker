from datetime import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid7

import pytest

from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.presentation.handlers.reminders import reminders


@pytest.mark.parametrize(
    ("command", "profile_exists", "expected"),
    [
        ("/reminders on", False, "Сначала открой бота командой /start."),
        ("/reminders", True, "Использование: /reminders on 20:00 или /reminders off"),
        ("/reminders on bad", True, "Время укажи в формате ЧЧ:ММ, например 20:00."),
        (
            "/reminders on 22:30",
            True,
            "Напоминания включены. Каждый день в 22:30 (UTC).",
        ),
        ("/reminders off", True, "Напоминания выключены."),
    ],
)
async def test_reminders_feedback(command, profile_exists, expected) -> None:
    profile = SimpleNamespace(id=uuid7(), timezone=UserTimezone("UTC"))
    services = Mock()
    services.get_user_by_telegram_id.return_value.execute = AsyncMock(
        return_value=profile if profile_exists else None
    )
    services.set_reminder_settings.return_value.execute = AsyncMock()
    message = SimpleNamespace(text=command, answer=AsyncMock())
    await reminders(message, 123, services)
    message.answer.assert_awaited_once_with(expected)
    if command == "/reminders on 22:30":
        saved = services.set_reminder_settings.return_value.execute.await_args.args[0]
        assert saved.user_id == profile.id and saved.reminder_time == time(22, 30)
    elif command == "/reminders off":
        assert not services.set_reminder_settings.return_value.execute.await_args.args[
            0
        ].is_enabled
    else:
        services.set_reminder_settings.assert_not_called()
