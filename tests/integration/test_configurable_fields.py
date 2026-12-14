import os
from datetime import UTC, datetime
from uuid import uuid7

import pytest

from mood_tracker.application.contracts.events import CreateEvent, SaveEventValue
from mood_tracker.application.contracts.questionnaires import (
    AddFieldVersion,
    AttachFieldToQuestionnaire,
    CreateField,
    DeleteQuestionnaireField,
    GetConfigurableField,
    RenameField,
    SetFieldDefault,
)
from mood_tracker.application.contracts.users import RegisterUser
from mood_tracker.application.errors import FieldNotFound
from mood_tracker.application.use_cases.events import (
    CreateEventUseCase,
    SaveEventValueUseCase,
)
from mood_tracker.application.use_cases.fields import (
    AddFieldVersionUseCase,
    AttachFieldToQuestionnaireUseCase,
    CreateFieldUseCase,
    DeleteQuestionnaireFieldUseCase,
    GetConfigurableFieldUseCase,
    RenameFieldUseCase,
    SetFieldDefaultUseCase,
)
from mood_tracker.application.use_cases.registration import RegisterUserUseCase
from mood_tracker.domain.entities import FieldDefault, FieldDisplayConfig, ScaleConfig
from mood_tracker.domain.enums import QuestionnaireKind
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.infrastructure.db.session import create_session_factory
from mood_tracker.infrastructure.db.uow import SqlAlchemyUnitOfWork


class Clock:
    def now(self) -> datetime:
        return datetime(2025, 1, 2, tzinfo=UTC)


class Ids:
    def new(self):
        return uuid7()


async def test_event_field_remains_configurable_until_last_detachment() -> None:
    engine, factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        user = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(RegisterUser(999911, UserTimezone("UTC")))
        other = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(RegisterUser(999912, UserTimezone("UTC")))
        field = await CreateFieldUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(
            CreateField(
                user.id,
                "Сон",
                ScaleConfig(0, 10),
                FieldDisplayConfig(),
                QuestionnaireKind.EVENT,
            )
        )
        event = await CreateEventUseCase(SqlAlchemyUnitOfWork(factory), Ids()).execute(
            CreateEvent(user.id, Clock().now(), user.timezone)
        )
        await SaveEventValueUseCase(SqlAlchemyUnitOfWork(factory)).execute(
            SaveEventValue(user.id, event.id, field.id, 9)
        )
        await SetFieldDefaultUseCase(SqlAlchemyUnitOfWork(factory)).execute(
            SetFieldDefault(user.id, field.id, FieldDefault(9))
        )
        updated = await AddFieldVersionUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(AddFieldVersion(user.id, field.id, ScaleConfig(0, 5)))
        assert updated.default is None
        assert len(updated.versions) == 2
        with pytest.raises(FieldNotFound):
            await GetConfigurableFieldUseCase(SqlAlchemyUnitOfWork(factory)).execute(
                GetConfigurableField(other.id, field.id)
            )
        await AttachFieldToQuestionnaireUseCase(SqlAlchemyUnitOfWork(factory)).execute(
            AttachFieldToQuestionnaire(user.id, field.id, QuestionnaireKind.DAY)
        )
        await DeleteQuestionnaireFieldUseCase(
            SqlAlchemyUnitOfWork(factory), Clock()
        ).execute(DeleteQuestionnaireField(user.id, field.id, QuestionnaireKind.EVENT))
        assert await GetConfigurableFieldUseCase(SqlAlchemyUnitOfWork(factory)).execute(
            GetConfigurableField(user.id, field.id)
        )
        await DeleteQuestionnaireFieldUseCase(
            SqlAlchemyUnitOfWork(factory), Clock()
        ).execute(DeleteQuestionnaireField(user.id, field.id, QuestionnaireKind.DAY))
        with pytest.raises(FieldNotFound):
            await RenameFieldUseCase(SqlAlchemyUnitOfWork(factory)).execute(
                RenameField(user.id, field.id, "Другое")
            )
        async with SqlAlchemyUnitOfWork(factory) as uow:
            saved = await uow.fields.get(user.id, field.id)
            history = await uow.events.get(user.id, event.id)
        assert history is not None
        assert history.response.answers[field.id].value == 9
        assert (
            history.response.answers[field.id].field_version_id
            == field.current_version.id
        )
        assert saved is not None and saved.name == "Сон" and len(saved.versions) == 2
    finally:
        await engine.dispose()
