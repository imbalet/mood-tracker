"""Public Telegram routers."""

from mood_tracker.presentation.handlers.calendar import router as calendar_router
from mood_tracker.presentation.handlers.events import router as events_router
from mood_tracker.presentation.handlers.export import router as export_router
from mood_tracker.presentation.handlers.fields import router as fields_router
from mood_tracker.presentation.handlers.onboarding import router as onboarding_router
from mood_tracker.presentation.handlers.reminders import router as reminders_router
from mood_tracker.presentation.handlers.today import router as today_router

__all__ = [
    "calendar_router",
    "events_router",
    "export_router",
    "fields_router",
    "onboarding_router",
    "reminders_router",
    "today_router",
]
