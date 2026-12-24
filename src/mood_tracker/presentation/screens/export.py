"""Screens for selecting and confirming an export."""

from dataclasses import dataclass
from datetime import date
from typing import ClassVar, override

from aiogram.types import InlineKeyboardMarkup

from mood_tracker.presentation.callbacks.export import (
    ExportAction,
    ExportCallback,
    ExportDateCallback,
)
from mood_tracker.presentation.callbacks.navigation import MenuCallback, MenuSection
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.keyboards.date_calendar import MoodDateCalendar
from mood_tracker.presentation.screens.screen import Screen, ScreenContent


@dataclass
class ExportChoiceScreen(Screen):
    """Offer the available export formats."""

    text: ClassVar[str | TextKey | None] = TextKey.EXPORT_CHOOSE

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup:
        """Build the inline controls for this screen."""
        return (
            self._kbuilder.row(
                (TextKey.EXPORT_COMPACT, ExportCallback(action=ExportAction.COMPACT))
            )
            .row((TextKey.EXPORT_FULL, ExportCallback(action=ExportAction.FULL)))
            .row((TextKey.BACK_TO_MENU, MenuCallback(section=MenuSection.HOME)))
            .as_markup()
        )


@dataclass
class ExportPeriodScreen(Screen):
    """Offer the export period and show a privacy notice."""

    text: ClassVar[str | TextKey | None] = TextKey.EXPORT_PERIOD

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup:
        """Build the inline controls for this screen."""
        return (
            self._kbuilder.row(
                (TextKey.EXPORT_ALL, ExportCallback(action=ExportAction.ALL))
            )
            .row((TextKey.EXPORT_RANGE, ExportCallback(action=ExportAction.RANGE)))
            .row((TextKey.BACK, ExportCallback(action=ExportAction.BACK)))
            .as_markup()
        )


@dataclass
class ExportDateScreen(Screen):
    """Show a calendar for one boundary of the export period.

    Attributes:
        today: Today in the user timezone.
        month: Calendar month.
        start: Whether the initial date is being selected.
    """

    today: date
    month: date
    start: bool

    @override
    def _text(self) -> ScreenContent:
        """Return the prompt for the selected date boundary."""
        return TEXTS[
            TextKey.EXPORT_START_DATE if self.start else TextKey.EXPORT_END_DATE
        ]

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup:
        """Build the inline controls for this screen."""
        return MoodDateCalendar(
            self.today, {}, cancel_text=TEXTS[TextKey.BACK], callback=ExportDateCallback
        ).build(self.month.year, self.month.month)
