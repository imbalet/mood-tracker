"""The versioned JSON structures produced by diary export."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from mood_tracker.application.contracts import export as dto
from mood_tracker.domain.entities import FieldDisplayConfig, OrdinalOption
from mood_tracker.domain.enums import FieldType


@dataclass(frozen=True, slots=True)
class Metadata:
    """Format version, generation time, and export scope.

    Attributes:
        format: Selected export format.
        schema_version: Version of this JSON format.
        exported_at: UTC time when the export was created.
        scope: Export scope, either all history or a date range.
        timezone: IANA timezone name.
        date_from: First included date, or None for all history.
        date_to: Last included date, or None for all history.
    """

    format: dto.ExportFormat
    schema_version: int
    exported_at: datetime
    scope: Literal["all", "range"]
    timezone: str
    date_from: date | None
    date_to: date | None


@dataclass(frozen=True, slots=True)
class ScaleConfig:
    """Inclusive bounds of a scale in the JSON document.

    Attributes:
        min: Inclusive lower bound.
        max: Inclusive upper bound.
    """

    min: int
    max: int


@dataclass(frozen=True, slots=True)
class OrdinalConfig:
    """Ordered options of an ordinal field in the JSON document.

    Attributes:
        options: Ordered options with their values and labels.
    """

    options: tuple[OrdinalOption, ...]


@dataclass(frozen=True, slots=True)
class TextConfig:
    """Empty configuration for a text field in the JSON document."""

    pass


@dataclass(frozen=True, slots=True)
class FieldVersion:
    """One semantic field version in the full JSON document.

    Attributes:
        id: Identifier of this record.
        field_id: Identifier of the associated field.
        type: Type or role of the record.
        config: Configuration for this field version.
        created_at: UTC creation time.
    """

    id: UUID
    field_id: UUID
    type: FieldType
    config: ScaleConfig | OrdinalConfig | TextConfig
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RangeField:
    """Field details included in an export limited to a date range.

    Attributes:
        id: Identifier of this record.
        name: Current field name.
        display_config: Current field display settings.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
    """

    id: UUID
    name: str
    display_config: FieldDisplayConfig
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class References:
    """Current reference days and the history of their changes.

    Attributes:
        current: Current reference days, or None when unset.
        history: Recorded reference changes.
    """

    current: dto.ExportReferences | None
    history: tuple[dto.ExportReference, ...]


@dataclass(frozen=True, slots=True)
class FullExport:
    """Complete, versioned JSON representation of an owner snapshot.

    Attributes:
        fields: Field definitions included in the export.
        field_versions: Semantic versions needed to interpret answers.
        days: Day entries included in the snapshot.
        events: Events included in the document or local date.
        profile: Owner settings without the Telegram identifier.
        notifications: Reminder settings, or None when unavailable.
        questionnaires: Day and event questionnaires.
        questionnaire_fields: Field placements in questionnaires.
        references: Current reference days and their history.
    """

    metadata: Metadata
    fields: tuple[dto.ExportField, ...]
    field_versions: tuple[FieldVersion, ...]
    days: tuple[dto.ExportDay, ...]
    events: tuple[dto.ExportEvent, ...]
    profile: dto.ExportProfile
    notifications: dto.ExportNotifications | None
    questionnaires: tuple[dto.ExportQuestionnaire, ...]
    questionnaire_fields: tuple[dto.ExportPlacement, ...]
    references: References


@dataclass(frozen=True, slots=True)
class RangeExport:
    """Versioned JSON representation limited to a date range.

    Attributes:
        fields: Field definitions included in the export.
        field_versions: Semantic versions needed to interpret answers.
        days: Day entries included in the snapshot.
        events: Events included in the document or local date.
    """

    metadata: Metadata
    fields: tuple[RangeField, ...]
    field_versions: tuple[FieldVersion, ...]
    days: tuple[dto.ExportDay, ...]
    events: tuple[dto.ExportEvent, ...]


@dataclass(frozen=True, slots=True)
class TextField:
    """Text field definition in the compact format.

    Attributes:
        type: Type or role of the record.
    """

    type: Literal[FieldType.TEXT] = FieldType.TEXT


@dataclass(frozen=True, slots=True)
class ScaleField:
    """Scale field definition in the compact format.

    Attributes:
        type: Type or role of the record.
        min: Inclusive lower bound.
        max: Inclusive upper bound.
    """

    type: Literal[FieldType.SCALE]
    min: int
    max: int


@dataclass(frozen=True, slots=True)
class OrdinalField:
    """Ordinal field definition in the compact format.

    Attributes:
        type: Type or role of the record.
        options: Ordered options with their values and labels.
    """

    type: Literal[FieldType.ORDINAL]
    options: tuple[OrdinalOption, ...]


@dataclass(frozen=True, slots=True)
class TextFieldWithRoles(TextField):
    """Compact text field with questionnaire roles.

    Attributes:
        roles: System roles attached to the field.
    """

    roles: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ScaleFieldWithRoles(ScaleField):
    """Compact scale field with questionnaire roles.

    Attributes:
        roles: System roles attached to the field.
    """

    roles: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OrdinalFieldWithRoles(OrdinalField):
    """Compact ordinal field with questionnaire roles.

    Attributes:
        roles: System roles attached to the field.
    """

    roles: tuple[str, ...] = ()


CompactField = (
    TextField
    | ScaleField
    | OrdinalField
    | TextFieldWithRoles
    | ScaleFieldWithRoles
    | OrdinalFieldWithRoles
)
Answers = dict[str, int | str | None]


@dataclass(frozen=True, slots=True)
class CompactDay:
    """The status of a day and readable answers in the compact format.

    Attributes:
        status: Current state of the day or event.
        answers: Stored or readable answers, depending on the format.
    """

    status: str
    answers: Answers


@dataclass(frozen=True, slots=True)
class CompactEvent:
    """The local event time, status, and readable answers.

    Attributes:
        time: Local event time including its UTC offset.
        status: Current state of the day or event.
        answers: Stored or readable answers, depending on the format.
    """

    time: str
    status: str
    answers: Answers


@dataclass(frozen=True, slots=True)
class CompactEventWithTimezone(CompactEvent):
    """Compact event whose timezone differs from the profile.

    Attributes:
        timezone: IANA timezone name.
    """

    timezone: str


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    """One local calendar date with its day and events.

    Attributes:
        date: Local calendar date.
        day: Day entry or day number selected by the callback.
        events: Events included in the document or local date.
    """

    date: date
    day: CompactDay | None
    events: tuple[CompactEvent | CompactEventWithTimezone, ...]


@dataclass(frozen=True, slots=True)
class CompactExport:
    """Versioned JSON representation for reading and analysis.

    Attributes:
        fields: Field definitions included in the export.
        timeline: Entries grouped and ordered by local date.
    """

    metadata: Metadata
    fields: dict[str, CompactField]
    timeline: tuple[TimelineEntry, ...]


@dataclass(frozen=True, slots=True)
class CompactCatalog:
    """Names and value labels used while building a compact export.

    Attributes:
        fields: Field definitions included in the export.
        names: Export names indexed by field version identifier.
        labels: Readable ordinal labels indexed by version and stored value.
    """

    fields: dict[str, CompactField]
    names: dict[UUID, str]
    labels: dict[tuple[UUID, int], str]
