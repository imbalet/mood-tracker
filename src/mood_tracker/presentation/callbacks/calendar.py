"""Callback actions and payloads for the diary date calendar."""

from enum import StrEnum

from aiogram.filters.callback_data import CallbackData


class CalendarAction(StrEnum):
    """Actions supported by the inline date calendar."""

    ignore = "IGNORE"
    prev_y = "PREV-YEAR"
    next_y = "NEXT-YEAR"
    prev_m = "PREV-MONTH"
    next_m = "NEXT-MONTH"
    cancel = "CANCEL"
    today = "TODAY"
    day = "DAY"


class CalendarCallback(CallbackData, prefix="simple_calendar"):
    """Calendar navigation or selection in the diary.

    Attributes:
        act: Requested calendar action.
        year: Calendar year.
        month: Calendar month.
        day: Day entry or day number selected by the callback.
    """

    act: CalendarAction
    year: int | None = None
    month: int | None = None
    day: int | None = None
