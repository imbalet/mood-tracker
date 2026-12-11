import asyncio
import os
from datetime import UTC, date, datetime
from uuid import uuid7

import pytest

from mood_tracker.application.contracts.diary import (
    CompleteDay,
    SaveDayValue,
    SkipDayText,
)
from mood_tracker.application.contracts.events import CreateEvent, SaveEventValue
from mood_tracker.application.contracts.questionnaires import AttachFieldToQuestionnaire
from mood_tracker.application.contracts.users import RegisterUser
from mood_tracker.application.use_cases.day_answers import (
    CompleteDayUseCase,
    SaveDayValueUseCase,
    SkipDayTextUseCase,
)
from mood_tracker.application.use_cases.events import (
    CreateEventUseCase,
    SaveEventValueUseCase,
)
from mood_tracker.application.use_cases.fields import AttachFieldToQuestionnaireUseCase
from mood_tracker.application.use_cases.registration import RegisterUserUseCase
from mood_tracker.domain.enums import DayStatus, QuestionnaireKind
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.infrastructure.db.session import create_session_factory
from mood_tracker.infrastructure.db.uow import SqlAlchemyUnitOfWork


class Clock:
    def now(self) -> datetime:
        return datetime(2025, 1, 2, 12, tzinfo=UTC)


class Ids:
    def new(self):
        return uuid7()


async def test_concurrent_day_and_event_answers_survive() -> None:
    engine, factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(RegisterUser(999912, UserTimezone("Europe/Moscow")))
        async with SqlAlchemyUnitOfWork(factory) as uow:
            fields = await uow.fields.list_for_user(user.id)
        state = next(field for field in fields if field.name == "Состояние")
        thoughts = next(field for field in fields if field.name == "Негативные мысли")
        description = next(field for field in fields if field.name == "Описание")
        comment = next(field for field in fields if field.name == "Комментарий")
        target = date(2025, 1, 1)

        async with SqlAlchemyUnitOfWork(factory) as blocker:
            await blocker.users.lock(user.id)
            writes = [
                asyncio.create_task(
                    SaveDayValueUseCase(
                        SqlAlchemyUnitOfWork(factory), Clock(), Ids()
                    ).execute(SaveDayValue(user.id, target, field.id, value))
                )
                for field, value in ((state, 6), (thoughts, 1))
            ]
            await asyncio.sleep(0.1)
            assert all(not task.done() for task in writes)
            await blocker.commit()
        await asyncio.gather(*writes)
        async with SqlAlchemyUnitOfWork(factory) as uow:
            day = await uow.days.get_by_date(user.id, target)
        assert day is not None
        assert day.response.answers[state.id].value == 6
        assert day.response.answers[thoughts.id].value == 1

        await SkipDayTextUseCase(SqlAlchemyUnitOfWork(factory), Clock(), Ids()).execute(
            SkipDayText(user.id, target, comment.id)
        )
        await CompleteDayUseCase(SqlAlchemyUnitOfWork(factory), Clock()).execute(
            CompleteDay(user.id, target)
        )
        await asyncio.gather(
            *(
                SaveDayValueUseCase(
                    SqlAlchemyUnitOfWork(factory), Clock(), Ids()
                ).execute(SaveDayValue(user.id, target, field.id, value))
                for field, value in ((state, 5), (thoughts, 2))
            )
        )
        async with SqlAlchemyUnitOfWork(factory) as uow:
            completed = await uow.days.get_by_date(user.id, target)
        assert completed is not None
        assert completed.status is DayStatus.COMPLETE
        assert completed.response.answers[state.id].value == 5
        assert completed.response.answers[thoughts.id].value == 2
        other = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(RegisterUser(999915, UserTimezone("Europe/Moscow")))
        async with SqlAlchemyUnitOfWork(factory) as uow:
            assert await uow.days.get_by_date(other.id, target) is None
        with pytest.raises(RuntimeError, match="rollback test"):
            async with SqlAlchemyUnitOfWork(factory) as uow:
                await uow.users.lock(user.id)
                changed = await uow.days.get_by_date(user.id, target)
                assert changed is not None
                changed.save_value(state.current_version, 3)
                await uow.days.save(changed)
                raise RuntimeError("rollback test")
        async with SqlAlchemyUnitOfWork(factory) as uow:
            after_rollback = await uow.days.get_by_date(user.id, target)
        assert after_rollback is not None
        assert after_rollback.response.answers[state.id].value == 5

        await AttachFieldToQuestionnaireUseCase(SqlAlchemyUnitOfWork(factory)).execute(
            AttachFieldToQuestionnaire(user.id, state.id, QuestionnaireKind.EVENT)
        )
        event = await CreateEventUseCase(SqlAlchemyUnitOfWork(factory), Ids()).execute(
            CreateEvent(user.id, Clock().now(), user.timezone)
        )
        async with SqlAlchemyUnitOfWork(factory) as blocker:
            await blocker.users.lock(user.id)
            writes = [
                asyncio.create_task(
                    SaveEventValueUseCase(SqlAlchemyUnitOfWork(factory)).execute(
                        SaveEventValue(user.id, event.id, field.id, value)
                    )
                )
                for field, value in ((state, 4), (description, "пример"))
            ]
            await asyncio.sleep(0.1)
            assert all(not task.done() for task in writes)
            await blocker.commit()
        await asyncio.gather(*writes)
        async with SqlAlchemyUnitOfWork(factory) as uow:
            saved = await uow.events.get(user.id, event.id)
        assert saved is not None
        assert saved.response.answers[state.id].value == 4
        assert saved.response.answers[description.id].value == "пример"
    finally:
        await engine.dispose()
