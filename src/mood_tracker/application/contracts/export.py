"""Contracts for personal diary exports."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import PlainSerializer

from mood_tracker.domain.entities import FieldDefault, FieldDisplayConfig, FieldVersion
from mood_tracker.domain.value_objects import DateRange


class ExportFormat(StrEnum):
    """Supported JSON representations of a diary."""

    FULL = "full"
    COMPACT = "compact"


@dataclass(frozen=True, slots=True)
class ExportDiaryCommand:
    """Request one owner-scoped diary export.

    Attributes:
        user_id: Identifier of the data owner.
        format: Selected export format.
        period: Inclusive date range, or None for all history.
    """

    user_id: UUID
    format: ExportFormat
    period: DateRange | None = None


@dataclass(frozen=True, slots=True)
class ExportProfile:
    """Profile settings included in a complete snapshot.

    Attributes:
        timezone: IANA timezone name.
        sequential_day: Whether the day questionnaire is filled sequentially.
        day_question_order: Ordered field identifiers for the day questionnaire.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
    """

    timezone: str
    sequential_day: bool
    day_question_order: tuple[UUID, ...]
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExportNotifications:
    """Reminder settings included in a complete snapshot.

    Attributes:
        is_enabled: Whether this setting or field placement is enabled.
        reminder_time: Reminder time in the user timezone.
        repeat_interval: Interval between reminders.
        max_reminders_per_day: Maximum reminder count per local day.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
    """

    is_enabled: bool
    reminder_time: time
    repeat_interval: Annotated[
        timedelta,
        PlainSerializer(
            lambda value: value.total_seconds(), return_type=float, when_used="json"
        ),
    ]
    max_reminders_per_day: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExportField:
    """Field identity, display settings, default, and current version.

    Attributes:
        id: Identifier of this record.
        name: Current field name.
        current_version_id: Identifier of the current semantic field version.
        display_config: Current field display settings.
        default_config: Configured default, or None when absent.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
    """

    id: UUID
    name: str
    current_version_id: UUID
    display_config: FieldDisplayConfig
    default_config: FieldDefault | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExportQuestionnaire:
    """Questionnaire identity and its scope.

    Attributes:
        id: Identifier of this record.
        kind: Questionnaire kind.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
    """

    id: UUID
    kind: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExportPlacement:
    """A field placement and its settings in one questionnaire.

    Attributes:
        id: Identifier of this record.
        questionnaire_id: Identifier of the associated questionnaire.
        field_id: Identifier of the associated field.
        sort_order: Position of the field in its questionnaire.
        is_enabled: Whether this setting or field placement is enabled.
        is_required: Stored required flag of the questionnaire placement.
        role: System or ordinary questionnaire role.
        deleted_at: UTC time when the placement was detached, if any.
    """

    id: UUID
    questionnaire_id: UUID
    field_id: UUID
    sort_order: int
    is_enabled: bool
    is_required: bool
    role: str
    deleted_at: datetime | None


@dataclass(frozen=True, slots=True)
class ExportReferences:
    """Current best and worst day references.

    Attributes:
        best_day_id: Identifier of the current best day, if set.
        worst_day_id: Identifier of the current worst day, if set.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
    """

    best_day_id: UUID | None
    worst_day_id: UUID | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExportReference:
    """One recorded change of a best or worst day.

    Attributes:
        id: Identifier of this record.
        day_id: Identifier of the referenced day.
        type: Type or role of the record.
        previous_reference_day_id: Identifier of the previous reference day, if set.
        created_at: UTC creation time.
    """

    id: UUID
    day_id: UUID
    type: str
    previous_reference_day_id: UUID | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ExportAnswer:
    """A stored answer and the semantic version that defines it.

    Attributes:
        id: Identifier of this record.
        field_id: Identifier of the associated field.
        field_version_id: Identifier of the semantic version used by the response.
        value: Stored answer value.
        normalized_value: Stored normalized numeric value, if available.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
    """

    id: UUID
    field_id: UUID
    field_version_id: UUID
    value: int | str
    normalized_value: (
        Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
        | None
    )
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExportProgress:
    """A stored questionnaire step, including an explicit skip.

    Attributes:
        id: Identifier of this record.
        field_id: Identifier of the associated field.
        field_version_id: Identifier of the semantic version used by the response.
        skipped: Whether the user explicitly skipped the step.
    """

    id: UUID
    field_id: UUID
    field_version_id: UUID
    skipped: bool


@dataclass(frozen=True, slots=True)
class ExportEntry:
    """Common persisted details and responses for a day or event.

    Attributes:
        id: Identifier of this record.
        status: Current state of the day or event.
        completed_at: UTC completion time, if completed.
        created_at: UTC creation time.
        updated_at: UTC time of the last update.
        answers: Stored or readable answers, depending on the format.
        progress: Stored questionnaire steps and explicit skips.
    """

    id: UUID
    status: str
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    answers: tuple[ExportAnswer, ...]
    progress: tuple[ExportProgress, ...]

    def version_ids(self) -> set[UUID]:
        """Collect semantic versions referenced by this entry.

        Returns:
            Identifiers referenced by answers and progress.
        """
        return {a.field_version_id for a in self.answers} | {
            p.field_version_id for p in self.progress
        }


@dataclass(frozen=True, slots=True)
class ExportDay(ExportEntry):
    """An exported diary entry for one calendar date.

    Attributes:
        date: Local calendar date.
    """

    date: date


@dataclass(frozen=True, slots=True)
class ExportEvent(ExportEntry):
    """An exported event at an instant in its recorded timezone.

    Attributes:
        occurred_at: UTC instant at which the event occurred.
        occurred_timezone: IANA timezone recorded for the event.
    """

    occurred_at: datetime
    occurred_timezone: str


@dataclass(frozen=True, slots=True)
class ExportData:
    """Owner-scoped snapshot used to build both export formats.

    Attributes:
        profile: Owner settings without the Telegram identifier.
        fields: Field definitions included in the export.
        field_versions: Semantic versions needed to interpret answers.
        days: Day entries included in the snapshot.
        events: Events included in the snapshot.
        questionnaire_fields: Field placements in questionnaires.
        questionnaires: Day and event questionnaires.
        notifications: Reminder settings, or None when unavailable.
        references: Current reference days and their history.
        reference_history: Recorded changes of reference days.
    """

    profile: ExportProfile
    fields: tuple[ExportField, ...]
    field_versions: tuple[FieldVersion, ...]
    days: tuple[ExportDay, ...]
    events: tuple[ExportEvent, ...]
    questionnaire_fields: tuple[ExportPlacement, ...] = ()
    questionnaires: tuple[ExportQuestionnaire, ...] = ()
    notifications: ExportNotifications | None = None
    references: ExportReferences | None = None
    reference_history: tuple[ExportReference, ...] = ()


@dataclass(frozen=True, slots=True)
class ExportResult:
    """Encoded export and counts shown alongside the file.

    Attributes:
        content: UTF-8 JSON bytes.
        completed_days: Number of completed days in the export.
        draft_days: Number of draft days in the export.
        events: Number of active events in the export.
    """

    content: bytes
    completed_days: int
    draft_days: int
    events: int
