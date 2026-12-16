"""Callback payloads for events interactions."""

from enum import StrEnum
from uuid import UUID

from aiogram.filters.callback_data import CallbackData

from mood_tracker.presentation.callbacks._compact import CompactCallbackData


class EventAction(StrEnum):
    START = "start"
    QUICK_TEXT = "quick_text"
    OPEN = "open"
    CONTINUE = "continue"
    COMPLETE = "complete"
    CHANGE_TIME = "change_time"
    DELETE = "delete"
    CONFIRM_DELETE = "confirm_delete"


class EventCallback(CallbackData, prefix="event"):
    action: EventAction
    event_id: UUID | None = None
    day: str | None = None


class EventTimeCallback(CallbackData, prefix="event_time"):
    day: str
    now: bool


class EventValueCallback(CompactCallbackData, prefix="evnt_vle"):
    event_id: UUID
    field_id: UUID
    value: int


class SkipEventFieldCallback(CompactCallbackData, prefix="evntskp"):
    event_id: UUID
    field_id: UUID
