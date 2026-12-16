from datetime import time, timedelta
from unittest.mock import AsyncMock

import pytest

from mood_tracker.application.contracts.users import SetReminderSettings
from mood_tracker.application.use_cases.registration import SetReminderSettingsUseCase
from mood_tracker.domain.entities import NotificationSettings


@pytest.mark.parametrize("existing", [False, True])
async def test_reminder_settings_create_or_update(uow, user_factory, existing) -> None:
    user = user_factory.build()
    uow.users.get = AsyncMock(return_value=user)
    old = NotificationSettings(
        user_id=user.id,
        is_enabled=False,
        reminder_time=time(20),
        repeat_interval=timedelta(days=1),
        max_reminders_per_day=1,
    )
    uow.notification_settings.get = AsyncMock(return_value=old if existing else None)
    result = await SetReminderSettingsUseCase(uow).execute(
        SetReminderSettings(user.id, True, time(22, 30), timedelta(hours=2), 3)
    )
    assert (
        result.is_enabled,
        result.reminder_time,
        result.repeat_interval,
        result.max_reminders_per_day,
    ) == (True, time(22, 30), timedelta(hours=2), 3)
    (
        uow.notification_settings.save if existing else uow.notification_settings.add
    ).assert_awaited_once_with(result)
    uow.commit.assert_awaited_once()


@pytest.mark.parametrize(
    ("interval", "count"),
    [(timedelta(0), 1), (timedelta(seconds=-1), 1), (timedelta(seconds=1), 0)],
)
async def test_reminder_settings_reject_invalid_bounds(
    uow, user_factory, interval, count
) -> None:
    user = user_factory.build()
    uow.users.get = AsyncMock(return_value=user)
    with pytest.raises(ValueError):
        await SetReminderSettingsUseCase(uow).execute(
            SetReminderSettings(user.id, True, time(20), interval, count)
        )
    uow.commit.assert_not_awaited()
