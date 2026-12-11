from datetime import date
from unittest.mock import AsyncMock, Mock, patch

from mood_tracker.application.contracts.diary import CompleteDay
from mood_tracker.application.contracts.questionnaires import SetFieldDefault
from mood_tracker.domain.entities import FieldDefault
from mood_tracker.domain.enums import QuestionnaireKind
from mood_tracker.domain.errors import IncompleteDay
from mood_tracker.presentation.callbacks.callbacks import CompleteDayCallback
from mood_tracker.presentation.handlers.fields.display import save_default
from mood_tracker.presentation.handlers.today import complete_day
from mood_tracker.presentation.state import FieldDefaultData


async def test_default_input_saves_valid_number(user_factory, field_factory) -> None:
    profile = user_factory.build()
    field = field_factory.scale(user_id=profile.id, name="Сон")
    data = AsyncMock()
    data.require.return_value = FieldDefaultData(field.id, QuestionnaireKind.DAY)
    state = AsyncMock()
    message = Mock(text="8")
    services = Mock()
    services.set_field_default.return_value.execute = AsyncMock(return_value=field)
    with (
        patch(
            "mood_tracker.presentation.handlers.fields.display.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.display.get_owned_field",
            AsyncMock(return_value=field),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.display._render_default_field",
            AsyncMock(),
        ),
    ):
        await save_default(
            message, state, data, profile.telegram_id, services, AsyncMock()
        )
    services.set_field_default.return_value.execute.assert_awaited_once_with(
        SetFieldDefault(profile.id, field.id, FieldDefault(8))
    )
    state.set_state.assert_awaited_once_with(None)


async def test_day_completion_shows_error_for_missing_required(user_factory) -> None:
    profile = user_factory.build()
    target = date(2025, 1, 2)
    query = AsyncMock()
    services = Mock()
    services.complete_day.return_value.execute = AsyncMock(side_effect=IncompleteDay())
    with (
        patch(
            "mood_tracker.presentation.handlers.today._get_day_context",
            AsyncMock(return_value=(profile, target)),
        ),
        patch(
            "mood_tracker.presentation.handlers.today.render_day", AsyncMock()
        ) as render,
    ):
        await complete_day(
            query,
            CompleteDayCallback(day="20250102"),
            AsyncMock(),
            AsyncMock(),
            profile.telegram_id,
            services,
            AsyncMock(),
        )
    services.complete_day.return_value.execute.assert_awaited_once_with(
        CompleteDay(profile.id, target)
    )
    query.answer.assert_awaited_once()
    assert query.answer.await_args.kwargs["show_alert"] is True
    render.assert_not_awaited()
