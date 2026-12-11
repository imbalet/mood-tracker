from unittest.mock import AsyncMock
from uuid import uuid7

from mood_tracker.application.use_cases.day_settings import (
    MoveDayQuestionUseCase,
    SetDayModeUseCase,
)
from mood_tracker.domain.entities import FieldDefault, Questionnaire
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import QuestionnaireKind


async def test_day_mode_is_saved_for_the_user(uow, user_factory) -> None:
    user = user_factory.build()
    uow.users.get = AsyncMock(return_value=user)

    await SetDayModeUseCase(uow).execute(user.id, True)

    assert user.sequential_day
    uow.users.save.assert_awaited_once_with(user)
    uow.commit.assert_awaited_once()


async def test_question_order_moves_only_required_fields(
    uow, user_factory, field_factory
) -> None:
    user = user_factory.build()
    first = field_factory.text(user_id=user.id)
    defaulted = field_factory.text(user_id=user.id)
    defaulted.default = FieldDefault(None)
    last = field_factory.text(user_id=user.id)
    user.day_question_order = [first.id, defaulted.id, last.id]
    questionnaire = Questionnaire(
        uuid7(),
        user.id,
        QuestionnaireKind.DAY,
        {
            field.id: QuestionnaireField(field.id, index)
            for index, field in enumerate((first, defaulted, last))
        },
    )
    uow.users.get = AsyncMock(return_value=user)
    uow.questionnaires.get = AsyncMock(return_value=questionnaire)
    uow.fields.list_for_user = AsyncMock(return_value=[first, defaulted, last])

    await MoveDayQuestionUseCase(uow).execute(user.id, last.id, -1)

    assert user.day_question_order == [last.id, defaulted.id, first.id]
    assert [placement.field_id for placement in questionnaire.ordered_fields()] == [
        first.id,
        defaulted.id,
        last.id,
    ]
