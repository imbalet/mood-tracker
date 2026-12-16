from datetime import time, timedelta
from unittest.mock import AsyncMock

from mood_tracker.application.contracts.users import RegisterUser
from mood_tracker.application.errors import IdentifierCollision
from mood_tracker.application.use_cases import RegisterUserUseCase
from mood_tracker.domain.value_objects import UserTimezone


async def test_register_user_creates_default_profile_and_fields(
    uow, clock, id_generator
) -> None:
    uow.users.get_by_telegram_id = AsyncMock(return_value=None)
    use_case = RegisterUserUseCase(uow, clock, id_generator)

    user = await use_case.execute(RegisterUser(42, UserTimezone("Europe/Moscow")))

    assert user.telegram_id == 42
    uow.users.add.assert_awaited_once_with(user)
    assert uow.fields.add.await_count == 4
    settings = uow.notification_settings.add.await_args.args[0]
    assert (settings.user_id, settings.is_enabled, settings.reminder_time) == (
        user.id,
        False,
        time(20),
    )
    assert settings.repeat_interval == timedelta(days=1)
    assert settings.max_reminders_per_day == 1
    uow.commit.assert_awaited_once()


async def test_register_user_retries_after_identifier_collision(
    uow, clock, id_generator, caplog
) -> None:
    uow.users.get_by_telegram_id = AsyncMock(side_effect=[None, None])
    uow.commit = AsyncMock(side_effect=[IdentifierCollision(), None])
    use_case = RegisterUserUseCase(uow, clock, id_generator)

    await use_case.execute(RegisterUser(42, UserTimezone("Europe/Moscow")))

    assert uow.users.add.await_count == 2
    assert uow.commit.await_count == 2
    assert (
        "Retrying transaction after uniqueness conflict (attempt 1 of 3)" in caplog.text
    )


async def test_registration_returns_existing_profile_without_recreating_defaults(
    uow, clock, id_generator, user_factory
) -> None:
    existing = user_factory.build()
    uow.users.get_by_telegram_id = AsyncMock(return_value=existing)
    user = await RegisterUserUseCase(uow, clock, id_generator).execute(
        RegisterUser(existing.telegram_id, existing.timezone)
    )
    assert user is existing
    uow.users.add.assert_not_awaited()
    uow.notification_settings.add.assert_not_awaited()
