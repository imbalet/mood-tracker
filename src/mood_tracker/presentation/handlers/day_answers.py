"""Handlers for filling, resuming and editing a daily entry."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from mood_tracker.application.contracts.diary import (
    ClearDayText,
    CompleteDay,
    ConfirmReference,
    SaveDayValue,
    SkipDayText,
)
from mood_tracker.application.errors import DayNotFound, FieldNotFound
from mood_tracker.application.ports import Clock
from mood_tracker.domain.errors import IncompleteDay, InvalidFieldValue
from mood_tracker.presentation.callbacks.callbacks import (
    ClearDayTextCallback,
    CompleteDayCallback,
    DayValueCallback,
    ReferenceCallback,
    SkipTextCallback,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.handlers.day_common import get_day_context
from mood_tracker.presentation.handlers.day_ui import render_after_answer, render_day
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.screens.day import (
    ReferenceReviewScreen,
    make_reference_review_view,
)
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    Diary,
    DiaryTextData,
    InvalidPresentationData,
    PresentationData,
)
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="day_answers")


@router.callback_query(DayValueCallback.filter())
async def save_value(
    query: CallbackQueryWithMessage,
    callback_data: DayValueCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
) -> None:
    """Persist a Scale or Ordinal answer selected from an inline keyboard."""
    profile, day_date = await get_day_context(callback_data.day, telegram_id, services)
    try:
        review = await services.save_day_value().execute(
            SaveDayValue(
                profile.id, day_date, callback_data.field_id, callback_data.value
            )
        )
    # TODO: move to exception handler
    except FieldNotFound, InvalidFieldValue:
        await query.answer(TEXTS[TextKey.FIELD_VALUE_UNAVAILABLE], show_alert=True)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    if review is not None:
        await update_main_message(
            ReferenceReviewScreen(make_reference_review_view(review)),
        )
    else:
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


@router.callback_query(SkipTextCallback.filter())
async def skip_text(
    query: CallbackQueryWithMessage,
    callback_data: SkipTextCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    """Persist an explicit Text skip."""
    profile, day_date = await get_day_context(callback_data.day, telegram_id, services)
    try:
        await services.skip_day_text().execute(
            SkipDayText(profile.id, day_date, callback_data.field_id)
        )
    except FieldNotFound, InvalidFieldValue:
        await query.answer(TEXTS[TextKey.FIELD_VALUE_UNAVAILABLE], show_alert=True)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await render_day(
        query, presentation_data, profile, day_date, services, update_main_message
    )


@router.callback_query(CompleteDayCallback.filter())
async def complete_day(
    query: CallbackQueryWithMessage,
    callback_data: CompleteDayCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    profile, day_date = await get_day_context(callback_data.day, telegram_id, services)
    try:
        await services.complete_day().execute(CompleteDay(profile.id, day_date))
    except IncompleteDay:
        await query.answer(TEXTS[TextKey.DAY_MISSING_REQUIRED], show_alert=True)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await render_day(
        query, presentation_data, profile, day_date, services, update_main_message
    )


@router.callback_query(ClearDayTextCallback.filter())
async def clear_day_text(
    query: CallbackQueryWithMessage,
    callback_data: ClearDayTextCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    profile, day_date = await get_day_context(callback_data.day, telegram_id, services)
    try:
        await services.clear_day_text().execute(
            ClearDayText(profile.id, day_date, callback_data.field_id)
        )
    except FieldNotFound, InvalidFieldValue:
        await query.answer(TEXTS[TextKey.FIELD_VALUE_UNAVAILABLE], show_alert=True)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await render_day(
        query, presentation_data, profile, day_date, services, update_main_message
    )


@router.callback_query(ReferenceCallback.filter())
async def confirm_reference(
    query: CallbackQueryWithMessage,
    callback_data: ReferenceCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
) -> None:
    """Persist the answer to a candidate best/worst reference day."""
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    try:
        await services.confirm_reference().execute(
            ConfirmReference(
                profile.id,
                callback_data.day_id,
                callback_data.type,
                callback_data.is_new_record,
            )
        )
    except DayNotFound:
        await query.answer(TEXTS[TextKey.DAY_UNAVAILABLE], show_alert=True)
        return
    await query.answer()
    now = clock.now()
    await render_after_answer(
        query,
        state,
        presentation_data,
        profile,
        profile.timezone.local_date_at(now),
        services,
        update_main_message,
        instant=now,
    )


@router.message(Diary.waiting_text, F.text)
async def save_text(
    message: Message,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
) -> None:
    """Persist text supplied for the pending Text field."""
    profile = await get_user_profile(telegram_id, services)
    try:
        form_data = await presentation_data.require(DiaryTextData)
    except InvalidPresentationData:
        await _reset_text_flow(state, presentation_data, message, update_main_message)
        return
    if profile is None:
        await _reset_text_flow(state, presentation_data, message, update_main_message)
        return
    try:
        await services.save_day_value().execute(
            SaveDayValue(
                profile.id, form_data.day_date, form_data.field_id, message.text or ""
            )
        )
    except FieldNotFound, InvalidFieldValue:
        await _reset_text_flow(
            state,
            presentation_data,
            message,
            update_main_message,
            text_key=TextKey.TEXT_SAVE_FAILED,
        )
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await render_after_answer(
        message,
        state,
        presentation_data,
        profile,
        form_data.day_date,
        services,
        update_main_message,
        create_new=True,
        instant=clock.now(),
    )


async def _reset_text_flow(
    state: FSMContext,
    presentation_data: PresentationData,
    message: Message,
    update_main_message: UpdateMainMessage,
    *,
    text_key: TextKey = TextKey.OPEN_TODAY_AGAIN,
) -> None:
    """Discard an unrecoverable Text-input flow and explain how to restart it."""
    await state.set_state(None)
    await presentation_data.clear_flow()
    await update_main_message(TEXTS[text_key])
