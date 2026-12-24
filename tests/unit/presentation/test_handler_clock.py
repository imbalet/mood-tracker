from datetime import UTC, date, datetime, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.presentation.callbacks.events import (
    EventAction,
    EventCallback,
    EventTimeCallback,
)
from mood_tracker.presentation.handlers.calendar import open_dates
from mood_tracker.presentation.handlers.events import (
    capture_event,
    change_time_prompt,
    choose_time,
)
from mood_tracker.presentation.handlers.today import open_today_from_menu


@pytest.mark.parametrize(
    ("instant", "expected"),
    [
        (datetime(2025, 1, 1, 20, 59, tzinfo=UTC), date(2025, 1, 1)),
        (datetime(2025, 1, 1, 21, 0, tzinfo=UTC), date(2025, 1, 2)),
    ],
)
async def test_handlers_use_local_date(instant, expected):
    profile = SimpleNamespace(
        id=1, timezone=UserTimezone("Europe/Moscow"), sequential_day=False
    )
    clock = Mock(now=Mock(return_value=instant))
    state = SimpleNamespace(set_state=AsyncMock())
    data = SimpleNamespace(clear_flow=AsyncMock(), set_sequential_day=AsyncMock())
    services = Mock()
    form = SimpleNamespace(day_date=expected, day=None)
    services.get_day.return_value.execute = AsyncMock(return_value=form)
    with (
        patch(
            "mood_tracker.presentation.handlers.today.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch("mood_tracker.presentation.handlers.today.render_day", AsyncMock()),
        patch(
            "mood_tracker.presentation.handlers.calendar.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.calendar._render_dates", AsyncMock()
        ) as render_dates,
        patch(
            "mood_tracker.presentation.handlers.events.get_user_profile",
            AsyncMock(return_value=profile),
        ),
    ):
        await open_today_from_menu(
            Mock(),
            state=state,
            presentation_data=data,
            telegram_id=1,
            services=services,
            clock=clock,
            update_main_message=AsyncMock(),
        )
        assert (
            services.get_day.return_value.execute.await_args.args[0].day_date
            == expected
        )
        await open_dates(
            Mock(),
            state=state,
            presentation_data=data,
            telegram_id=1,
            services=services,
            clock=clock,
            update_main_message=AsyncMock(),
        )
        assert render_dates.await_args.args[2] == expected
        update = AsyncMock()
        await capture_event(
            Mock(), SimpleNamespace(args=None), state, data, 1, services, clock, update
        )
        assert update.await_args.args[0].date == expected
    assert clock.now.call_count == 3


async def test_event_now_uses_injected_clock():
    profile = SimpleNamespace(id=1, timezone=UserTimezone("Europe/Moscow"))
    clock = Mock(now=Mock(return_value=datetime(2025, 1, 1, 21, 15, tzinfo=UTC)))
    with (
        patch(
            "mood_tracker.presentation.handlers.events.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.events._create_and_prompt", AsyncMock()
        ) as create,
    ):
        await choose_time(
            Mock(),
            EventTimeCallback(day="20250102", now=True),
            Mock(),
            Mock(),
            1,
            Mock(),
            clock,
            AsyncMock(),
        )
    assert create.await_args.args[4] == time(0, 15)
    clock.now.assert_called_once()


async def test_event_now_keeps_original_day_after_midnight():
    profile = SimpleNamespace(id=1, timezone=UserTimezone("Europe/Moscow"))
    clock = Mock(now=Mock(return_value=datetime(2025, 1, 1, 21, 15, tzinfo=UTC)))
    with (
        patch(
            "mood_tracker.presentation.handlers.events.get_user_profile",
            AsyncMock(return_value=profile),
        ),
        patch(
            "mood_tracker.presentation.handlers.events._create_and_prompt", AsyncMock()
        ) as create,
    ):
        await choose_time(
            Mock(),
            EventTimeCallback(day="20250101", now=True),
            Mock(),
            Mock(),
            1,
            Mock(),
            clock,
            AsyncMock(),
        )
    assert create.await_args.args[3:5] == (date(2025, 1, 1), time(0, 15))


async def test_change_event_time_uses_event_local_date(user_factory, event_factory):
    """Retain the event's recorded local date when requesting a new time."""
    profile = user_factory.build(timezone="Europe/Moscow")
    event = event_factory.build(
        user_id=profile.id,
        occurred_at=datetime(2025, 1, 1, 23, 30, tzinfo=UTC),
        timezone="Asia/Tokyo",
    )
    services = Mock()
    services.get_event.return_value.execute = AsyncMock(return_value=event)
    presentation_data = Mock(write=AsyncMock())
    with patch(
        "mood_tracker.presentation.handlers.events.get_user_profile",
        AsyncMock(return_value=profile),
    ):
        await change_time_prompt(
            Mock(),
            EventCallback(action=EventAction.CHANGE_TIME, event_id=event.id),
            Mock(set_state=AsyncMock()),
            presentation_data,
            profile.telegram_id,
            services,
            AsyncMock(),
        )
    assert presentation_data.write.await_args.args[0].day_date == date(2025, 1, 2)
