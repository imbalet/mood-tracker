"""Callback payloads for day interactions."""

from uuid import UUID

from aiogram.filters.callback_data import CallbackData

from mood_tracker.domain.enums import ReferenceType


class DayValueCallback(CallbackData, prefix="value"):
    """Save a numeric answer for one field on one date."""

    day: str
    field_id: UUID
    value: int


class OpenDayCallback(CallbackData, prefix="day"):
    """Return to one day's interactive summary card."""

    day: str


class ReturnDayContextCallback(CallbackData, prefix="day_return"):
    day: str


class DayModeCallback(CallbackData, prefix="day_mode"):
    sequential: bool


class DayQuestionMoveCallback(CallbackData, prefix="day_order"):
    field_id: UUID
    direction: int


class SkipTextCallback(CallbackData, prefix="skip"):
    """Skip a Text field for one date."""

    day: str
    field_id: UUID


class CompleteDayCallback(CallbackData, prefix="day_done"):
    day: str


class ClearDayTextCallback(CallbackData, prefix="day_clear"):
    day: str
    field_id: UUID


class ReferenceCallback(CallbackData, prefix="reference"):
    """Confirm or reject a candidate best/worst day."""

    day_id: UUID
    type: ReferenceType
    is_new_record: bool


class EditDayValueCallback(CallbackData, prefix="edit"):
    """Open an existing field value for editing."""

    day: str
    field_id: UUID
