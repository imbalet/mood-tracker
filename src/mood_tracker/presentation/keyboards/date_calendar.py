"""Personalized inline date picker with diary-status labels."""

import calendar
from collections.abc import Callable
from datetime import date

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from mood_tracker.domain.enums import DayStatus
from mood_tracker.presentation.callbacks.calendar import (
    CalendarAction,
    CalendarCallback,
)
from mood_tracker.presentation.constants import TEXTS, TextKey


class MoodDateCalendar:
    """Build a month calendar with diary-status labels.

    Args:
        today: Current calendar date in the user's timezone.
        statuses: Saved day statuses indexed by date.
        cancel_text: Optional replacement label for the cancel button.
        callback: Factory for callbacks belonging to the current flow.
    """

    def __init__(
        self,
        today: date,
        statuses: dict[date, DayStatus],
        *,
        cancel_text: str | None = None,
        callback: Callable[..., CallbackData] = CalendarCallback,
    ) -> None:
        self._cancel_text = cancel_text or TEXTS[TextKey.CALENDAR_CANCEL]
        self._callback = callback
        self._ignore = callback(act=CalendarAction.ignore).pack()
        self._today = today
        self._statuses = statuses

    def build(self, year: int, month: int) -> InlineKeyboardMarkup:
        """Build the Russian-language keyboard for a calendar month.

        Args:
            year: Calendar year to display.
            month: Calendar month to display, from 1 through 12.

        Returns:
            An inline keyboard with day and navigation buttons.

        Raises:
            ValueError: If the year or month is outside the supported range.
            IndexError: If the month exceeds the available month labels.
        """
        keyboard: list[list[InlineKeyboardButton]] = [
            [
                self._button(
                    TEXTS[TextKey.CALENDAR_PREVIOUS_YEAR],
                    CalendarAction.prev_y,
                    year,
                    month,
                ),
                InlineKeyboardButton(text=str(year), callback_data=self._ignore),
                self._button(
                    TEXTS[TextKey.CALENDAR_NEXT_YEAR],
                    CalendarAction.next_y,
                    year,
                    month,
                ),
            ],
            [
                self._button(
                    TEXTS[TextKey.CALENDAR_PREVIOUS_MONTH],
                    CalendarAction.prev_m,
                    year,
                    month,
                ),
                InlineKeyboardButton(
                    text=TEXTS[TextKey.CALENDAR_MONTHS].split("|")[month - 1],
                    callback_data=self._ignore,
                ),
                self._button(
                    TEXTS[TextKey.CALENDAR_NEXT_MONTH],
                    CalendarAction.next_m,
                    year,
                    month,
                ),
            ],
            [
                InlineKeyboardButton(text=weekday, callback_data=self._ignore)
                for weekday in TEXTS[TextKey.CALENDAR_WEEKDAYS].split("|")
            ],
        ]
        for week in calendar.monthcalendar(year, month):
            row: list[InlineKeyboardButton] = []
            for day_number in week:
                if day_number == 0:
                    row.append(
                        InlineKeyboardButton(text=" ", callback_data=self._ignore)
                    )
                    continue
                target = date(year, month, day_number)
                row.append(
                    InlineKeyboardButton(
                        text=_label(
                            target,
                            self._statuses.get(target),
                            today=self._today,
                        ),
                        callback_data=self._callback(
                            act=CalendarAction.day,
                            year=year,
                            month=month,
                            day=day_number,
                        ).pack(),
                    )
                )
            keyboard.append(row)
        keyboard.append(
            [
                self._button(self._cancel_text, CalendarAction.cancel, year, month),
                InlineKeyboardButton(text=" ", callback_data=self._ignore),
                self._button(
                    TEXTS[TextKey.CALENDAR_TODAY], CalendarAction.today, year, month
                ),
            ]
        )
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def _button(
        self, text: str, action: CalendarAction, year: int, month: int
    ) -> InlineKeyboardButton:
        return InlineKeyboardButton(
            text=text,
            callback_data=self._callback(
                act=action, year=year, month=month, day=1
            ).pack(),
        )


def _label(target: date, status: DayStatus | None, *, today: date) -> str:
    label: str
    if status is DayStatus.COMPLETE:
        label = f"{TEXTS[TextKey.CALENDAR_COMPLETE_MARK]} {target.day}"
    elif status is DayStatus.DRAFT:
        label = f"{TEXTS[TextKey.CALENDAR_DRAFT_MARK]} {target.day}"
    else:
        label = str(target.day)
    return f"{TEXTS[TextKey.CALENDAR_TODAY_MARK]} {label}" if target == today else label
