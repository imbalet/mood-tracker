from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid7

import pytest

from mood_tracker.application.contracts.questionnaires import (
    AddFieldVersion,
    GetConfigurableField,
    RenameField,
    SetFieldDefault,
    SetFieldDisplay,
)
from mood_tracker.application.errors import FieldNotFound
from mood_tracker.application.use_cases.fields import (
    AddFieldVersionUseCase,
    GetConfigurableFieldUseCase,
    RenameFieldUseCase,
    SetFieldDefaultUseCase,
    SetFieldDisplayUseCase,
)
from mood_tracker.domain.entities import FieldDefault, Questionnaire, ScaleConfig
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import QuestionnaireKind


@pytest.mark.parametrize(
    "day,event,allowed",
    [
        (True, False, True),
        (False, True, True),
        (True, True, True),
        (False, False, False),
    ],
)
async def test_lookup_and_edit_require_attached_owned_field(
    uow, user_factory, field_factory, day, event, allowed
):
    user = user_factory.build()
    field = field_factory.text(user_id=user.id)
    uow.fields.get = AsyncMock(return_value=field)

    async def questionnaire(user_id, kind):
        attached = day if kind is QuestionnaireKind.DAY else event
        placement = QuestionnaireField(
            field.id,
            0,
            is_enabled=False,
            deleted_at=None if attached else datetime(2025, 1, 1, tzinfo=UTC),
        )
        return Questionnaire(uuid7(), user_id, kind, {field.id: placement})

    uow.questionnaires.get = AsyncMock(side_effect=questionnaire)
    if allowed:
        assert (
            await GetConfigurableFieldUseCase(uow).execute(
                GetConfigurableField(user.id, field.id)
            )
            is field
        )
        await RenameFieldUseCase(uow).execute(RenameField(user.id, field.id, "Новое"))
        assert field.name == "Новое"
    else:
        with pytest.raises(FieldNotFound):
            await GetConfigurableFieldUseCase(uow).execute(
                GetConfigurableField(user.id, field.id)
            )
        with pytest.raises(FieldNotFound):
            await RenameFieldUseCase(uow).execute(
                RenameField(user.id, field.id, "Новое")
            )
        uow.fields.save.assert_not_awaited()


async def test_foreign_field_is_not_available(uow, user_factory):
    user = user_factory.build()
    field_id = uuid7()
    uow.fields.get = AsyncMock(return_value=None)
    with pytest.raises(FieldNotFound):
        await GetConfigurableFieldUseCase(uow).execute(
            GetConfigurableField(user.id, field_id)
        )
    uow.fields.get.assert_awaited_once_with(user.id, field_id)
    uow.questionnaires.get.assert_not_awaited()


async def test_detached_field_rejects_all_configuration_writes(
    uow, clock, id_generator, user_factory, field_factory
):
    user = user_factory.build()
    field = field_factory.scale(user_id=user.id)
    uow.fields.get = AsyncMock(return_value=field)
    uow.fields.list_for_user = AsyncMock(return_value=[])
    writes = (
        SetFieldDisplayUseCase(uow).execute(
            SetFieldDisplay(user.id, field.id, field.display_config)
        ),
        SetFieldDefaultUseCase(uow).execute(
            SetFieldDefault(user.id, field.id, FieldDefault(1))
        ),
        AddFieldVersionUseCase(uow, clock, id_generator).execute(
            AddFieldVersion(user.id, field.id, ScaleConfig(0, 5))
        ),
    )
    for write in writes:
        with pytest.raises(FieldNotFound):
            await write
    uow.fields.save.assert_not_awaited()
