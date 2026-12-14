from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from mood_tracker.application.contracts.diary import DayForm
from mood_tracker.application.contracts.questionnaires import QuestionnaireFieldItem
from mood_tracker.domain.entities import FieldDefault
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.presentation.callbacks.callbacks import DayModeCallback
from mood_tracker.presentation.handlers.day_ui import continue_sequential
from mood_tracker.presentation.handlers.today import router as today_router
from mood_tracker.presentation.screens.day import DayCardScreen, DayValuePromptScreen
from mood_tracker.presentation.screens.day_settings import DaySettingsScreen


async def test_resume_asks_first_unanswered_field_in_custom_order(
    user_factory, field_factory, day_factory
) -> None:
    user = user_factory.build()
    first = field_factory.scale(user_id=user.id, name="Первое")
    second = field_factory.scale(user_id=user.id, name="Второе")
    optional = field_factory.text(user_id=user.id)
    optional.default = FieldDefault(None)
    user.day_question_order = [second.id, optional.id, first.id]
    fields = (first, second, optional)
    placements = {
        field.id: QuestionnaireField(field.id, index)
        for index, field in enumerate(fields)
    }
    day = day_factory.build(user_id=user.id)
    day.save_value(second.current_version, 4)
    form = DayForm(date(2025, 1, 2), day, fields, first, placements)
    services = MagicMock()
    services.get_day.return_value.execute = AsyncMock(return_value=form)
    services.list_questionnaire_fields.return_value.execute = AsyncMock(
        return_value=tuple(
            QuestionnaireFieldItem(field, placements[field.id]) for field in fields
        )
    )
    services.get_events_for_date.return_value.execute = AsyncMock(return_value=[])
    presentation = MagicMock()
    presentation.set_day_prompt = AsyncMock()
    presentation.is_sequential_day = AsyncMock(return_value=True)
    update = AsyncMock()

    await continue_sequential(
        MagicMock(), AsyncMock(), presentation, user, form.day_date, services, update
    )

    screen = update.await_args.args[0]
    assert isinstance(screen, DayValuePromptScreen)
    assert screen.view.field_id == first.id
    services.get_day.return_value.execute.assert_awaited_once()
    services.list_questionnaire_fields.return_value.execute.assert_not_awaited()


async def test_sequential_flow_reaches_default_card_after_required_answer(
    user_factory, field_factory, day_factory
) -> None:
    user = user_factory.build()
    required = field_factory.scale(user_id=user.id)
    optional = field_factory.text(user_id=user.id)
    optional.default = FieldDefault(None)
    fields = (required, optional)
    placements = {
        field.id: QuestionnaireField(field.id, index)
        for index, field in enumerate(fields)
    }
    day = day_factory.build(user_id=user.id)
    day.save_value(required.current_version, 4)
    form = DayForm(day.date, day, fields, None, placements)
    services = MagicMock()
    services.get_day.return_value.execute = AsyncMock(return_value=form)
    services.get_events_for_date.return_value.execute = AsyncMock(return_value=[])
    services.list_questionnaire_fields.return_value.execute = AsyncMock(
        return_value=tuple(
            QuestionnaireFieldItem(field, placements[field.id]) for field in fields
        )
    )
    presentation = MagicMock()
    presentation.set_day_prompt = AsyncMock()
    update = AsyncMock()

    await continue_sequential(
        MagicMock(), AsyncMock(), presentation, user, day.date, services, update
    )

    screen = update.await_args.args[0]
    assert isinstance(screen, DayCardScreen)
    content = screen.render().content
    assert isinstance(content, str)
    assert "по умолчанию" in content
    assert optional.id not in day.response.answers
    services.get_day.return_value.execute.assert_awaited_once()


def test_question_order_selects_field_then_shows_available_moves(
    user_factory, field_factory
) -> None:
    user = user_factory.build()
    fields = tuple(
        field_factory.text(user_id=user.id, name=name) for name in ("Первое", "Второе")
    )
    items = tuple(
        QuestionnaireFieldItem(field, QuestionnaireField(field.id, index))
        for index, field in enumerate(fields)
    )
    screen = DaySettingsScreen(user, items, fields[0].id).render()
    assert screen.reply_markup is not None
    buttons = [button for row in screen.reply_markup.inline_keyboard for button in row]
    selected = next(button for button in buttons if "Первое" in button.text)
    assert selected.text != "Первое"
    move_callbacks = [
        button.callback_data
        for button in buttons
        if button.callback_data and button.callback_data.startswith("day_order:")
    ]
    assert len(move_callbacks) == 3
    assert any(callback.endswith(":1") for callback in move_callbacks)
    assert not any(callback.endswith(":-1") for callback in move_callbacks)


@pytest.mark.parametrize("sequential", [False, True])
def test_day_mode_button_switches_to_the_other_mode(user_factory, sequential) -> None:
    user = user_factory.build()
    user.sequential_day = sequential
    screen = DaySettingsScreen(user, ()).render()
    assert screen.reply_markup is not None
    buttons = [
        button
        for row in screen.reply_markup.inline_keyboard
        for button in row
        if button.callback_data and button.callback_data.startswith("day_mode:")
    ]
    assert len(buttons) == 1
    callback = DayModeCallback.unpack(buttons[0].callback_data or "")
    assert callback.sequential is not sequential
    assert ("карточку" if sequential else "последовательный") in buttons[0].text


def test_day_router_registers_settings_and_answers_once() -> None:
    assert [router.name for router in today_router.sub_routers] == [
        "day_settings",
        "day_answers",
    ]
    handlers = [
        handler.callback.__name__
        for router in today_router.sub_routers
        for observer in (router.message, router.callback_query)
        for handler in observer.handlers
    ]
    assert handlers.count("save_value") == 1
    assert handlers.count("day_settings") == 3
