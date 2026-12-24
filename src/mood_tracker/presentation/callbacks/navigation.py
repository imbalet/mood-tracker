"""Callback payloads for navigation interactions."""

from enum import StrEnum

from aiogram.filters.callback_data import CallbackData


class MenuSection(StrEnum):
    """Top-level screens available from the inline interface."""

    HOME = "home"
    TODAY = "today"
    FIELDS = "fields"
    DATES = "dates"
    CALENDAR = "calendar"
    DAY_SETTINGS = "day_settings"
    EXPORT = "export"


class CalendarImageAction(StrEnum):
    """Navigate an already rendered PNG month."""

    PREVIOUS = "previous"
    NEXT = "next"


class TimezoneCallback(CallbackData, prefix="timezone"):
    """Choose a predefined timezone or the manual-input path."""

    timezone: str


class MenuCallback(CallbackData, prefix="menu"):
    """Navigate between top-level inline screens."""

    section: MenuSection


class CalendarImageCallback(CallbackData, prefix="month_calendar"):
    """Select a neighbouring month for a PNG calendar."""

    action: CalendarImageAction
    year: int
    month: int
