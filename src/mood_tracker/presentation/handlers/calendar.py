"""Telegram entry points for browsing diary dates and month images."""

import asyncio
from datetime import date
from uuid import UUID

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, Message

from mood_tracker.application.contracts.calendar import GetMonthCalendar
from mood_tracker.application.ports import Clock
from mood_tracker.presentation.callbacks.calendar import (
    CalendarAction,
    CalendarCallback,
)
from mood_tracker.presentation.callbacks.navigation import (
    CalendarImageAction,
    CalendarImageCallback,
    MenuCallback,
    MenuSection,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.handlers.day_ui import render_day
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.rendering.calendar import MonthCalendarImageService
from mood_tracker.presentation.screens.calendar import (
    CalendarImageScreen,
    CalendarScreen,
)
from mood_tracker.presentation.screens.menu import MainMenuScreen
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import ExportFlow, PresentationData
from mood_tracker.presentation.utils.calendar import navigation_month, shift_month
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="calendar")


@router.callback_query(MenuCallback.filter(F.section == MenuSection.DATES))
@router.message(Command("dates"))
async def open_dates(
    event: Message | CallbackQueryWithMessage,
    *,
    telegram_id: int,
    state: FSMContext,
    services: ApplicationServices,
    clock: Clock,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Open the current user-local month in the status-aware date picker."""
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await update_main_message(TEXTS[TextKey.START_FIRST])
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    today = profile.timezone.local_date_at(clock.now())
    await _render_dates(
        profile.id,
        today.replace(day=1),
        today,
        services,
        update_main_message,
    )


@router.callback_query(CalendarCallback.filter())
async def browse_dates(
    query: CallbackQueryWithMessage,
    callback_data: CalendarCallback,
    *,
    telegram_id: int,
    state: FSMContext,
    services: ApplicationServices,
    clock: Clock,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Handle calendar navigation and open an owned selected day."""
    if callback_data.act is CalendarAction.ignore:
        await query.answer()
        return
    active_state = await state.get_state()
    if active_state in {
        ExportFlow.format.state,
        ExportFlow.period.state,
        ExportFlow.start_date.state,
        ExportFlow.end_date.state,
    }:
        await query.answer(TEXTS[TextKey.STALE_BUTTON], show_alert=True)
        return
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    if callback_data.act is CalendarAction.cancel:
        await state.set_state(None)
        await presentation_data.clear_flow()
        await update_main_message(MainMenuScreen())
        return
    today = profile.timezone.local_date_at(clock.now())
    if callback_data.act is CalendarAction.today:
        target = today
    else:
        try:
            if callback_data.year is None or callback_data.month is None:
                raise ValueError
            day_number = (
                callback_data.day if callback_data.act is CalendarAction.day else 1
            )
            if day_number is None:
                raise ValueError
            target = date(callback_data.year, callback_data.month, day_number)
        except ValueError, OverflowError:
            await query.answer(TEXTS[TextKey.CALENDAR_INVALID_DATE], show_alert=True)
            return
    await state.set_state(None)
    await presentation_data.clear_flow()
    if callback_data.act is CalendarAction.day:
        if target > today:
            await query.answer(TEXTS[TextKey.CALENDAR_FUTURE_DATE], show_alert=True)
            return
        await presentation_data.set_sequential_day(False)
        await render_day(
            presentation_data, profile, target, services, update_main_message
        )
        return
    try:
        month = navigation_month(callback_data.act, target, today)
    except ValueError, OverflowError:
        await query.answer(TEXTS[TextKey.CALENDAR_INVALID_DATE], show_alert=True)
        return
    await _render_dates(
        profile.id,
        month,
        today,
        services,
        update_main_message,
    )


@router.callback_query(MenuCallback.filter(F.section == MenuSection.CALENDAR))
@router.message(Command("calendar"))
async def open_month_image(
    event: Message | CallbackQueryWithMessage,
    *,
    telegram_id: int,
    state: FSMContext,
    services: ApplicationServices,
    clock: Clock,
    calendar_images: MonthCalendarImageService,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Render the user-local current month into the editable main screen."""
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        if not isinstance(event, Message):
            await event.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        else:
            await update_main_message(TEXTS[TextKey.START_FIRST])
        return
    await state.set_state(None)
    month = profile.timezone.local_date_at(clock.now()).replace(day=1)
    await _render_month(
        profile.id,
        month,
        False,
        services,
        calendar_images,
        update_main_message,
    )


@router.callback_query(CalendarImageCallback.filter())
async def browse_month_image(
    query: CallbackQueryWithMessage,
    callback_data: CalendarImageCallback,
    *,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    calendar_images: MonthCalendarImageService,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Replace a calendar photo with the requested neighbouring owned month."""
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    try:
        current = date(callback_data.year, callback_data.month, 1)
        offset = -1 if callback_data.action is CalendarImageAction.PREVIOUS else 1
        month = shift_month(current, offset)
    except ValueError, OverflowError:
        await query.answer(TEXTS[TextKey.CALENDAR_INVALID_DATE], show_alert=True)
        return
    today_month = profile.timezone.local_date_at(clock.now()).replace(day=1)
    if month > today_month:
        await query.answer(TEXTS[TextKey.CALENDAR_FUTURE_MONTH], show_alert=True)
        return
    await _render_month(
        profile.id,
        month,
        month < today_month,
        services,
        calendar_images,
        update_main_message,
    )


async def _render_dates(
    user_id: UUID,
    month: date,
    today: date,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    data = await services.get_month_calendar().execute(GetMonthCalendar(user_id, month))
    await update_main_message(CalendarScreen(data=data, today=today, month=month))


async def _month_image(
    user_id: UUID,
    month: date,
    services: ApplicationServices,
    calendar_images: MonthCalendarImageService,
) -> BufferedInputFile:
    data = await services.get_month_calendar().execute(GetMonthCalendar(user_id, month))
    return await asyncio.to_thread(calendar_images.render, data)


async def _render_month(
    user_id: UUID,
    month: date,
    can_go_next: bool,
    services: ApplicationServices,
    calendar_images: MonthCalendarImageService,
    update_main_message: UpdateMainMessage,
) -> None:
    image = await _month_image(user_id, month, services, calendar_images)
    await update_main_message(
        CalendarImageScreen(image=image, can_go_next=can_go_next, month=month)
    )
