from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery

from mood_tracker.application.contracts.export import (
    ExportDiaryCommand,
    ExportFormat,
    ExportResult,
)
from mood_tracker.domain.value_objects import DateRange
from mood_tracker.presentation.callbacks.calendar import (
    CalendarAction,
    CalendarCallback,
)
from mood_tracker.presentation.callbacks.export import (
    ExportAction,
    ExportCallback,
    ExportDateCallback,
)
from mood_tracker.presentation.constants import TextKey
from mood_tracker.presentation.handlers import export
from mood_tracker.presentation.state import (
    ExportFlow,
    ExportFlowData,
    InvalidPresentationData,
    PresentationData,
)


@pytest.fixture
async def flow(user_factory, fixed_now):
    """Create an authenticated export flow with isolated FSM storage."""
    profile = user_factory.build()
    state = FSMContext(
        storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1)
    )
    data = PresentationData(state)
    await data.set_main_message_id(42)
    await state.set_state(ExportFlow.format)
    query = Mock(spec=CallbackQuery)
    query.message = Mock(message_id=42)
    query.message.chat.id = profile.telegram_id
    query.message.answer_document = AsyncMock()
    query.answer = AsyncMock()
    update = AsyncMock()
    services = Mock()
    services.get_user_by_telegram_id.return_value.execute = AsyncMock(
        return_value=profile
    )
    execute = AsyncMock(return_value=ExportResult(b"{}", 1, 2, 3))
    services.export_diary.return_value.execute = execute

    async def click(action):
        """Dispatch a callback through the export router."""
        if isinstance(action, ExportAction):
            action = ExportCallback(action=action)
        query.data = action.pack()
        await export.router.callback_query.trigger(
            query,
            raw_state=await state.get_state(),
            state=state,
            presentation_data=data,
            telegram_id=profile.telegram_id,
            services=services,
            clock=Mock(now=Mock(return_value=fixed_now)),
            update_main_message=update,
        )

    await click(ExportAction.COMPACT)
    return SimpleNamespace(
        profile=profile,
        state=state,
        data=data,
        query=query,
        click=click,
        execute=execute,
        update=update,
        send=query.message.answer_document,
    )


def day(n):
    """Build a date-selection callback for the test calendar."""
    return ExportDateCallback(act=CalendarAction.day, year=2026, month=12, day=n)


async def test_range(flow):
    """Select an export range and send exactly one owned document."""
    await flow.click(ExportAction.RANGE)
    screen = flow.update.await_args.args[0].render()
    assert screen.reply_markup.inline_keyboard[-1][0].callback_data.startswith(
        "export_date:"
    )
    await flow.click(day(10))
    assert await flow.data.require(ExportFlowData) == ExportFlowData(
        ExportFormat.COMPACT, date(2026, 12, 10)
    )
    await flow.click(day(9))
    await flow.click(
        CalendarCallback(act=CalendarAction.day, year=2026, month=12, day=20)
    )
    flow.execute.assert_not_awaited()
    await flow.click(day(20))
    flow.execute.assert_awaited_once_with(
        ExportDiaryCommand(
            flow.profile.id,
            ExportFormat.COMPACT,
            DateRange(date(2026, 12, 10), date(2026, 12, 20)),
        )
    )
    assert "Событий — 3" in flow.send.await_args.kwargs["caption"]
    assert await flow.state.get_state() is None
    with pytest.raises(InvalidPresentationData):
        await flow.data.require(ExportFlowData)
    await flow.click(day(20))
    flow.send.assert_awaited_once()


async def test_back_and_all(flow):
    """Return to period selection and export all history."""
    await flow.click(ExportAction.RANGE)
    await flow.click(day(10))
    await flow.click(ExportDateCallback(act=CalendarAction.cancel))
    await flow.click(ExportAction.ALL)
    assert flow.execute.await_args.args[0].period is None
    flow.send.assert_awaited_once()


@pytest.mark.parametrize("reason", ["foreign", "stale", "missing", "busy"])
async def test_invalid(flow, reason, monkeypatch):
    """Reject stale, foreign, incomplete, or concurrent export requests."""
    if reason == "foreign":
        flow.query.message.chat.id += 1
    if reason == "stale":
        flow.query.message.message_id += 1
    if reason == "missing":
        await flow.data.clear_flow()
    if reason == "busy":
        monkeypatch.setattr(export, "_sending", {flow.profile.telegram_id})
    await flow.click(ExportAction.ALL)
    flow.execute.assert_not_awaited()
    flow.send.assert_not_awaited()


@pytest.mark.parametrize(
    "error", [TextKey.EXPORT_TOO_LARGE, TextKey.EXPORT_FAILED, TextKey.EXPORT_EMPTY]
)
async def test_retry(flow, error, monkeypatch):
    """Return to period selection after a failed export."""
    if error == TextKey.EXPORT_TOO_LARGE:
        monkeypatch.setattr(export, "_MAX_DOCUMENT_BYTES", 1)
    if error == TextKey.EXPORT_FAILED:
        flow.send.side_effect = TimeoutError
    if error == TextKey.EXPORT_EMPTY:
        flow.execute.return_value = ExportResult(b"{}", 0, 0, 0)
    await flow.click(ExportAction.RANGE)
    await flow.click(day(1))
    await flow.click(day(2))
    assert flow.update.await_args.args[0].notice == error
    assert await flow.state.get_state() == ExportFlow.period.state


async def test_future_range_remains_selectable(flow):
    """Allow future dates in an export range."""
    await flow.click(ExportAction.RANGE)
    await flow.click(
        ExportDateCallback(act=CalendarAction.day, year=2027, month=1, day=1)
    )
    await flow.click(
        ExportDateCallback(act=CalendarAction.day, year=2027, month=1, day=2)
    )
    assert flow.execute.await_args.args[0].period == DateRange(
        date(2027, 1, 1), date(2027, 1, 2)
    )


async def test_export_rejects_bad_date_and_navigation_at_lower_bound(flow):
    """Reject malformed dates and navigation below the supported year."""
    await flow.click(ExportAction.RANGE)
    await flow.click(
        ExportDateCallback(act=CalendarAction.day, year=2026, month=13, day=1)
    )
    assert await flow.state.get_state() == ExportFlow.start_date.state
    await flow.click(
        ExportDateCallback(act=CalendarAction.prev_y, year=1, month=1, day=1)
    )
    assert await flow.state.get_state() == ExportFlow.start_date.state
    flow.execute.assert_not_awaited()
    flow.send.assert_not_awaited()
