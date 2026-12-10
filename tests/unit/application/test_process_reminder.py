from datetime import date, datetime, time, timedelta
from unittest.mock import AsyncMock

from mood_tracker.application.ports import (
    NotificationDeliveryStatus,
    NotificationResult,
)
from mood_tracker.application.ports.notifications import NotificationRateLimited
from mood_tracker.application.ports.repositories import NotificationDelivery
from mood_tracker.application.use_cases import ProcessReminderUseCase
from mood_tracker.domain.entities import NotificationSettings
from mood_tracker.domain.enums import DayStatus
from mood_tracker.domain.reminder_policy import ReminderPolicy


async def test_process_reminder_claims_sends_and_marks_delivery(
    uow, user_factory, clock
) -> None:
    user = user_factory.build()
    sender = AsyncMock()
    sender.send_daily_reminder.return_value = NotificationResult.SENT
    uow.users.get = AsyncMock(return_value=user)
    uow.notification_settings.get = AsyncMock(
        return_value=NotificationSettings(
            user_id=user.id,
            is_enabled=True,
            reminder_time=time(10),
            repeat_interval=timedelta(hours=2),
            max_reminders_per_day=2,
        )
    )
    uow.days.get_by_date = AsyncMock(return_value=None)
    uow.notification_deliveries.get_deliveries = AsyncMock(
        return_value=[NotificationDelivery(1, NotificationDeliveryStatus.sent)]
    )
    uow.notification_deliveries.try_claim = AsyncMock(return_value=True)
    uow.notification_deliveries.mark_sent = AsyncMock()

    await ProcessReminderUseCase(
        uow, sender, ReminderPolicy(timedelta(hours=4)), clock
    ).execute(user.id)

    sender.send_daily_reminder.assert_awaited_once_with(user)
    uow.notification_deliveries.try_claim.assert_awaited_once()
    uow.notification_deliveries.mark_sent.assert_awaited_once()
    assert uow.commit.await_count == 2


async def test_failed_or_blocked_reminder_is_not_marked_sent(
    uow, user_factory, clock
) -> None:
    user = user_factory.build()
    settings = NotificationSettings(
        user_id=user.id,
        is_enabled=True,
        reminder_time=time(14),
        repeat_interval=timedelta(hours=2),
        max_reminders_per_day=1,
    )
    uow.users.get = AsyncMock(return_value=user)
    uow.notification_settings.get = AsyncMock(return_value=settings)
    uow.days.get_by_date = AsyncMock(return_value=None)
    uow.notification_deliveries.get_deliveries = AsyncMock(return_value=[])
    uow.notification_deliveries.try_claim = AsyncMock(return_value=True)
    for result in (NotificationResult.FAILED, NotificationResult.BLOCKED):
        sender = AsyncMock()
        sender.send_daily_reminder.return_value = result
        await ProcessReminderUseCase(
            uow, sender, ReminderPolicy(timedelta(hours=4)), clock
        ).execute(user.id)
        uow.notification_deliveries.mark_sent.assert_not_awaited()
    assert settings.is_enabled is False
    uow.notification_settings.save.assert_awaited_once_with(settings)


async def test_process_reminder_does_not_send_for_completed_day(
    uow, user_factory, day_factory, clock
) -> None:
    user = user_factory.build()
    sender = AsyncMock()
    uow.users.get = AsyncMock(return_value=user)
    uow.notification_settings.get = AsyncMock(
        return_value=NotificationSettings(
            user_id=user.id,
            is_enabled=True,
            reminder_time=time(10),
            repeat_interval=timedelta(hours=2),
            max_reminders_per_day=2,
        )
    )
    uow.days.get_by_date = AsyncMock(
        return_value=day_factory.build(user_id=user.id, status=DayStatus.COMPLETE)
    )
    uow.notification_deliveries.get_deliveries = AsyncMock(return_value=[])

    await ProcessReminderUseCase(
        uow, sender, ReminderPolicy(timedelta(minutes=30)), clock
    ).execute(user.id)

    sender.send_daily_reminder.assert_not_awaited()
    uow.notification_deliveries.try_claim.assert_not_awaited()


async def test_rate_limit_defers_without_marking_sent(uow, user_factory, clock) -> None:
    user = user_factory.build()
    uow.users.get = AsyncMock(return_value=user)
    uow.notification_settings.get = AsyncMock(
        return_value=NotificationSettings(
            user_id=user.id,
            is_enabled=True,
            reminder_time=time(14),
            repeat_interval=timedelta(days=1),
            max_reminders_per_day=1,
        )
    )
    uow.days.get_by_date = AsyncMock(return_value=None)
    uow.notification_deliveries.get_deliveries = AsyncMock(return_value=[])
    uow.notification_deliveries.try_claim = AsyncMock(return_value=True)
    sender = AsyncMock()
    sender.send_daily_reminder.side_effect = NotificationRateLimited(900)
    await ProcessReminderUseCase(
        uow, sender, ReminderPolicy(timedelta(hours=4)), clock
    ).execute(user.id)
    uow.notification_deliveries.defer_until.assert_awaited_once_with(
        user.id,
        user.timezone.local_date_at(clock.now()),
        1,
        clock.now() + timedelta(seconds=900),
    )
    uow.notification_deliveries.mark_sent.assert_not_awaited()


def test_reminder_window_and_sent_delivery(user_factory) -> None:
    settings = NotificationSettings(
        user_id=user_factory.build().id,
        is_enabled=True,
        reminder_time=time(10),
        repeat_interval=timedelta(days=1),
        max_reminders_per_day=1,
    )
    policy = ReminderPolicy(timedelta(minutes=30))
    day = date(2025, 1, 2)
    for now, sent, expected in (
        (datetime(2025, 1, 2, 10, 30), set(), 1),
        (datetime(2025, 1, 2, 10, 31), set(), None),
        (datetime(2025, 1, 2, 10, 10), {1}, None),
    ):
        assert (
            policy.evaluate(settings, now, day, sent, False).reminder_number == expected
        )
