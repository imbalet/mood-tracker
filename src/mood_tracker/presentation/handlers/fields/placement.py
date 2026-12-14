"""Handlers for field participation in questionnaires."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext

from mood_tracker.application.contracts.questionnaires import (
    DeleteQuestionnaireField,
    ListQuestionnaireFields,
    SetQuestionnaireFieldEnabled,
)
from mood_tracker.application.errors import FieldNotFound
from mood_tracker.domain.errors import (
    CoreFieldViolation,
    InvalidFieldVersion,
    QuestionnaireViolation,
)
from mood_tracker.presentation.callbacks.callbacks import (
    FieldAction,
    FieldCallback,
    QuestionnaireFieldAction,
    QuestionnaireFieldCallback,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.handlers.fields.common import (
    render_field,
    render_fields,
)
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.screens.fields_input import DeleteConfirmationScreen
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    PresentationData,
)
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="fields_placement")


@router.callback_query(FieldCallback.filter(F.action == FieldAction.DELETE))
async def delete_confirmation(
    query: CallbackQueryWithMessage,
    callback_data: FieldCallback,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Ask the user to confirm removal from the selected questionnaire."""
    await update_main_message(
        DeleteConfirmationScreen(
            field_id=callback_data.field_id, kind=callback_data.kind
        )
    )


@router.callback_query(FieldCallback.filter(F.action == FieldAction.CONFIRM_DELETE))
async def delete_field(
    query: CallbackQueryWithMessage,
    callback_data: FieldCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    """Soft-delete one ordinary placement after confirmation."""
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    try:
        await services.delete_questionnaire_field().execute(
            DeleteQuestionnaireField(
                profile.id, callback_data.field_id, callback_data.kind
            )
        )
    except FieldNotFound, CoreFieldViolation, QuestionnaireViolation:
        await query.answer(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await query.answer(TEXTS[TextKey.FIELD_CONFIG_SAVED])
    await render_fields(
        profile,
        services,
        update_main_message,
        callback_data.kind,
    )


@router.callback_query(QuestionnaireFieldCallback.filter())
async def change_questionnaire_placement(
    query: CallbackQueryWithMessage,
    callback_data: QuestionnaireFieldCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await query.answer(TEXTS[TextKey.START_FIRST], show_alert=True)
        return
    try:
        if callback_data.action is QuestionnaireFieldAction.TOGGLE_REQUIRED:
            await query.answer(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True)
            return
        field = await services.set_questionnaire_field_enabled().execute(
            SetQuestionnaireFieldEnabled(
                profile.id,
                callback_data.field_id,
                callback_data.kind,
                callback_data.action is QuestionnaireFieldAction.ENABLE,
            )
        )
    except (
        FieldNotFound,
        CoreFieldViolation,
        InvalidFieldVersion,
        QuestionnaireViolation,
    ):
        await query.answer(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await query.answer(TEXTS[TextKey.FIELD_CONFIG_SAVED])
    items = await services.list_questionnaire_fields().execute(
        ListQuestionnaireFields(profile.id, callback_data.kind)
    )
    item = next((item for item in items if item.field.id == field.id), None)
    if item is None:
        return
    await render_field(
        field,
        update_main_message,
        item.placement,
        callback_data.kind,
    )
