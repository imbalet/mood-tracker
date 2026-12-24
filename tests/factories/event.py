from datetime import datetime
from uuid import UUID, uuid7

from mood_tracker.domain.entities.event import Event
from mood_tracker.domain.value_objects import UserTimezone


class EventFactory:
    """Build event aggregates for tests."""

    def build(
        self, *, user_id: UUID, occurred_at: datetime, timezone: str = "UTC"
    ) -> Event:
        """Create a draft event at the specified instant and timezone.

        Args:
            user_id: Identifier of the event owner.
            occurred_at: Timezone-aware UTC instant of the event.
            timezone: IANA timezone recorded for the event.

        Returns:
            A new draft event with a generated identifier.
        """
        return Event(uuid7(), user_id, occurred_at, UserTimezone(timezone))
