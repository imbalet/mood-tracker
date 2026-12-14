"""Handlers for field default values."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from mood_tracker.application.contracts.questionnaires import (
    ListQuestionnaireFields,
    SetFieldDefault,
)
from mood_tracker.application.errors import FieldNotFound
from mood_tracker.domain.entities import (
    Field,
    FieldDefault,
    OrdinalConfig,
    TextConfig,
    UserProfile,
)
from mood_tracker.domain.enums import QuestionnaireKind
from mood_tracker.domain.errors import (
    CoreFieldViolation,
    InvalidFieldValue,
)
from mood_tracker.presentation.callbacks.callbacks import (
    DefaultOptionCallback,
    FieldAction,
    FieldCallback,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.handlers.fields.common import (
    invalidate_form,
    render_field,
)
from mood_tracker.presentation.queries import get_owned_field, get_user_profile
from mood_tracker.presentation.screens.fields_input import DefaultOptionScreen
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    FieldDefaultData,
    FieldDisplayChange,
    InvalidPresentationData,
    PresentationData,
)
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage

router = Router(name="fields_defaults")


@router.callback_query(
    FieldCallback.filter(
        F.action.in_(
            {
                FieldAction.DEFAULT_VALUE,
                FieldAction.DEFAULT_SKIP,
                FieldAction.DEFAULT_NONE,
            }
        )
    )
)
async def change_default(
    query: CallbackQueryWithMessage,
    callback_data: FieldCallback,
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
    field = await get_owned_field(profile, callback_data.field_id, services)
    if field is None:
        await query.answer(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True)
        return
    if callback_data.action is FieldAction.DEFAULT_VALUE:
        if isinstance(field.current_version.config, OrdinalConfig):
            await state.set_state(None)
            await presentation_data.clear_flow()
            await update_main_message(DefaultOptionScreen(field, callback_data.kind))
            return
        await state.set_state(FieldDisplayChange.waiting_default)
        await presentation_data.write(FieldDefaultData(field.id, callback_data.kind))
        prompt = (
            TEXTS[TextKey.FIELD_DEFAULT_TEXT_PROMPT]
            if isinstance(field.current_version.config, TextConfig)
            else TEXTS[TextKey.FIELD_DEFAULT_NUMBER_PROMPT]
        )
        await update_main_message(prompt)
        return
    default = (
        FieldDefault(None) if callback_data.action is FieldAction.DEFAULT_SKIP else None
    )
    try:
        field = await services.set_field_default().execute(
            SetFieldDefault(profile.id, field.id, default)
        )
    except CoreFieldViolation, InvalidFieldValue, FieldNotFound:
        await query.answer(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True)
        return
    await _render_default_field(
        profile,
        field,
        callback_data.kind,
        services,
        update_main_message,
    )


@router.callback_query(DefaultOptionCallback.filter())
async def choose_default_option(
    query: CallbackQueryWithMessage,
    callback_data: DefaultOptionCallback,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    profile = await get_user_profile(telegram_id, services)
    field = (
        await get_owned_field(profile, callback_data.field_id, services)
        if profile
        else None
    )
    if profile is None or field is None:
        await query.answer(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True)
        return
    config = field.current_version.config
    if (
        field.current_version.id != callback_data.version_id
        or not isinstance(config, OrdinalConfig)
        or not 0 <= callback_data.index < len(config.options)
    ):
        await query.answer(TEXTS[TextKey.FIELD_VALUE_UNAVAILABLE], show_alert=True)
        return
    try:
        field = await services.set_field_default().execute(
            SetFieldDefault(
                profile.id,
                field.id,
                FieldDefault(config.options[callback_data.index].value),
                callback_data.version_id,
            )
        )
    except CoreFieldViolation, InvalidFieldValue, FieldNotFound:
        await query.answer(TEXTS[TextKey.FIELD_VALUE_UNAVAILABLE], show_alert=True)
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await _render_default_field(
        profile,
        field,
        callback_data.kind,
        services,
        update_main_message,
    )


@router.message(FieldDisplayChange.waiting_default, F.text)
async def save_default(
    message: Message,
    state: FSMContext,
    presentation_data: PresentationData,
    telegram_id: int,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    try:
        data = await presentation_data.require(FieldDefaultData)
    except InvalidPresentationData:
        await invalidate_form(state, presentation_data, update_main_message)
        return
    profile = await get_user_profile(telegram_id, services)
    field = (
        await get_owned_field(profile, data.field_id, services)
        if profile is not None
        else None
    )
    if profile is None or field is None:
        await invalidate_form(state, presentation_data, update_main_message)
        return
    try:
        raw_value = message.text or ""
        value: int | str = raw_value
        if not isinstance(field.current_version.config, TextConfig):
            value = int(raw_value.strip())
        field = await services.set_field_default().execute(
            SetFieldDefault(profile.id, field.id, FieldDefault(value))
        )
    except ValueError, InvalidFieldValue, CoreFieldViolation:
        await update_main_message(TEXTS[TextKey.FIELD_DEFAULT_INVALID])
        return
    await state.set_state(None)
    await presentation_data.clear_flow()
    await _render_default_field(
        profile,
        field,
        data.questionnaire,
        services,
        update_main_message,
    )


async def _render_default_field(
    profile: UserProfile,
    field: Field,
    kind: QuestionnaireKind,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
) -> None:
    items = await services.list_questionnaire_fields().execute(
        ListQuestionnaireFields(profile.id, kind)
    )
    item = next((item for item in items if item.field.id == field.id), None)
    await render_field(
        field,
        update_main_message,
        item.placement if item else None,
        kind,
    )
