"""Questionnaire and field-management application contracts."""

from dataclasses import dataclass
from uuid import UUID

from mood_tracker.domain.entities import Field, FieldConfig, FieldDisplayConfig
from mood_tracker.domain.entities.field import FieldDefault
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import MoveDirection, QuestionnaireKind


@dataclass(frozen=True, slots=True)
class CreateField:
    """Create one custom field and its initial semantic version."""

    user_id: UUID
    name: str
    config: FieldConfig
    display_config: FieldDisplayConfig
    kind: QuestionnaireKind = QuestionnaireKind.DAY


@dataclass(frozen=True, slots=True)
class GetConfigurableField:
    """Read an owned field attached to a questionnaire."""

    user_id: UUID
    field_id: UUID


@dataclass(frozen=True, slots=True)
class RenameField:
    """Rename one user-owned field."""

    user_id: UUID
    field_id: UUID
    name: str


@dataclass(frozen=True, slots=True)
class SetFieldDisplay:
    """Replace one field's current display configuration."""

    user_id: UUID
    field_id: UUID
    display_config: FieldDisplayConfig


@dataclass(frozen=True, slots=True)
class SetFieldDefault:
    user_id: UUID
    field_id: UUID
    default: FieldDefault | None
    expected_version_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AddFieldVersion:
    """Append a new semantic configuration to one field."""

    user_id: UUID
    field_id: UUID
    config: FieldConfig


@dataclass(frozen=True, slots=True)
class ListQuestionnaireFields:
    """Read fields assigned to one explicit questionnaire."""

    user_id: UUID
    kind: QuestionnaireKind


@dataclass(frozen=True, slots=True)
class QuestionnaireFieldItem:
    """A semantic field resolved with its placement in one questionnaire."""

    field: Field
    placement: QuestionnaireField


@dataclass(frozen=True, slots=True)
class AttachFieldToQuestionnaire:
    """Attach an existing semantic field to one questionnaire."""

    user_id: UUID
    field_id: UUID
    kind: QuestionnaireKind


@dataclass(frozen=True, slots=True)
class DeleteQuestionnaireField:
    """Soft-delete a non-system field from one questionnaire only."""

    user_id: UUID
    field_id: UUID
    kind: QuestionnaireKind


@dataclass(frozen=True, slots=True)
class SetQuestionnaireFieldEnabled:
    """Hide or restore a field without deleting its historical values."""

    user_id: UUID
    field_id: UUID
    kind: QuestionnaireKind
    is_enabled: bool


@dataclass(frozen=True, slots=True)
class MoveQuestionnaireField:
    """Move a field inside one explicit questionnaire."""

    user_id: UUID
    field_id: UUID
    kind: QuestionnaireKind
    direction: MoveDirection
