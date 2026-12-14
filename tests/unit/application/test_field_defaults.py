from datetime import date
from unittest.mock import AsyncMock
from uuid import uuid7

import pytest

from mood_tracker.application.contracts.diary import (
    ClearDayText,
    CompleteDay,
    SkipDayText,
)
from mood_tracker.application.contracts.questionnaires import SetFieldDefault
from mood_tracker.application.use_cases.day_answers import (
    ClearDayTextUseCase,
    CompleteDayUseCase,
    SkipDayTextUseCase,
)
from mood_tracker.application.use_cases.fields import SetFieldDefaultUseCase
from mood_tracker.domain.entities import (
    FieldDefault,
    FieldVersion,
    OrdinalOption,
    ScaleConfig,
)
from mood_tracker.domain.enums import DayStatus
from mood_tracker.domain.errors import (
    CoreFieldViolation,
    IncompleteDay,
    InvalidFieldValue,
)


def test_defaults_validate_and_invalid_version_clears(field_factory) -> None:
    scale = field_factory.scale(minimum=0, maximum=10)
    scale.set_default(FieldDefault(8))
    with pytest.raises(InvalidFieldValue):
        scale.set_default(FieldDefault(11))
    scale.add_version(
        FieldVersion(
            scale.id, scale.id, ScaleConfig(0, 5), scale.current_version.created_at
        )
    )
    assert scale.default is None
    ordinal = field_factory.ordinal(
        options=(OrdinalOption(0, "Нет"), OrdinalOption(1, "Да"))
    )
    ordinal.set_default(FieldDefault(1))
    with pytest.raises(InvalidFieldValue):
        ordinal.set_default(FieldDefault(2))
    text = field_factory.text()
    text.set_default(FieldDefault("текст"))
    with pytest.raises(InvalidFieldValue):
        text.set_default(FieldDefault(" "))
    text.set_default(FieldDefault(None))
    assert text.default == FieldDefault(None)


async def test_state_default_is_forbidden(uow, user_factory, field_factory) -> None:
    user = user_factory.build()
    state = field_factory.scale(user_id=user.id)
    uow.fields.get = AsyncMock(return_value=state)
    uow.fields.list_for_user = AsyncMock(return_value=[state])
    with pytest.raises(CoreFieldViolation):
        await SetFieldDefaultUseCase(uow).execute(
            SetFieldDefault(user.id, state.id, FieldDefault(5))
        )


async def test_default_rejects_outdated_field_version(
    uow, user_factory, field_factory
) -> None:
    user = user_factory.build()
    field = field_factory.ordinal(user_id=user.id)
    uow.fields.get = AsyncMock(return_value=field)
    uow.fields.list_for_user = AsyncMock(return_value=[field])
    with pytest.raises(InvalidFieldValue):
        await SetFieldDefaultUseCase(uow).execute(
            SetFieldDefault(user.id, field.id, FieldDefault(1), uuid7())
        )
    uow.fields.save.assert_not_awaited()


async def test_complete_day_applies_defaults_and_preserves_explicit_skip(
    uow, user_factory, field_factory, day_factory, clock
) -> None:
    user = user_factory.build()
    state = field_factory.scale(user_id=user.id)
    scale = field_factory.scale(user_id=user.id, name="Сон")
    scale.set_default(FieldDefault(8))
    skipped = field_factory.ordinal(user_id=user.id)
    skipped.set_default(FieldDefault(1))
    text = field_factory.text(user_id=user.id)
    text.set_default(FieldDefault(None))
    day = day_factory.build(user_id=user.id, day_date=date(2025, 1, 2))
    day.save_value(state.current_version, 5)
    day.response.skip(skipped.current_version)
    uow.users.get = AsyncMock(return_value=user)
    uow.fields.list_for_user = AsyncMock(return_value=[state, scale, skipped, text])
    uow.days.get_by_date = AsyncMock(return_value=day)
    await CompleteDayUseCase(uow, clock).execute(CompleteDay(user.id, day.date))
    assert day.status is DayStatus.COMPLETE
    assert day.response.answers[scale.id].value == 8
    assert day.response.progress[skipped.id].skipped
    assert day.response.progress[text.id].skipped
    assert skipped.id not in day.response.answers


async def test_complete_day_rejects_missing_required_even_when_previously_skipped(
    uow, user_factory, field_factory, day_factory, clock
) -> None:
    user = user_factory.build()
    field = field_factory.text(user_id=user.id)
    day = day_factory.build(user_id=user.id)
    day.response.skip(field.current_version)
    uow.users.get = AsyncMock(return_value=user)
    uow.fields.list_for_user = AsyncMock(return_value=[field])
    uow.days.get_by_date = AsyncMock(return_value=day)
    with pytest.raises(IncompleteDay):
        await CompleteDayUseCase(uow, clock).execute(CompleteDay(user.id, day.date))
    assert day.status is DayStatus.DRAFT
    uow.days.save.assert_not_awaited()


async def test_clear_text_preserves_completed_status_and_skip_cannot_delete_answer(
    uow, user_factory, field_factory, day_factory, clock, id_generator
) -> None:
    user = user_factory.build()
    field = field_factory.text(user_id=user.id)
    field.set_default(FieldDefault("исходный"))
    day = day_factory.build(user_id=user.id, status=DayStatus.COMPLETE)
    day.save_value(field.current_version, "мой текст")
    uow.users.get = AsyncMock(return_value=user)
    uow.fields.get = AsyncMock(return_value=field)
    uow.fields.list_for_user = AsyncMock(return_value=[field])
    uow.days.get_by_date = AsyncMock(return_value=day)
    with pytest.raises(InvalidFieldValue):
        await SkipDayTextUseCase(uow, clock, id_generator).execute(
            SkipDayText(user.id, day.date, field.id)
        )
    assert day.response.answers[field.id].value == "мой текст"
    await ClearDayTextUseCase(uow, clock, id_generator).execute(
        ClearDayText(user.id, day.date, field.id)
    )
    assert field.id not in day.response.answers
    assert field.id not in day.response.progress
    assert day.status is DayStatus.COMPLETE
    field.set_default(None)
    day.save_value(field.current_version, "новый текст")
    with pytest.raises(InvalidFieldValue):
        await ClearDayTextUseCase(uow, clock, id_generator).execute(
            ClearDayText(user.id, day.date, field.id)
        )
    assert day.response.answers[field.id].value == "новый текст"


async def test_completing_completed_day_does_not_apply_new_default(
    uow, user_factory, field_factory, day_factory, clock
) -> None:
    user = user_factory.build()
    field = field_factory.text(user_id=user.id)
    field.set_default(FieldDefault("новое умолчание"))
    day = day_factory.build(user_id=user.id, status=DayStatus.COMPLETE)
    uow.users.get = AsyncMock(return_value=user)
    uow.fields.list_for_user = AsyncMock(return_value=[field])
    uow.days.get_by_date = AsyncMock(return_value=day)
    await CompleteDayUseCase(uow, clock).execute(CompleteDay(user.id, day.date))
    assert field.id not in day.response.answers
    uow.days.save.assert_not_awaited()
