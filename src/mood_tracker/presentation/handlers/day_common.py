"""Handlers for filling, resuming and editing a daily entry."""

from datetime import date

from mood_tracker.domain.entities import UserProfile
from mood_tracker.presentation.errors import StaleCallback
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.services import ApplicationServices


async def get_day_context(
    encoded_day: str,
    telegram_id: int,
    services: ApplicationServices,
) -> tuple[UserProfile, date]:
    """Resolve an owned profile and a callback date."""
    profile = await get_user_profile(telegram_id, services)
    day_date = _parse_day(encoded_day)
    if profile is None or day_date is None:
        raise StaleCallback
    return profile, day_date


def _parse_day(value: str) -> date | None:
    try:
        return date.fromisoformat(f"{value[:4]}-{value[4:6]}-{value[6:]}")
    except ValueError:
        return None
