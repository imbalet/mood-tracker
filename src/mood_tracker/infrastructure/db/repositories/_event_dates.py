"""UTC query bounds and local-date resolution for stored events."""

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import ColumnElement

from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.infrastructure.db.models import EventOrm


def local_date(instant: datetime, zone: str) -> date:
    """Resolve an event instant to its recorded local date.

    Args:
        instant: Timezone-aware UTC event instant.
        zone: IANA timezone name recorded for the event.

    Returns:
        The calendar date in the specified timezone.

    Raises:
        InvalidTimezone: If the IANA timezone is unknown.
        InvalidTimestamp: If the instant is naive or is not in UTC.
    """
    return UserTimezone(zone).local_date_at(instant)


def event_window(first: date, last: date) -> list[ColumnElement[bool]]:
    """Build broad UTC bounds for a local-date interval.

    The bounds include a spare UTC day at each end. Callers must still
    filter events by their recorded local dates.

    Args:
        first: First included local date.
        last: Last included local date.

    Returns:
        SQL filters selecting a superset of events in the interval.
    """
    filters: list[ColumnElement[bool]] = []
    if first > date.min:
        filters.append(
            EventOrm.occurred_at
            >= datetime.combine(first - timedelta(days=1), time.min, UTC)
        )
    if last < date.max - timedelta(days=1):
        filters.append(
            EventOrm.occurred_at
            < datetime.combine(last + timedelta(days=2), time.min, UTC)
        )
    return filters
