"""Private Telegram workflow for exporting a personal diary."""

from datetime import date

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, Message

from mood_tracker.application.contracts.export import (
    ExportDiaryCommand,
    ExportFormat,
)
from mood_tracker.application.ports import Clock
from mood_tracker.domain.value_objects import DateRange
from mood_tracker.presentation.callbacks.calendar import CalendarAction
from mood_tracker.presentation.callbacks.export import (
    ExportAction,
    ExportCallback,
    ExportDateCallback,
)
from mood_tracker.presentation.callbacks.navigation import MenuCallback, MenuSection
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.screens.export import (
    ExportChoiceScreen,
    ExportDateScreen,
    ExportPeriodScreen,
)
from mood_tracker.presentation.screens.menu import MainMenuScreen
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    ExportFlowData,
    InvalidPresentationData,
    PresentationData,
)
from mood_tracker.presentation.state.groups import ExportFlow
from mood_tracker.presentation.utils.calendar import navigation_month
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="export")
_MAX_DOCUMENT_BYTES = 50_000_000


@router.callback_query(MenuCallback.filter(F.section == MenuSection.EXPORT))
@router.message(Command("export"))
async def open_export(
    event: Message | CallbackQueryWithMessage,
    *,
    telegram_id: int,
    services: ApplicationServices,
    state: FSMContext,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Open the export format selection for a registered user.

    Args:
        event: Incoming Telegram message or callback.
        telegram_id: Telegram identifier supplied by authentication middleware.
        services: Application use-case factories.
        state: FSM context used to switch between flow steps.
        presentation_data: Typed storage for the active presentation flow.
        update_main_message: Function used to render the interactive screen.
    """
    if await get_user_profile(telegram_id, services) is None:
        await update_main_message(TEXTS[TextKey.START_FIRST])
        return
    await presentation_data.clear_flow()
    await state.set_state(ExportFlow.format)
    await update_main_message(
        ExportChoiceScreen(), create_new=isinstance(event, Message)
    )


_sending: set[int] = set()
_dates = StateFilter(ExportFlow.start_date, ExportFlow.end_date)


@router.callback_query(
    ExportFlow.format,
    ExportCallback.filter(F.action.in_({ExportAction.COMPACT, ExportAction.FULL})),
)
async def choose_format(
    query: CallbackQueryWithMessage,
    callback_data: ExportCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Save the chosen format and offer period selection.

    Args:
        query: Incoming Telegram callback.
        callback_data: Parsed callback identifying the requested action.
        state: FSM context used to switch between flow steps.
        presentation_data: Typed storage for the active presentation flow.
        update_main_message: Function used to render the interactive screen.
    """
    await presentation_data.write(
        ExportFlowData(ExportFormat(callback_data.action.value))
    )
    await state.set_state(ExportFlow.period)
    await update_main_message(ExportPeriodScreen())


@router.callback_query(
    ExportFlow.period, ExportCallback.filter(F.action == ExportAction.BACK)
)
async def back_to_format(
    query: CallbackQueryWithMessage,
    state: FSMContext,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Discard the export flow and return to format selection.

    Args:
        query: Incoming Telegram callback.
        state: FSM context used to switch between flow steps.
        presentation_data: Typed storage for the active presentation flow.
        update_main_message: Function used to render the interactive screen.
    """
    await presentation_data.clear_flow()
    await state.set_state(ExportFlow.format)
    await update_main_message(ExportChoiceScreen())


@router.callback_query(
    _dates, ExportDateCallback.filter(F.act == CalendarAction.cancel)
)
async def back_to_period(
    query: CallbackQueryWithMessage,
    state: FSMContext,
    update_main_message: UpdateMainMessage,
) -> None:
    """Return from the date picker to period selection.

    Args:
        query: Incoming Telegram callback.
        state: FSM context used to switch between flow steps.
        update_main_message: Function used to render the interactive screen.
    """
    await state.set_state(ExportFlow.period)
    await update_main_message(ExportPeriodScreen())


@router.callback_query(
    _dates, ExportDateCallback.filter(F.act == CalendarAction.ignore)
)
async def ignore(query: CallbackQueryWithMessage) -> None:
    """Acknowledge a calendar button with no action.

    Args:
        query: Incoming Telegram callback.
    """
    await query.answer()


async def _flow(
    query: CallbackQueryWithMessage,
    state: FSMContext,
    presentation_data: PresentationData,
    update: UpdateMainMessage,
) -> ExportFlowData | None:
    """Read the active export flow or return to format selection."""
    try:
        return await presentation_data.require(ExportFlowData)
    except InvalidPresentationData:
        await back_to_format(query, state, presentation_data, update)
        return None


@router.callback_query(
    ExportFlow.period, ExportCallback.filter(F.action == ExportAction.RANGE)
)
@router.callback_query(_dates, ExportDateCallback.filter(F.act != CalendarAction.day))
async def navigate_calendar(
    query: CallbackQueryWithMessage,
    state: FSMContext,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
    callback_data: ExportDateCallback | ExportCallback,
) -> None:
    """Open or navigate the calendar for an export range.

    Args:
        query: Incoming Telegram callback.
        state: FSM context used to switch between flow steps.
        telegram_id: Telegram identifier supplied by authentication middleware.
        services: Application use-case factories.
        clock: Clock used for the export timestamp or local date.
        update_main_message: Function used to render the interactive screen.
        callback_data: Parsed callback identifying the requested action.
    """
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    today = profile.timezone.local_date_at(clock.now())
    if isinstance(callback_data, ExportCallback):
        await state.set_state(ExportFlow.start_date)
        month = today.replace(day=1)
    else:
        try:
            month = navigation_month(
                callback_data.act,
                date(callback_data.year, callback_data.month, 1),
                today,
                limit_today=False,
            )
        except ValueError, OverflowError:
            await query.answer(TEXTS[TextKey.EXPORT_INVALID_DATE], show_alert=True)
            return
    await update_main_message(
        ExportDateScreen(
            today=today,
            month=month,
            start=await state.get_state() == ExportFlow.start_date.state,
        )
    )


async def _target(
    query: CallbackQueryWithMessage, data: ExportDateCallback
) -> date | None:
    """Parse a calendar selection and report invalid dates."""
    try:
        return date(data.year, data.month, data.day)
    except ValueError, OverflowError:
        await query.answer(TEXTS[TextKey.EXPORT_INVALID_DATE], show_alert=True)
        return None


@router.callback_query(
    ExportFlow.start_date, ExportDateCallback.filter(F.act == CalendarAction.day)
)
async def select_start_date(
    query: CallbackQueryWithMessage,
    callback_data: ExportDateCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
) -> None:
    """Store the initial date and request the final date.

    Args:
        query: Incoming Telegram callback.
        callback_data: Parsed callback identifying the requested action.
        state: FSM context used to switch between flow steps.
        presentation_data: Typed storage for the active presentation flow.
        telegram_id: Telegram identifier supplied by authentication middleware.
        services: Application use-case factories.
        clock: Clock used for the export timestamp or local date.
        update_main_message: Function used to render the interactive screen.
    """
    target = await _target(query, callback_data)
    if not target:
        return
    flow = await _flow(query, state, presentation_data, update_main_message)
    if not flow:
        return
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    await presentation_data.write(ExportFlowData(flow.format, target))
    await state.set_state(ExportFlow.end_date)
    await update_main_message(
        ExportDateScreen(
            today=profile.timezone.local_date_at(clock.now()),
            month=target.replace(day=1),
            start=False,
        )
    )


@router.callback_query(
    ExportFlow.period, ExportCallback.filter(F.action == ExportAction.ALL)
)
@router.callback_query(
    ExportFlow.end_date, ExportDateCallback.filter(F.act == CalendarAction.day)
)
async def send_export(
    query: CallbackQueryWithMessage,
    callback_data: ExportCallback | ExportDateCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    clock: Clock,
    update_main_message: UpdateMainMessage,
) -> None:
    """Validate the selection and send an owner-scoped export.

    Args:
        query: Incoming Telegram callback.
        callback_data: Parsed callback identifying the requested action.
        state: FSM context used to switch between flow steps.
        presentation_data: Typed storage for the active presentation flow.
        telegram_id: Telegram identifier supplied by authentication middleware.
        services: Application use-case factories.
        clock: Clock used for the export timestamp or local date.
        update_main_message: Function used to render the interactive screen.
    """
    if (
        query.message.chat.id != telegram_id
        or query.message.message_id != await presentation_data.main_message_id()
    ):
        await stale_export(query)
        return
    flow = await _flow(query, state, presentation_data, update_main_message)
    if not flow:
        return
    period = None
    if isinstance(callback_data, ExportDateCallback):
        end = await _target(query, callback_data)
        if not end:
            return
        if not flow.date_from:
            await back_to_format(query, state, presentation_data, update_main_message)
            return
        if end < flow.date_from:
            await query.answer(TEXTS[TextKey.EXPORT_INVALID_DATE], show_alert=True)
            return
        period = DateRange(flow.date_from, end)
    if telegram_id in _sending:
        await stale_export(query)
        return
    _sending.add(telegram_id)
    try:
        notice = await _deliver(
            query, telegram_id, flow.format, period, services, clock
        )
        if notice is not None:
            await state.set_state(ExportFlow.period)
            await update_main_message(ExportPeriodScreen(notice=notice))
            return
        await presentation_data.clear_flow()
        await state.set_state(None)
        await update_main_message(MainMenuScreen(notice=TextKey.EXPORT_SENT))
    finally:
        _sending.discard(telegram_id)


async def _deliver(
    query: CallbackQueryWithMessage,
    telegram_id: int,
    fmt: ExportFormat,
    period: DateRange | None,
    services: ApplicationServices,
    clock: Clock,
) -> TextKey | None:
    """Build and send an export or return a notice for the user."""
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        return TextKey.START_FIRST
    result = await services.export_diary().execute(
        ExportDiaryCommand(profile.id, fmt, period)
    )
    if period and not (result.completed_days or result.draft_days or result.events):
        return TextKey.EXPORT_EMPTY
    if len(result.content) > _MAX_DOCUMENT_BYTES:
        return TextKey.EXPORT_TOO_LARGE
    suffix = (
        f"{period.date_from}_{period.date_to}"
        if period
        else f"all_{profile.timezone.local_date_at(clock.now())}"
    )
    caption = TEXTS[TextKey.EXPORT_CAPTION].format(
        format=TEXTS[
            TextKey.EXPORT_FULL if fmt is ExportFormat.FULL else TextKey.EXPORT_COMPACT
        ],
        period=f"{period.date_from:%d.%m.%Y} – {period.date_to:%d.%m.%Y}"
        if period
        else TEXTS[TextKey.EXPORT_ALL],
        completed=result.completed_days,
        draft=result.draft_days,
        events=result.events,
    )
    try:
        await query.message.answer_document(
            BufferedInputFile(
                result.content, filename=f"mood-tracker_{fmt.value}_{suffix}.json"
            ),
            caption=caption,
        )
    except TelegramAPIError, TimeoutError:
        return TextKey.EXPORT_FAILED
    return None


@router.callback_query(ExportDateCallback.filter())
@router.callback_query(ExportCallback.filter())
async def stale_export(query: CallbackQueryWithMessage) -> None:
    """Reject an export control from an inactive step.

    Args:
        query: Incoming Telegram callback.
    """
    await query.answer(TEXTS[TextKey.STALE_BUTTON], show_alert=True)
