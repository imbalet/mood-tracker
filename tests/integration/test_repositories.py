import asyncio
import os
from datetime import UTC, date, datetime, timedelta
from uuid import uuid7

import pytest
from sqlalchemy import update

from mood_tracker.application.contracts.events import CreateEvent
from mood_tracker.application.contracts.questionnaires import (
    AttachFieldToQuestionnaire,
    MoveQuestionnaireField,
)
from mood_tracker.application.contracts.users import RegisterUser
from mood_tracker.application.errors import IdentifierCollision
from mood_tracker.application.use_cases import CreateEventUseCase, RegisterUserUseCase
from mood_tracker.application.use_cases.fields import (
    AttachFieldToQuestionnaireUseCase,
    MoveQuestionnaireFieldUseCase,
)
from mood_tracker.domain.enums import (
    MoveDirection,
    QuestionnaireFieldRole,
    QuestionnaireKind,
)
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.infrastructure.db.models import NotificationDeliveriesOrm
from mood_tracker.infrastructure.db.session import create_session_factory
from mood_tracker.infrastructure.db.uow import SqlAlchemyUnitOfWork


class FixedClock:
    def now(self) -> datetime:
        return datetime(2025, 1, 2, tzinfo=UTC)


class Uuid7Generator:
    def new(self):
        return uuid7()


async def test_register_persists_user_and_default_fields() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        use_case = RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        )
        user = await use_case.execute(
            RegisterUser(123456, UserTimezone("Europe/Moscow"))
        )
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            loaded = await uow.users.get(user.id)
            fields = await uow.fields.list_for_user(user.id)
            day_questionnaire = await uow.questionnaires.get(
                user.id, QuestionnaireKind.DAY
            )

        assert loaded == user
        assert len(fields) == 4
        assert day_questionnaire is not None
        assert any(
            placement.role is QuestionnaireFieldRole.DAY_STATE
            for placement in day_questionnaire.fields.values()
        )
    finally:
        await engine.dispose()


async def test_event_persists_without_questionnaire_snapshot() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        ).execute(RegisterUser(234567, UserTimezone("Europe/Moscow")))
        event = await CreateEventUseCase(
            SqlAlchemyUnitOfWork(session_factory), Uuid7Generator()
        ).execute(
            CreateEvent(
                user.id,
                datetime(2025, 1, 2, 12, tzinfo=UTC),
                user.timezone,
            )
        )
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            loaded = await uow.events.get(user.id, event.id)

        assert loaded is not None
        assert loaded.occurred_timezone == user.timezone
        assert loaded.response.answers == {}
    finally:
        await engine.dispose()


async def test_questionnaire_rejects_duplicate_field_order() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        ).execute(RegisterUser(345678, UserTimezone("Europe/Moscow")))

        with pytest.raises(IdentifierCollision):
            async with SqlAlchemyUnitOfWork(session_factory) as uow:
                questionnaire = await uow.questionnaires.get(
                    user.id, QuestionnaireKind.DAY
                )
                assert questionnaire is not None
                first, second, *_ = questionnaire.ordered_fields()
                second.sort_order = first.sort_order
                await uow.questionnaires.save(questionnaire)
                await uow.commit()
    finally:
        await engine.dispose()


async def test_questionnaire_persists_soft_deleted_placement() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        ).execute(RegisterUser(456789, UserTimezone("Europe/Moscow")))
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            questionnaire = await uow.questionnaires.get(user.id, QuestionnaireKind.DAY)
            assert questionnaire is not None
            placement = next(
                item
                for item in questionnaire.fields.values()
                if item.role is QuestionnaireFieldRole.ORDINARY
            )
            questionnaire.delete(placement.field_id, FixedClock().now())
            await uow.questionnaires.save(questionnaire)
            await uow.commit()

        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            restored = await uow.questionnaires.get(user.id, QuestionnaireKind.DAY)

        assert restored is not None
        assert restored.fields[placement.field_id].deleted_at == FixedClock().now()
    finally:
        await engine.dispose()


async def test_concurrent_reminder_claim_only_one_wins() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        ).execute(RegisterUser(999911, UserTimezone("Europe/Moscow")))

        async def claim() -> bool:
            async with SqlAlchemyUnitOfWork(session_factory) as uow:
                result = await uow.notification_deliveries.try_claim(
                    user.id, date(2025, 1, 2), 1, timedelta(minutes=5)
                )
                await uow.commit()
                return result

        assert sorted(await asyncio.gather(claim(), claim())) == [False, True]
    finally:
        await engine.dispose()


async def test_questionnaire_moves_adjacent_fields() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        ).execute(RegisterUser(999913, UserTimezone("Europe/Moscow")))
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            questionnaire = await uow.questionnaires.get(user.id, QuestionnaireKind.DAY)
            assert questionnaire is not None
            original = [item.field_id for item in questionnaire.ordered_fields()]
            questionnaire.move(original[1], MoveDirection.UP)
            await uow.questionnaires.save(questionnaire)
            await uow.commit()
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            saved = await uow.questionnaires.get(user.id, QuestionnaireKind.DAY)
        assert saved is not None
        assert [item.field_id for item in saved.ordered_fields()] == [
            original[1],
            original[0],
            *original[2:],
        ]
    finally:
        await engine.dispose()


async def test_reminder_retry_deadline_survives_new_session() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        ).execute(RegisterUser(999914, UserTimezone("Europe/Moscow")))
        target = date(2025, 1, 2)
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            assert await uow.notification_deliveries.try_claim(
                user.id, target, 1, timedelta(minutes=5)
            )
            await uow.notification_deliveries.defer_until(
                user.id, target, 1, datetime.now(UTC) + timedelta(minutes=15)
            )
            await uow.commit()
        async with session_factory() as session:
            await session.execute(
                update(NotificationDeliveriesOrm)
                .where(NotificationDeliveriesOrm.user_id == user.id)
                .values(claimed_at=datetime.now(UTC) - timedelta(minutes=6))
            )
            await session.commit()
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            assert not await uow.notification_deliveries.try_claim(
                user.id, target, 1, timedelta(minutes=5)
            )
        async with session_factory() as session:
            await session.execute(
                update(NotificationDeliveriesOrm)
                .where(NotificationDeliveriesOrm.user_id == user.id)
                .values(retry_not_before=datetime.now(UTC) - timedelta(seconds=1))
            )
            await session.commit()
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            assert await uow.notification_deliveries.try_claim(
                user.id, target, 1, timedelta(minutes=5)
            )
            await uow.commit()
    finally:
        await engine.dispose()


async def test_event_field_order_with_deleted_field_and_boundaries() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Uuid7Generator()
        ).execute(RegisterUser(999916, UserTimezone("Europe/Moscow")))
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            fields = await uow.fields.list_for_user(user.id)
        state = next(field for field in fields if field.name == "Состояние")
        thoughts = next(field for field in fields if field.name == "Негативные мысли")
        for field in (state, thoughts):
            await AttachFieldToQuestionnaireUseCase(
                SqlAlchemyUnitOfWork(session_factory)
            ).execute(
                AttachFieldToQuestionnaire(user.id, field.id, QuestionnaireKind.EVENT)
            )
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            questionnaire = await uow.questionnaires.get(
                user.id, QuestionnaireKind.EVENT
            )
            assert questionnaire is not None
            questionnaire.delete(thoughts.id, FixedClock().now())
            await uow.questionnaires.save(questionnaire)
            await uow.commit()
        mover = MoveQuestionnaireFieldUseCase(SqlAlchemyUnitOfWork(session_factory))
        await mover.execute(
            MoveQuestionnaireField(
                user.id, state.id, QuestionnaireKind.EVENT, MoveDirection.UP
            )
        )
        await mover.execute(
            MoveQuestionnaireField(
                user.id, state.id, QuestionnaireKind.EVENT, MoveDirection.UP
            )
        )
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            saved = await uow.questionnaires.get(user.id, QuestionnaireKind.EVENT)
        assert saved is not None
        assert saved.ordered_fields()[0].field_id == state.id
        assert saved.fields[thoughts.id].deleted_at is not None
        assert sorted(item.sort_order for item in saved.fields.values()) == [0, 1, 2]
    finally:
        await engine.dispose()
