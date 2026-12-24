"""Callbacks for the personal export flow."""

from enum import StrEnum

from aiogram.filters.callback_data import CallbackData

from mood_tracker.presentation.callbacks.calendar import CalendarAction


class ExportAction(StrEnum):
    """Actions for choosing an export format and period."""

    COMPACT = "compact"
    FULL = "full"
    ALL = "all"
    RANGE = "range"
    BACK = "back"


class ExportCallback(CallbackData, prefix="export"):
    """A format or period choice in the export flow.

    Attributes:
        action: Requested export action.
    """

    action: ExportAction


class ExportDateCallback(CallbackData, prefix="export_date"):
    """Calendar navigation or selection in the export flow.

    Attributes:
        act: Requested calendar action.
        year: Calendar year.
        month: Calendar month.
        day: Day entry or day number selected by the callback.
    """

    act: CalendarAction
    year: int = 1
    month: int = 1
    day: int = 1
