import os
from datetime import UTC, date, datetime
from uuid import uuid7

import pytest

from mood_tracker.application.contracts.diary import CompleteDay, SaveDayValue
from mood_tracker.application.contracts.questionnaires import SetFieldDefault
from mood_tracker.application.contracts.users import RegisterUser
from mood_tracker.application.errors import FieldNotFound
from mood_tracker.application.use_cases.day_answers import (
    CompleteDayUseCase,
    SaveDayValueUseCase,
)
from mood_tracker.application.use_cases.fields import SetFieldDefaultUseCase
from mood_tracker.application.use_cases.registration import RegisterUserUseCase
from mood_tracker.domain.entities import FieldDefault
from mood_tracker.domain.enums import DayStatus
from mood_tracker.domain.errors import IncompleteDay
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.infrastructure.db.session import create_session_factory
from mood_tracker.infrastructure.db.uow import SqlAlchemyUnitOfWork


class Clock:
    def now(self) -> datetime:
        return datetime(2025, 1, 2, 12, tzinfo=UTC)


class Ids:
    def new(self):
        return uuid7()


async def test_defaults_and_explicit_day_completion_persist() -> None:
    engine, factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(RegisterUser(999917, UserTimezone("UTC")))
        other = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(RegisterUser(999918, UserTimezone("UTC")))
        async with SqlAlchemyUnitOfWork(factory) as uow:
            fields = await uow.fields.list_for_user(user.id)
        state = next(field for field in fields if field.name == "Состояние")
        thoughts = next(field for field in fields if field.name == "Негативные мысли")
        comment = next(field for field in fields if field.name == "Комментарий")
        target = date(2025, 1, 2)
        with pytest.raises(FieldNotFound):
            await SetFieldDefaultUseCase(SqlAlchemyUnitOfWork(factory)).execute(
                SetFieldDefault(other.id, thoughts.id, FieldDefault(1))
            )
        await SetFieldDefaultUseCase(SqlAlchemyUnitOfWork(factory)).execute(
            SetFieldDefault(user.id, thoughts.id, FieldDefault(1))
        )
        await SaveDayValueUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(SaveDayValue(user.id, target, state.id, 5))
        async with SqlAlchemyUnitOfWork(factory) as uow:
            draft = await uow.days.get_by_date(user.id, target)
        assert draft is not None and draft.status is DayStatus.DRAFT
        await CompleteDayUseCase(SqlAlchemyUnitOfWork(factory), Clock()).execute(
            CompleteDay(user.id, target)
        )
        async with SqlAlchemyUnitOfWork(factory) as uow:
            complete = await uow.days.get_by_date(user.id, target)
            saved_field = await uow.fields.get(user.id, thoughts.id)
        assert complete is not None and complete.status is DayStatus.COMPLETE
        assert complete.response.answers[thoughts.id].value == 1
        assert complete.response.progress[comment.id].skipped
        assert saved_field is not None and saved_field.default == FieldDefault(1)
        with pytest.raises(IncompleteDay):
            await CompleteDayUseCase(SqlAlchemyUnitOfWork(factory), Clock()).execute(
                CompleteDay(other.id, target)
            )
    finally:
        await engine.dispose()
