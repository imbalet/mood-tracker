from aiogram.types import InputRichMessage

from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.screens.events import SendTextScreen
from mood_tracker.presentation.screens.screen import ScreenResult


def test_screen_accepts_rich_content() -> None:
    content = InputRichMessage(html="<b>Палитра</b>")

    screen = ScreenResult(content)

    assert screen.content is content
    assert screen.reply_markup is None


def test_screen_translates_text_key_at_render_time() -> None:
    assert SendTextScreen.text == TextKey.SEND_EVENT_TEXT
    assert SendTextScreen().render().content == TEXTS[TextKey.SEND_EVENT_TEXT]
