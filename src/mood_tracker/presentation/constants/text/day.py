"""Text for daily-entry settings and event context."""

from ._key import TextKey

_TEXTS: dict[TextKey, str] = {
    TextKey.DAY_SETTINGS_MENU: "⚙️ Настройки дня",
    TextKey.DAY_SETTINGS_TITLE: "<b>Настройки дня</b>\nРежим: {mode}\n\n{hint}",
    TextKey.DAY_SETTINGS_BACK: "В меню",
    TextKey.DAY_MODE_CARD: "карточка",
    TextKey.DAY_MODE_SEQUENTIAL: "последовательно",
    TextKey.DAY_MODE_CARD_LABEL: "Переключить на карточку",
    TextKey.DAY_MODE_SEQUENTIAL_LABEL: "Переключить на последовательный режим",
    TextKey.DAY_ORDER_HINT: "Выбери поле, чтобы изменить порядок вопросов.",
    TextKey.DAY_ORDER_EMPTY: "Нет включённых полей без умолчания.",
    TextKey.DAY_EVENTS_TITLE: "События дня",
    TextKey.DAY_EVENTS_NO_ANSWERS: "Нет ответов",
    TextKey.EVENT_RETURN_TO_DAY: "← Вернуться к дню",
    TextKey.DAY_DEFAULT_SUFFIX: " (по умолчанию)",
    TextKey.DAY_FINISH: "Завершить день",
    TextKey.DAY_ADD_EVENT: "＋ Добавить событие",
    TextKey.DAY_CLEAR_ANSWER: "Очистить ответ",
    TextKey.DAY_TEXT_PROMPT: "<b>{name}</b>\nОтправь текст.",
    TextKey.DAY_MISSING_REQUIRED: "Заполни все поля без значения по умолчанию.",
}
