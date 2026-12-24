"""Month navigation helpers for date-picker screens."""

from datetime import date

from mood_tracker.presentation.callbacks.calendar import CalendarAction


def navigation_month(
    action: CalendarAction, target: date, today: date, *, limit_today: bool = True
) -> date:
    """Resolve a calendar navigation action to a month.

    Args:
        action: Calendar navigation action.
        target: Date identifying the currently displayed month.
        today: Current local date of the user.
        limit_today: Whether to prevent navigation beyond the current month.

    Returns:
        The first day of the selected month.

    Raises:
        ValueError: If navigation exceeds the supported year range.
    """
    if action is CalendarAction.today:
        return today.replace(day=1)
    if action is CalendarAction.prev_y:
        shift = -12
    elif action is CalendarAction.next_y:
        shift = 12
    elif action is CalendarAction.prev_m:
        shift = -1
    else:
        shift = 1
    month = shift_month(target.replace(day=1), shift)
    return min(month, today.replace(day=1)) if limit_today else month


def shift_month(month: date, offset: int) -> date:
    """Move a calendar month by a signed number of months.

    Args:
        month: Date identifying the starting month.
        offset: Signed number of months to move.

    Returns:
        The first day of the resulting month.

    Raises:
        ValueError: If the resulting year is outside the supported range.
    """
    index = month.year * 12 + month.month - 1 + offset
    return date(index // 12, index % 12 + 1, 1)
