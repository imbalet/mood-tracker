"""Callback payloads for fields interactions."""

from enum import StrEnum
from uuid import UUID

from aiogram.filters.callback_data import CallbackData

from mood_tracker.domain.enums import FieldType, MoveDirection, QuestionnaireKind
from mood_tracker.presentation.callbacks._compact import CompactCallbackData


class FieldAction(StrEnum):
    """Actions performed from an individual field card."""

    OPEN = "open"
    RENAME = "rename"
    VERSION = "version"
    ORDER = "order"
    EMOJI = "emoji"
    CLEAR_EMOJI = "clear_emoji"
    TOGGLE_CALENDAR = "toggle_calendar"
    PALETTE = "palette"
    DELETE = "delete"
    CONFIRM_DELETE = "confirm_delete"
    BACK = "back"
    DEFAULT = "default"
    DEFAULT_NONE = "default_none"
    DEFAULT_SKIP = "default_skip"
    DEFAULT_VALUE = "default_value"


class FieldsListAction(StrEnum):
    """Actions that do not require selecting an existing field."""

    CREATE = "create"
    ORDER = "order"
    SELECT = "select"
    ATTACH = "attach"


class FieldsListCallback(CallbackData, prefix="fields"):
    """Open a list-level field-management screen."""

    action: FieldsListAction
    kind: QuestionnaireKind = QuestionnaireKind.DAY


class FieldCallback(CallbackData, prefix="field"):
    """Address an owned field and one of its presentation actions."""

    action: FieldAction
    field_id: UUID
    kind: QuestionnaireKind = QuestionnaireKind.DAY


class FieldCreateCallback(CallbackData, prefix="field_create"):
    """Start custom-field creation with a fixed semantic type."""

    type: FieldType
    kind: QuestionnaireKind = QuestionnaireKind.DAY


class AttachFieldCallback(CallbackData, prefix="field_attach"):
    """Attach a field from the other questionnaire."""

    field_id: UUID
    kind: QuestionnaireKind


class QuestionnaireFieldAction(StrEnum):
    """Placement-only actions from a field card."""

    ENABLE = "enable"
    DISABLE = "disable"
    TOGGLE_REQUIRED = "toggle_required"


class QuestionnaireFieldCallback(CallbackData, prefix="questionnaire_field"):
    """Address an existing placement in an explicit questionnaire."""

    action: QuestionnaireFieldAction
    field_id: UUID
    kind: QuestionnaireKind


class FieldMoveCallback(CallbackData, prefix="field_move"):
    """Move one field one position within its owner's order."""

    field_id: UUID
    direction: MoveDirection
    kind: QuestionnaireKind = QuestionnaireKind.DAY


class OrdinalDraftAction(StrEnum):
    """Actions available while composing ordinal labels."""

    REMOVE = "remove"
    RESET = "reset"
    FINISH = "finish"


class OrdinalBaseCallback(CallbackData, prefix="ordinal_base"):
    """Choose whether the first ordinal value is the hidden zero marker."""

    value: int


class OrdinalDraftCallback(CallbackData, prefix="ordinal"):
    """Modify an in-progress ordinal configuration stored in FSM data."""

    action: OrdinalDraftAction


class PalettePreset(StrEnum):
    """Named palette choices understandable without raw color codes."""

    WARM = "warm"
    FOREST = "forest"
    COOL = "cool"
    CUSTOM = "custom"


class PaletteCallback(CallbackData, prefix="palette"):
    """Select a predefined or custom core-state palette."""

    field_id: UUID
    preset: PalettePreset


class DefaultOptionCallback(CompactCallbackData, prefix="defopt"):
    field_id: UUID
    version_id: UUID
    kind: QuestionnaireKind
    index: int
