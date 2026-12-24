"""Labels for the date calendar."""

from ._key import TextKey

_TEXTS: dict[TextKey, str] = {
    TextKey.CALENDAR_MONTHS: (
        "Январь|Февраль|Март|Апрель|Май|Июнь|Июль|Август|"
        "Сентябрь|Октябрь|Ноябрь|Декабрь"
    ),
    TextKey.CALENDAR_WEEKDAYS: "Пн|Вт|Ср|Чт|Пт|Сб|Вс",
    TextKey.CALENDAR_TODAY: "Сегодня",
    TextKey.CALENDAR_CANCEL: "В меню",
    TextKey.CALENDAR_PREVIOUS_YEAR: "<<",
    TextKey.CALENDAR_NEXT_YEAR: ">>",
    TextKey.CALENDAR_PREVIOUS_MONTH: "<",
    TextKey.CALENDAR_NEXT_MONTH: ">",
    TextKey.CALENDAR_COMPLETE_MARK: "✅",
    TextKey.CALENDAR_DRAFT_MARK: "📝",
    TextKey.CALENDAR_TODAY_MARK: "●",
    TextKey.CALENDAR_INVALID_DATE: "Некорректная дата.",
    TextKey.CALENDAR_FUTURE_DATE: "Будущую дату выбрать нельзя.",
    TextKey.CALENDAR_FUTURE_MONTH: "Будущего календаря ещё нет.",
}
