from datetime import UTC, datetime
from uuid import uuid7

from aiogram.types import InputRichMessage

from mood_tracker.application.contracts.diary import DayForm
from mood_tracker.application.contracts.questionnaires import QuestionnaireFieldItem
from mood_tracker.domain.entities import (
    Answer,
    Event,
    FieldDefault,
    FieldDisplayConfig,
    FieldVersion,
    OrdinalConfig,
    OrdinalOption,
    QuestionnaireResponse,
    QuestionProgress,
)
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import DayStatus
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.presentation.screens.day import (
    DayCardScreen,
    DayValuePromptScreen,
    make_day_card_view,
    make_day_value_prompt_view,
)


def test_day_card_shows_saved_values_skips_and_current_prompt(
    day_factory, field_factory
) -> None:
    state = field_factory.scale(name="Состояние", is_core=True)
    comment = field_factory.text(name="Комментарий", sort_order=1)
    day = day_factory.build()
    day.save_value(state.current_version, 6)
    day.skip_text(comment.current_version)
    form = DayForm(day.date, day, (state, comment), next_field=None)

    screen = DayValuePromptScreen(make_day_value_prompt_view(form, state)).render()

    assert isinstance(screen.content, str)
    assert "черновик" in screen.content
    assert "<b>Состояние</b>: 6/10" in screen.content
    assert "<b>Комментарий</b>: пропущено" in screen.content
    assert screen.content.endswith("<b>Состояние</b>\nВыбери значение.")
    assert screen.reply_markup is not None
    assert any(
        button.text == "6"
        for row in screen.reply_markup.inline_keyboard
        for button in row
    )


def test_day_card_shows_escaped_collapsible_event_and_preserves_full_value(
    day_factory, field_factory
) -> None:
    day = day_factory.build()
    field = field_factory.text(user_id=day.user_id, name="Описание")
    event = Event(
        uuid7(), day.user_id, datetime(2025, 1, 2, 12, tzinfo=UTC), UserTimezone("UTC")
    )
    value = "<текст>" * 100
    event.save_value(field.current_version, value)
    item = QuestionnaireFieldItem(field, QuestionnaireField(field.id, 0))
    form = DayForm(day.date, day, (), next_field=None)

    screen = DayCardScreen(form, (event,), (item,)).render()

    assert isinstance(screen.content, InputRichMessage)
    assert screen.content.html is not None
    assert "<details>" in screen.content.html
    assert "&lt;текст&gt;" in screen.content.html
    assert value == event.response.answers[field.id].value
    assert screen.reply_markup is not None
    assert any(
        "12:00" in button.text
        for row in screen.reply_markup.inline_keyboard
        for button in row
    )


def test_day_card_shows_all_event_buttons_without_pagination(day_factory) -> None:
    day = day_factory.build()
    events = tuple(
        Event(
            uuid7(),
            day.user_id,
            datetime(2025, 1, 2, 12, minute, tzinfo=UTC),
            UserTimezone("UTC"),
        )
        for minute in range(11)
    )
    form = DayForm(day.date, day, (), next_field=None)
    screen = DayCardScreen(form, events).render()
    assert screen.reply_markup is not None
    buttons = [
        button.text for row in screen.reply_markup.inline_keyboard for button in row
    ]
    assert all(
        any(f"12:{minute:02}" in text for text in buttons) for minute in range(11)
    )


def test_long_day_answers_remain_visible_without_changing_saved_values(
    day_factory, field_factory
) -> None:
    day = day_factory.build()
    fields = tuple(field_factory.text(user_id=day.user_id) for _ in range(8))
    value = "<очень длинный ответ>" * 200
    for field in fields:
        day.save_value(field.current_version, value)
    form = DayForm(day.date, day, fields, None)

    result = DayCardScreen(form).render()

    assert isinstance(result.content, InputRichMessage)
    assert result.content.html is not None
    assert result.content.html.count("&lt;очень длинный ответ&gt;") == 1600
    assert all(day.response.answers[field.id].value == value for field in fields)


def test_day_card_keyboard_allows_editing_and_adding_current_active_fields(
    day_factory, field_factory
) -> None:
    state = field_factory.scale(name="Состояние", is_core=True)
    crying = field_factory.ordinal(name="Плач", sort_order=1)
    day = day_factory.build(
        status=DayStatus.COMPLETE,
        response=QuestionnaireResponse(
            progress={
                state.id: QuestionProgress(
                    field_id=state.id,
                    field_version_id=state.current_version.id,
                    skipped=False,
                )
            }
        ),
    )
    form = DayForm(
        day.date,
        day,
        (state, crying),
        next_field=None,
        placements={
            state.id: QuestionnaireField(state.id, 0),
            crying.id: QuestionnaireField(crying.id, 1),
        },
    )

    screen = DayCardScreen(form=form).render()

    assert screen.reply_markup is not None
    assert [
        [button.text for button in row] for row in screen.reply_markup.inline_keyboard
    ] == [
        ["Изменить: Состояние"],
        ["Добавить: Плач"],
        ["＋ Добавить событие"],
        ["🏠 В меню"],
    ]


def test_day_card_action_keeps_emoji(day_factory, field_factory) -> None:
    field = field_factory.scale(display_config=FieldDisplayConfig(emoji="🌙"))
    day = day_factory.build()
    form = DayForm(
        day.date,
        day,
        (field,),
        next_field=None,
        placements={field.id: QuestionnaireField(field.id, 0)},
    )

    markup = DayCardScreen(form=form).render().reply_markup

    assert markup is not None
    assert markup.inline_keyboard[0][0].text == "🌙 Добавить: Состояние"


def test_day_view_uses_the_saved_ordinal_version(day_factory, field_factory) -> None:
    field = field_factory.ordinal(
        options=(OrdinalOption(0, "Нет"), OrdinalOption(1, "Да"))
    )
    previous_version = field.current_version
    field.add_version(
        FieldVersion(
            id=uuid7(),
            field_id=field.id,
            config=OrdinalConfig(
                (
                    OrdinalOption(0, "Нет"),
                    OrdinalOption(1, "Немного"),
                    OrdinalOption(2, "Много"),
                )
            ),
            created_at=field.current_version.created_at,
        )
    )
    day = day_factory.build()
    day.response.answers[field.id] = Answer(
        field_id=field.id,
        field_version_id=previous_version.id,
        value=1,
        normalized_value=1.0,
    )
    day.response.progress[field.id] = QuestionProgress(
        field_id=field.id,
        field_version_id=previous_version.id,
        skipped=False,
    )
    view = make_day_card_view(
        DayForm(
            day.date,
            day,
            (field,),
            next_field=None,
            placements={field.id: QuestionnaireField(field.id, 0, is_enabled=False)},
        )
    )

    assert view.entries[0].rendered_value == "Да"
    assert view.actions[0].action.value == "edit"


def test_day_card_escapes_ordinal_labels(day_factory, field_factory) -> None:
    field = field_factory.ordinal(
        options=(OrdinalOption(0, "Нет"), OrdinalOption(1, "<да> &"))
    )
    day = day_factory.build()
    day.save_value(field.current_version, 1)
    form = DayForm(day.date, day, (field,), next_field=None)

    content = DayCardScreen(form=form).render().content

    assert isinstance(content, str)
    assert "&lt;да&gt; &amp;" in content


def test_day_card_shows_defaults_only_before_completion(
    day_factory, field_factory
) -> None:

    field = field_factory.text()
    field.set_default(FieldDefault(None))
    day = day_factory.build()
    form = DayForm(
        day.date,
        day,
        (field,),
        next_field=None,
        placements={field.id: QuestionnaireField(field.id, 0)},
    )
    screen = DayCardScreen(form=form).render()
    assert isinstance(screen.content, str)
    assert "пропущено (по умолчанию)" in screen.content
    assert screen.reply_markup is not None
    assert any(
        button.text == "Завершить день"
        for row in screen.reply_markup.inline_keyboard
        for button in row
    )
    day.status = DayStatus.COMPLETE
    assert "по умолчанию" not in str(DayCardScreen(form=form).render().content)


def test_saved_text_can_be_cleared_but_not_skipped(day_factory, field_factory) -> None:

    field = field_factory.text()
    field.set_default(FieldDefault(None))
    day = day_factory.build()
    day.save_value(field.current_version, "запись")
    form = DayForm(
        day.date,
        day,
        (field,),
        next_field=None,
        placements={field.id: QuestionnaireField(field.id, 0)},
    )
    markup = (
        DayValuePromptScreen(make_day_value_prompt_view(form, field))
        .render()
        .reply_markup
    )
    assert markup is not None
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert "Очистить ответ" in labels
    assert "Пропустить" not in labels


def test_day_card_uses_event_timezone_for_time(day_factory) -> None:
    """Display an event using the timezone recorded with the event."""
    day = day_factory.build()
    event = Event(
        uuid7(),
        day.user_id,
        datetime(2025, 1, 1, 23, 30, tzinfo=UTC),
        UserTimezone("Asia/Tokyo"),
    )
    screen = DayCardScreen(
        DayForm(day.date, day, (), next_field=None), (event,)
    ).render()
    assert screen.reply_markup is not None
    assert any(
        "08:30" in button.text
        for row in screen.reply_markup.inline_keyboard
        for button in row
    )
