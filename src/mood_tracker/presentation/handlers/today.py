"""Handlers for filling, resuming and editing a daily entry."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from mood_tracker.application.contracts.diary import (
    GetDay,
)
from mood_tracker.application.ports import Clock
from mood_tracker.domain.enums import (
    DayStatus,
)
from mood_tracker.presentation.callbacks.callbacks import (
    EditDayValueCallback,
    MenuCallback,
    MenuSection,
    OpenDayCallback,
    ReturnDayContextCallback,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.handlers.day_answers import router as answers_router
from mood_tracker.presentation.handlers.day_common import get_day_context
from mood_tracker.presentation.handlers.day_settings import router as settings_router
from mood_tracker.presentation.handlers.day_ui import (
    continue_sequential,
    prompt_field,
    render_after_answer,
    render_day,
)
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    PresentationData,
)
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="today")


@router.callback_query(MenuCallback.filter(F.section == MenuSection.TODAY))
@router.message(Command("today"))
async def open_today_from_menu(
    event: Message | CallbackQueryWithMessage,
    *,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
) -> None:
    # TODO: maybe move user profile check to middleware
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await update_main_message(TEXTS[TextKey.START_FIRST])
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    form = await services.get_day().execute(
        GetDay(profile.id, profile.timezone.local_date_at(clock.now()))
    )
    sequential = profile.sequential_day and (
        form.day is None or form.day.status is DayStatus.DRAFT
    )
    await presentation_data.set_sequential_day(sequential)
    if sequential:
        await continue_sequential(
            event,
            state,
            presentation_data,
            profile,
            form.day_date,
            services,
            update_main_message,
            form=form,
        )
        return
    await render_day(
        event,
        presentation_data,
        profile,
        form.day_date,
        services,
        update_main_message,
        form=form,
    )


@router.callback_query(OpenDayCallback.filter())
async def open_day_card(
    query: CallbackQueryWithMessage,
    callback_data: OpenDayCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
) -> None:
    """Return from an answer prompt to the selected day summary."""
    profile, day_date = await get_day_context(callback_data.day, telegram_id, services)
    await state.set_state(None)
    await presentation_data.clear_flow()
    await presentation_data.set_sequential_day(False)
    await render_after_answer(
        query,
        state,
        presentation_data,
        profile,
        day_date,
        services,
        update_main_message,
        instant=clock.now(),
    )


@router.callback_query(ReturnDayContextCallback.filter())
async def return_day_context(
    query: CallbackQueryWithMessage,
    callback_data: ReturnDayContextCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    profile, day_date = await get_day_context(callback_data.day, telegram_id, services)
    field_id = await presentation_data.day_prompt()
    if field_id is not None:
        form = await services.get_day().execute(GetDay(profile.id, day_date))
        field = next((field for field in form.fields if field.id == field_id), None)
        if field is not None:
            await prompt_field(
                query,
                state,
                presentation_data,
                form,
                field,
                update_main_message,
                services=services,
            )
            return
    await render_day(
        query,
        presentation_data,
        profile,
        day_date,
        services,
        update_main_message,
    )


@router.callback_query(EditDayValueCallback.filter())
async def edit_value(
    query: CallbackQueryWithMessage,
    callback_data: EditDayValueCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    """Prompt a field of an existing day for a replacement value."""
    profile, day_date = await get_day_context(callback_data.day, telegram_id, services)
    form = await services.get_day().execute(GetDay(profile.id, day_date))
    field = next(
        (item for item in form.fields if item.id == callback_data.field_id), None
    )
    if field is None:
        await query.answer(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True)
        return
    await query.answer()
    await prompt_field(
        query,
        state,
        presentation_data,
        form,
        field,
        update_main_message,
        services=services,
    )


router.include_routers(settings_router, answers_router)
