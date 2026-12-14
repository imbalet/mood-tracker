"""Handlers for renaming a field."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from mood_tracker.application.contracts.questionnaires import (
    RenameField,
)
from mood_tracker.application.errors import FieldNotFound
from mood_tracker.domain.errors import InvalidFieldVersion
from mood_tracker.presentation.callbacks.callbacks import (
    FieldAction,
    FieldCallback,
)
from mood_tracker.presentation.handlers.fields.common import (
    invalidate_form,
    render_field,
)
from mood_tracker.presentation.queries import get_user_profile
from mood_tracker.presentation.screens.fields_input import (
    FieldNamePromptScreen,
    InvalidateScreen,
)
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    FieldRename,
    InvalidPresentationData,
    PresentationData,
    RenameFieldData,
)
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="fields_rename")


@router.callback_query(FieldCallback.filter(F.action == FieldAction.RENAME))
async def prompt_rename(
    query: CallbackQueryWithMessage,
    callback_data: FieldCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Collect a replacement display name."""
    await state.set_state(FieldRename.waiting_name)
    await presentation_data.write(RenameFieldData(callback_data.field_id))
    await query.answer()
    await update_main_message(FieldNamePromptScreen())


@router.message(FieldRename.waiting_name, F.text)
async def save_renamed_field(
    message: Message,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    """Persist a replacement name for one owned field."""
    try:
        form = await presentation_data.require(RenameFieldData)
    except InvalidPresentationData:
        await invalidate_form(state, presentation_data, update_main_message)
        return
    if not (name := (message.text or "").strip()):
        await update_main_message(InvalidateScreen())
        return
    profile = await get_user_profile(telegram_id, services)
    if profile is None:
        await invalidate_form(state, presentation_data, update_main_message)
        return
    try:
        field = await services.rename_field().execute(
            RenameField(profile.id, form.field_id, name)
        )
    except FieldNotFound, InvalidFieldVersion:
        await invalidate_form(state, presentation_data, update_main_message)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await render_field(field, update_main_message)
