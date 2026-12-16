from ._key import TextKey

_TEXTS: dict[TextKey, str] = {
    TextKey.REMINDERS_START: "Сначала открой бота командой /start.",
    TextKey.REMINDERS_USAGE: "Использование: /reminders on 20:00 или /reminders off",
    TextKey.REMINDERS_INVALID_TIME: "Время укажи в формате ЧЧ:ММ, например 20:00.",
    TextKey.REMINDERS_ENABLED: (
        "Напоминания включены. Каждый день в {time} ({timezone})."
    ),
    TextKey.REMINDERS_DISABLED: "Напоминания выключены.",
    # Timezone
    TextKey.SELECT_TIMEZONE: "Выбери свой часовой пояс — по нему бот определяет дату записи и время напоминаний.",  # noqa: E501
    TextKey.ENTER_TIMEZONE: "Отправь IANA-имя, например <code>Asia/Tokyo</code>.",
    TextKey.INVALID_TIMEZONE: (
        "Не удалось распознать часовой пояс. Например: <code>Europe/Moscow</code>."
    ),
    TextKey.TIMEZONE_SAVED: "Готово! Часовой пояс: <b>{timezone}</b>.",
    TextKey.ANOTHER_TIMEZONE: "Другой часовой пояс",
}
