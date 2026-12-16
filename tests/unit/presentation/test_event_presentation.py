from uuid import uuid7

import pytest
from aiogram.types import InputRichMessage

from mood_tracker.application.contracts.questionnaires import QuestionnaireFieldItem
from mood_tracker.domain.entities import Event, OrdinalOption
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.presentation.screens.events import (
    EventScreen,
    PromptTextScreen,
    PromptValueScreen,
)


def test_required_scale_event_prompt_contains_value_buttons(field_factory) -> None:
    field = field_factory.scale(minimum=1, maximum=3)
    item = QuestionnaireFieldItem(field, QuestionnaireField(field.id, 0))

    screen = PromptValueScreen(item=item, event_id=field.id).render()

    assert screen.reply_markup is not None
    assert [
        [button.text for button in row] for row in screen.reply_markup.inline_keyboard
    ] == [
        ["1"],
        ["2"],
        ["3"],
    ]


def test_choice_prompt_rejects_text_config(field_factory) -> None:
    field = field_factory.text()
    item = QuestionnaireFieldItem(field, QuestionnaireField(field.id, 0))
    with pytest.raises(TypeError, match="Unsupported event choice config: TextConfig"):
        PromptValueScreen(item=item, event_id=field.id).render()


def test_event_card_escapes_text_and_uses_code(
    field_factory, user_factory, fixed_now
) -> None:
    user = user_factory.build()
    text = field_factory.text(name="Описание <&>")
    choice = field_factory.ordinal(
        name="Выбор &", options=(OrdinalOption(0, "Нет"), OrdinalOption(1, "<да> &"))
    )
    event = Event(uuid7(), user.id, fixed_now, user.timezone)
    event.save_value(text.current_version, "<текст> & привет")
    event.save_value(choice.current_version, 1)
    items = tuple(
        QuestionnaireFieldItem(field, QuestionnaireField(field.id, index))
        for index, field in enumerate((text, choice))
    )

    content = EventScreen(fixed_now, event, items, user.timezone).render().content

    assert isinstance(content, str)
    assert (
        "<b>Описание &lt;&amp;&gt;</b>: <code>&lt;текст&gt; &amp; привет</code>"
        in content
    )
    assert "<b>Выбор &amp;</b>: &lt;да&gt; &amp;" in content


def test_event_prompts_escape_field_names(field_factory) -> None:
    text = field_factory.text(name="Текст <&>")
    scale = field_factory.scale(name="Шкала <&>")
    for field, screen_type in ((text, PromptTextScreen), (scale, PromptValueScreen)):
        item = QuestionnaireFieldItem(field, QuestionnaireField(field.id, 0))
        content = screen_type(item=item, event_id=field.id).render().content
        assert isinstance(content, str)
        assert "&lt;&amp;&gt;" in content


def test_event_card_keeps_long_answer_intact(
    field_factory, user_factory, fixed_now
) -> None:
    user = user_factory.build()
    field = field_factory.text(user_id=user.id)
    event = Event(uuid7(), user.id, fixed_now, user.timezone)
    text = "<" * 4000
    event.save_value(field.current_version, text)
    items = (QuestionnaireFieldItem(field, QuestionnaireField(field.id, 0)),)

    screen = EventScreen(fixed_now, event, items, user.timezone)
    rendered = screen.render()
    assert isinstance(rendered.content, InputRichMessage)
    assert rendered.content.html is not None
    assert f"<code>{'&lt;' * 4000}</code>" in rendered.content.html


def test_event_card_shows_timezone_only_when_different(user_factory, fixed_now) -> None:
    user = user_factory.build()
    event = Event(uuid7(), user.id, fixed_now, user.timezone)
    same = EventScreen(fixed_now, event, (), user.timezone).render().content
    other_zone = UserTimezone("UTC" if user.timezone.name != "UTC" else "Europe/Moscow")
    different = EventScreen(fixed_now, event, (), other_zone).render().content

    assert isinstance(same, str) and isinstance(different, str)
    assert f"({user.timezone.name})" not in same
    assert f"({user.timezone.name})" in different
