from datetime import date
from unittest.mock import AsyncMock, Mock, patch

from mood_tracker.application.contracts.diary import CompleteDay
from mood_tracker.application.contracts.questionnaires import SetFieldDefault
from mood_tracker.domain.entities import FieldDefault
from mood_tracker.domain.enums import QuestionnaireKind
from mood_tracker.domain.errors import IncompleteDay
from mood_tracker.presentation.callbacks.day import (
    CompleteDayCallback,
)
from mood_tracker.presentation.callbacks.fields import (
    DefaultOptionCallback,
    FieldAction,
    FieldCallback,
)
from mood_tracker.presentation.handlers.day_answers import complete_day
from mood_tracker.presentation.handlers.fields.defaults import (
    change_default,
    choose_default_option,
    save_default,
)
from mood_tracker.presentation.screens.fields_input import DefaultOptionScreen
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
            "mood_tracker.presentation.handlers.fields.defaults.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.defaults.get_owned_field",
            AsyncMock(return_value=field),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.defaults._render_default_field",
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


def test_default_option_screen_uses_visible_labels_and_preserves_kind(
    field_factory,
) -> None:
    field = field_factory.ordinal()
    screen = DefaultOptionScreen(field, QuestionnaireKind.EVENT).render()
    assert screen.reply_markup is not None
    buttons = [button for row in screen.reply_markup.inline_keyboard for button in row]
    assert [button.text for button in buttons[:3]] == ["Нет", "Немного", "Много"]
    callback = DefaultOptionCallback.unpack(buttons[1].callback_data or "")
    assert callback.field_id == field.id
    assert callback.version_id == field.current_version.id
    assert callback.index == 1
    assert callback.kind is QuestionnaireKind.EVENT
    assert all(len((button.callback_data or "").encode()) <= 64 for button in buttons)


async def test_ordinal_default_opens_option_buttons(
    user_factory, field_factory
) -> None:
    profile = user_factory.build()
    field = field_factory.ordinal(user_id=profile.id)
    update = AsyncMock()
    callback = FieldCallback(
        action=FieldAction.DEFAULT_VALUE, field_id=field.id, kind=QuestionnaireKind.DAY
    )
    with (
        patch(
            "mood_tracker.presentation.handlers.fields.defaults.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.defaults.get_owned_field",
            AsyncMock(return_value=field),
        ),
    ):
        await change_default(
            AsyncMock(),
            callback,
            AsyncMock(),
            AsyncMock(),
            profile.telegram_id,
            Mock(),
            update,
        )
    assert isinstance(update.await_args.args[0], DefaultOptionScreen)


async def test_default_option_saves_chosen_value(user_factory, field_factory) -> None:
    profile = user_factory.build()
    field = field_factory.ordinal(user_id=profile.id)
    callback = DefaultOptionCallback(
        field_id=field.id,
        version_id=field.current_version.id,
        kind=QuestionnaireKind.EVENT,
        index=2,
    )
    services = Mock()
    services.set_field_default.return_value.execute = AsyncMock(return_value=field)
    with (
        patch(
            "mood_tracker.presentation.handlers.fields.defaults.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.defaults.get_owned_field",
            AsyncMock(return_value=field),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.defaults._render_default_field",
            AsyncMock(),
        ),
    ):
        await choose_default_option(
            AsyncMock(),
            callback,
            AsyncMock(),
            AsyncMock(),
            profile.telegram_id,
            services,
            AsyncMock(),
        )
    services.set_field_default.return_value.execute.assert_awaited_once_with(
        SetFieldDefault(profile.id, field.id, FieldDefault(2), field.current_version.id)
    )


async def test_default_option_rejects_stale_version(
    user_factory, field_factory
) -> None:
    profile = user_factory.build()
    field = field_factory.ordinal(user_id=profile.id)
    other = field_factory.ordinal(user_id=profile.id)
    callback = DefaultOptionCallback(
        field_id=field.id,
        version_id=other.current_version.id,
        kind=QuestionnaireKind.DAY,
        index=0,
    )
    query = AsyncMock()
    services = Mock()
    with (
        patch(
            "mood_tracker.presentation.handlers.fields.defaults.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.fields.defaults.get_owned_field",
            AsyncMock(return_value=field),
        ),
    ):
        await choose_default_option(
            query,
            callback,
            AsyncMock(),
            AsyncMock(),
            profile.telegram_id,
            services,
            AsyncMock(),
        )
    assert query.answer.await_args.kwargs["show_alert"] is True
    services.set_field_default.assert_not_called()


async def test_day_completion_shows_error_for_missing_required(user_factory) -> None:
    profile = user_factory.build()
    target = date(2025, 1, 2)
    query = AsyncMock()
    services = Mock()
    services.complete_day.return_value.execute = AsyncMock(side_effect=IncompleteDay())
    with (
        patch(
            "mood_tracker.presentation.handlers.day_answers.get_day_context",
            AsyncMock(return_value=(profile, target)),
        ),
        patch(
            "mood_tracker.presentation.handlers.day_answers.render_day", AsyncMock()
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
