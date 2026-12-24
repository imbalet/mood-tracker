"""Russian interface text for the export flow."""

from ._key import TextKey

_TEXTS: dict[TextKey, str] = {
    TextKey.MENU_EXPORT: "📤 Экспорт данных",
    TextKey.EXPORT_CHOOSE: (
        "<b>Экспорт данных</b>\nВыбери компактный JSON для чтения и анализа "
        "или полный JSON для архива."
    ),
    TextKey.EXPORT_COMPACT: "📖 Компактный JSON",
    TextKey.EXPORT_FULL: "📦 Полный JSON",
    TextKey.EXPORT_PERIOD: (
        "<b>За какой период выгрузить данные?</b>\n\n"
        "⚠️ В файле будут личные записи. Будь осторожен, когда делишься им с другими."
    ),
    TextKey.EXPORT_ALL: "Вся история",
    TextKey.EXPORT_RANGE: "Выбрать период",
    TextKey.EXPORT_START_DATE: "Выбери начальную дату.",
    TextKey.EXPORT_END_DATE: "Выбери конечную дату.",
    TextKey.EXPORT_INVALID_DATE: "Выбери дату в допустимом диапазоне.",
    TextKey.EXPORT_COMMAND: "Экспорт данных",
    TextKey.EXPORT_CAPTION: (
        "<b>{format}</b>\n{period}\n\n"
        "Завершённых дней — {completed}\nЧерновиков дней — {draft}\n"
        "Событий — {events}"
    ),
    TextKey.EXPORT_EMPTY: "За выбранный период записей и событий нет.",
    TextKey.EXPORT_TOO_LARGE: (
        "Файл слишком большой для отправки. Выбери меньший период."
    ),
    TextKey.EXPORT_FAILED: "Не удалось отправить файл. Попробуй ещё раз.",
    TextKey.EXPORT_SENT: "Файл отправлен.",
}
