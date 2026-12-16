"""Handlers for filling, resuming and editing a daily entry."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext

from mood_tracker.application.contracts.questionnaires import (
    ListQuestionnaireFields,
)
from mood_tracker.domain.enums import (
    QuestionnaireKind,
)
from mood_tracker.presentation.callbacks.day import (
    DayModeCallback,
    DayQuestionMoveCallback,
)
from mood_tracker.presentation.callbacks.navigation import (
    MenuCallback,
    MenuSection,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.errors import StaleCallback
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.screens.day_settings import DaySettingsScreen
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    PresentationData,
)
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="day_settings")


@router.callback_query(MenuCallback.filter(F.section == MenuSection.DAY_SETTINGS))
@router.callback_query(DayModeCallback.filter())
@router.callback_query(DayQuestionMoveCallback.filter())
async def day_settings(
    query: CallbackQueryWithMessage,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
    callback_data: MenuCallback | DayModeCallback | DayQuestionMoveCallback,
) -> None:
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    if isinstance(callback_data, DayModeCallback):
        await services.set_day_mode().execute(profile.id, callback_data.sequential)
    elif isinstance(callback_data, DayQuestionMoveCallback) and callback_data.direction:
        await services.move_day_question().execute(
            profile.id, callback_data.field_id, callback_data.direction
        )
    if (
        not isinstance(callback_data, DayQuestionMoveCallback)
        or callback_data.direction
    ):
        profile = await get_user_profile(telegram_id, services)
    if profile is None:
        raise StaleCallback
    items = await services.list_questionnaire_fields().execute(
        ListQuestionnaireFields(profile.id, QuestionnaireKind.DAY)
    )
    await state.set_state(None)
    await presentation_data.clear_flow()
    selected_id = (
        callback_data.field_id
        if isinstance(callback_data, DayQuestionMoveCallback)
        else None
    )
    await update_main_message(DaySettingsScreen(profile, items, selected_id))
