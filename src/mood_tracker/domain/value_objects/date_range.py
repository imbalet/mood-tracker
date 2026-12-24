"""Inclusive calendar-date range."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class DateRange:
    """An inclusive range of calendar dates.

    Attributes:
        date_from: First included date.
        date_to: Last included date.

    Raises:
        ValueError: If the first date is after the last date.
    """

    date_from: date
    date_to: date

    def __post_init__(self) -> None:
        """Reject reversed date boundaries."""
        if self.date_from > self.date_to:
            raise ValueError("Invalid date range")

    def contains(self, value: date) -> bool:
        """Check whether a date falls within the inclusive range.

        Args:
            value: Calendar date to check.

        Returns:
            True when the date lies between the boundaries, including both.
        """
        return self.date_from <= value <= self.date_to
