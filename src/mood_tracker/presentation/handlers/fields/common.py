"""Shared owner-scoped lookups and screen rendering for field handlers."""

from uuid import UUID

from aiogram.fsm.context import FSMContext

from mood_tracker.application.contracts.questionnaires import ListQuestionnaireFields
from mood_tracker.domain.entities import Field, UserProfile
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import QuestionnaireKind
from mood_tracker.presentation.screens.fields_cards import (
    FieldCardScreen,
    FieldListScreen,
    make_field_card_view,
)
from mood_tracker.presentation.screens.fields_input import (
    InputErrorScreen,
    InvalidateScreen,
)
from mood_tracker.presentation.screens.fields_order import (
    FieldOrderScreen,
    make_field_order_view,
)
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import PresentationData
from mood_tracker.presentation.utils.update_message import UpdateMainMessage


async def render_fields(
    profile: UserProfile,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
    kind: QuestionnaireKind = QuestionnaireKind.DAY,
) -> None:
    """Render the field settings list for an owned profile."""
    items = await services.list_questionnaire_fields().execute(
        ListQuestionnaireFields(profile.id, kind)
    )
    await update_main_message(FieldListScreen(items=items, kind=kind))


async def render_field(
    field: Field,
    update_main_message: UpdateMainMessage,
    placement: QuestionnaireField | None = None,
    kind: QuestionnaireKind = QuestionnaireKind.DAY,
    notice: str | None = None,
) -> None:
    """Render one field's settings card."""
    await update_main_message(
        FieldCardScreen(make_field_card_view(field, placement, kind), notice=notice),
    )


async def render_order(
    fields: tuple[Field, ...],
    selected_id: UUID | None,
    update_main_message: UpdateMainMessage,
    kind: QuestionnaireKind = QuestionnaireKind.DAY,
) -> None:
    """Render the selected-field order editor."""
    await update_main_message(
        FieldOrderScreen(make_field_order_view(fields, selected_id, kind)),
    )


async def show_input_error(
    update_main_message: UpdateMainMessage,
    error: str,
    prompt: str,
) -> None:
    """Keep an input flow open while explaining a validation failure."""
    # TODO: убрать, вынести в хендлеры
    await update_main_message(InputErrorScreen(error=error, prompt=prompt))


async def invalidate_form(
    state: FSMContext,
    presentation_data: PresentationData,
    update_main_message: UpdateMainMessage,
) -> None:
    """Clear corrupt FSM data and show a recoverable error."""
    await state.set_state(None)
    await presentation_data.clear_flow()
    await update_main_message(InvalidateScreen())
