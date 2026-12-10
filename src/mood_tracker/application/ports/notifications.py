"""Outbound notification delivery boundary."""

from enum import StrEnum
from typing import Protocol

from mood_tracker.domain.entities import UserProfile


class NotificationResult(StrEnum):
    SENT = "sent"
    BLOCKED = "blocked"
    FAILED = "failed"


class NotificationSender(Protocol):
    async def send_daily_reminder(self, user: UserProfile) -> NotificationResult: ...
