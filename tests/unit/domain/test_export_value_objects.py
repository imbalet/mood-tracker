from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from mood_tracker.domain.entities import Event, OrdinalConfig, OrdinalOption
from mood_tracker.domain.errors import InvalidFieldValue, InvalidTimestamp
from mood_tracker.domain.value_objects import DateRange, UserTimezone


def test_ordinal_option_validates_and_supports_nonzero_first_value() -> None:
    """Resolve ordinal options with a nonzero starting value."""
    config = OrdinalConfig((OrdinalOption(-2, "Нет"), OrdinalOption(-1, "Да")))
    assert config.get_option(-2).label == "Нет"
    assert config.get_option(-1).label == "Да"
    for value in (-3, 0, True):
        with pytest.raises(InvalidFieldValue):
            config.get_option(value)


def test_local_time_and_dates_handle_daylight_saving(event_factory) -> None:
    """Keep distinct offsets during a repeated local hour."""
    timezone = UserTimezone("America/New_York")
    first = datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    second = datetime(2026, 11, 1, 6, 30, tzinfo=UTC)
    assert timezone.local_datetime_at(first).isoformat() == "2026-11-01T01:30:00-04:00"
    assert timezone.local_datetime_at(second).isoformat() == "2026-11-01T01:30:00-05:00"
    event: Event = event_factory.build(
        user_id=uuid4(), occurred_at=first, timezone=timezone.name
    )
    assert event.local_date == date(2026, 11, 1)
    assert event.local_datetime == timezone.local_datetime_at(first)
    with pytest.raises(InvalidTimestamp):
        timezone.local_datetime_at(datetime(2026, 1, 1))


def test_date_range_includes_both_bounds() -> None:
    """Include both boundaries of a date range."""
    interval = DateRange(date(2025, 1, 1), date(2025, 1, 2))
    assert interval.contains(date(2025, 1, 1))
    assert interval.contains(date(2025, 1, 2))
    assert not interval.contains(date(2025, 1, 3))
    with pytest.raises(ValueError):
        DateRange(date(2025, 1, 2), date(2025, 1, 1))
