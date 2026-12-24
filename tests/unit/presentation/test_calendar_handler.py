from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from aiogram.types import BufferedInputFile

from mood_tracker.application.contracts.calendar import MonthCalendar
from mood_tracker.presentation.callbacks.calendar import CalendarCallback
from mood_tracker.presentation.handlers.calendar import _month_image, browse_dates
from mood_tracker.presentation.rendering.calendar import MonthCalendarImageService
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import ExportFlow


@pytest.mark.asyncio
async def test_month_image_handler_reads_calendar_and_uses_injected_renderer() -> None:
    user_id = uuid4()
    month = date(2025, 2, 1)
    data = MonthCalendar(month=month, days=(), fields=(), references=None)
    use_case = SimpleNamespace(execute=AsyncMock(return_value=data))
    services = cast(
        ApplicationServices,
        SimpleNamespace(get_month_calendar=Mock(return_value=use_case)),
    )
    expected = BufferedInputFile(b"png", filename="calendar.png")
    render = Mock(return_value=expected)
    calendar_images = cast(
        MonthCalendarImageService,
        SimpleNamespace(render=render),
    )

    result = await _month_image(user_id, month, services, calendar_images)

    assert result is expected
    use_case.execute.assert_awaited_once()
    render.assert_called_once_with(data)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ("simple_calendar:IGNORE:::", None),
        ("simple_calendar:DAY:2025:2:30", "Некорректная дата."),
        ("simple_calendar:PREV-YEAR:1:1:1", "Некорректная дата."),
        ("simple_calendar:DAY:2025:1:3", "Будущую дату выбрать нельзя."),
    ],
)
async def test_calendar_rejects_bad_dates_and_acknowledges_empty_buttons(
    payload, expected, user_factory
):
    """Acknowledge ignored buttons and reject invalid calendar dates."""
    profile = user_factory.build(timezone="Europe/Moscow")
    query = AsyncMock()
    clock = Mock(now=Mock(return_value=datetime(2025, 1, 2, 20, tzinfo=UTC)))
    with patch(
        "mood_tracker.presentation.handlers.calendar.get_user_profile",
        AsyncMock(return_value=profile),
    ):
        await browse_dates(
            query,
            CalendarCallback.unpack(payload),
            telegram_id=profile.telegram_id,
            state=AsyncMock(),
            services=Mock(),
            clock=clock,
            presentation_data=AsyncMock(),
            update_main_message=AsyncMock(),
        )
    query.answer.assert_awaited_once()
    if expected:
        assert query.answer.await_args.args[0] == expected


async def test_today_navigation_uses_user_timezone(user_factory):
    """Navigate to today in the user timezone."""
    profile = user_factory.build(timezone="Pacific/Kiritimati")
    clock = Mock(now=Mock(return_value=datetime(2025, 1, 31, 12, tzinfo=UTC)))
    render = AsyncMock()
    with (
        patch(
            "mood_tracker.presentation.handlers.calendar.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch("mood_tracker.presentation.handlers.calendar._render_dates", render),
    ):
        await browse_dates(
            AsyncMock(),
            CalendarCallback.unpack("simple_calendar:TODAY:2025:1:0"),
            telegram_id=profile.telegram_id,
            state=AsyncMock(),
            services=Mock(),
            clock=clock,
            presentation_data=AsyncMock(),
            update_main_message=AsyncMock(),
        )
    assert render.await_args.args[1] == date(2025, 2, 1)
    assert render.await_args.args[2] == date(2025, 2, 1)


async def test_old_calendar_button_does_not_disrupt_active_export(user_factory):
    """Keep an active export flow safe from an old diary-calendar button."""
    profile = user_factory.build()
    query = AsyncMock()
    state = AsyncMock()
    state.get_state.return_value = ExportFlow.end_date.state
    presentation_data = AsyncMock()
    with patch(
        "mood_tracker.presentation.handlers.calendar.get_user_profile", AsyncMock()
    ) as lookup:
        await browse_dates(
            query,
            CalendarCallback.unpack("simple_calendar:DAY:2025:1:1"),
            telegram_id=profile.telegram_id,
            state=state,
            services=Mock(),
            clock=Mock(),
            presentation_data=presentation_data,
            update_main_message=AsyncMock(),
        )
    lookup.assert_not_awaited()
    presentation_data.clear_flow.assert_not_awaited()
    query.answer.assert_awaited_once()
