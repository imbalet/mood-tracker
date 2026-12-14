from mood_tracker.presentation.screens.fields_input import (
    FieldSettingsQuestionnaireSelectScreen,
)


def test_questionnaire_selector_has_menu_button() -> None:
    screen = FieldSettingsQuestionnaireSelectScreen().render()
    assert screen.reply_markup is not None
    assert screen.reply_markup.inline_keyboard[-1][0].callback_data == "menu:home"
