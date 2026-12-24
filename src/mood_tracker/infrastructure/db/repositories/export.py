"""PostgreSQL adapter for consistent owner-scoped export snapshots."""

from collections import defaultdict
from typing import override
from uuid import UUID

from sqlalchemy import ARRAY, Uuid, any_, literal, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mood_tracker.application.contracts import export as dto
from mood_tracker.application.errors import UserNotFound
from mood_tracker.application.ports import ExportRepository
from mood_tracker.domain.entities import FieldDefault, FieldVersion
from mood_tracker.domain.value_objects import DateRange
from mood_tracker.infrastructure.db.models import (
    DayFieldProgressOrm,
    DayOrm,
    DayReferenceOrm,
    DayValueOrm,
    EventFieldProgressOrm,
    EventOrm,
    EventValueOrm,
    FieldOrm,
    FieldVersionOrm,
    NotificationSettingsOrm,
    QuestionnaireFieldOrm,
    QuestionnaireOrm,
    ReferenceStateOrm,
    UserOrm,
)
from mood_tracker.infrastructure.db.repositories._event_dates import (
    event_window,
    local_date,
)
from mood_tracker.infrastructure.db.repositories._mapping import (
    display_from_json,
    version_from_orm,
)


class SqlAlchemyExportRepository(ExportRepository):
    """Read a consistent, owner-scoped PostgreSQL snapshot."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        """Initialize the snapshot repository.

        Args:
            factory: Factory for isolated database sessions.
        """
        self._factory = factory

    @override
    async def read(self, user_id: UUID, period: DateRange | None) -> dto.ExportData:
        """Read a consistent snapshot for one owner.

        Args:
            user_id: Identifier of the owner whose data is requested.
            period: Inclusive date range, or None for all history.

        Returns:
            The requested owner-scoped snapshot.

        Raises:
            UserNotFound: If the owner no longer exists.
        """
        async with self._factory() as session:
            await session.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            )
            u = await session.get(UserOrm, user_id)
            if u is None:
                raise UserNotFound
            profile = dto.ExportProfile(
                u.timezone,
                u.sequential_day,
                tuple(UUID(i) for i in u.day_question_order),
                u.created_at,
                u.updated_at,
            )
            days = await _days(session, user_id, period)
            events = await _events(session, user_id, period)
            used = (
                {vid for entry in (*days, *events) for vid in entry.version_ids()}
                if period
                else None
            )
            fields, versions = await _fields(session, user_id, used)
            forms, links = await _forms(session, user_id)
            if period:
                return dto.ExportData(profile, fields, versions, days, events, links)
            n = await session.get(NotificationSettingsOrm, user_id)
            refs, history = await _references(session, user_id)
            return dto.ExportData(
                profile,
                fields,
                versions,
                days,
                events,
                links,
                forms,
                dto.ExportNotifications(
                    n.is_enabled,
                    n.reminder_time,
                    n.repeat_interval,
                    n.max_reminders_per_day,
                    n.created_at,
                    n.updated_at,
                )
                if n
                else None,
                refs,
                history,
            )


async def _fields(
    session: AsyncSession, owner: UUID, used: set[UUID] | None
) -> tuple[tuple[dto.ExportField, ...], tuple[FieldVersion, ...]]:
    """Load the owner fields and relevant semantic versions."""
    query = (
        select(FieldVersionOrm)
        .join(FieldOrm, FieldOrm.id == FieldVersionOrm.field_id)
        .where(FieldOrm.user_id == owner)
    )
    fields = select(FieldOrm).where(FieldOrm.user_id == owner)
    if used is not None:
        query = query.where(
            FieldVersionOrm.id == any_(literal(list(used), ARRAY(Uuid())))
        )
        fields = fields.where(
            FieldOrm.id.in_(query.with_only_columns(FieldVersionOrm.field_id))
        )
    versions = await session.scalars(
        query.order_by(FieldVersionOrm.created_at, FieldVersionOrm.id)
    )
    rows = await session.scalars(fields.order_by(FieldOrm.created_at, FieldOrm.id))
    return tuple(
        dto.ExportField(
            f.id,
            f.name,
            f.current_version_id,
            display_from_json(f.display_config),
            FieldDefault(f.default_config["value"]) if f.default_config else None,
            f.created_at,
            f.updated_at,
        )
        for f in rows
    ), tuple(map(version_from_orm, versions))


async def _forms(
    session: AsyncSession, owner: UUID
) -> tuple[tuple[dto.ExportQuestionnaire, ...], tuple[dto.ExportPlacement, ...]]:
    """Load the owner questionnaires and field placements."""
    forms = await session.scalars(
        select(QuestionnaireOrm)
        .where(QuestionnaireOrm.user_id == owner)
        .order_by(QuestionnaireOrm.kind)
    )
    links = await session.scalars(
        select(QuestionnaireFieldOrm)
        .join(QuestionnaireOrm)
        .where(QuestionnaireOrm.user_id == owner)
        .order_by(QuestionnaireOrm.kind, QuestionnaireFieldOrm.sort_order)
    )
    return tuple(
        dto.ExportQuestionnaire(q.id, q.kind, q.created_at, q.updated_at) for q in forms
    ), tuple(
        dto.ExportPlacement(
            link.id,
            link.questionnaire_id,
            link.field_id,
            link.sort_order,
            link.is_enabled,
            link.is_required,
            link.role,
            link.deleted_at,
        )
        for link in links
    )


async def _references(
    session: AsyncSession, owner: UUID
) -> tuple[dto.ExportReferences | None, tuple[dto.ExportReference, ...]]:
    """Load current reference days and their history."""
    r = await session.get(ReferenceStateOrm, owner)
    history = await session.scalars(
        select(DayReferenceOrm)
        .where(DayReferenceOrm.user_id == owner)
        .order_by(DayReferenceOrm.created_at, DayReferenceOrm.id)
    )
    return dto.ExportReferences(
        r.best_day_id, r.worst_day_id, r.created_at, r.updated_at
    ) if r else None, tuple(
        dto.ExportReference(
            h.id, h.day_id, h.type, h.previous_reference_day_id, h.created_at
        )
        for h in history
    )


async def _days(
    session: AsyncSession, owner: UUID, period: DateRange | None
) -> tuple[dto.ExportDay, ...]:
    """Load owner days with their answers and progress."""
    query = select(DayOrm).where(DayOrm.user_id == owner)
    if period:
        query = query.where(DayOrm.date.between(period.date_from, period.date_to))
    rows = list(await session.scalars(query.order_by(DayOrm.date)))
    if not rows:
        return ()
    ids = any_(literal([row.id for row in rows], ARRAY(Uuid())))
    answers: dict[UUID, list[dto.ExportAnswer]] = defaultdict(list)
    progress: dict[UUID, list[dto.ExportProgress]] = defaultdict(list)
    for value in await session.scalars(
        select(DayValueOrm)
        .where(DayValueOrm.day_id == ids)
        .order_by(DayValueOrm.field_id)
    ):
        answers[value.day_id].append(_answer(value))
    for step in await session.scalars(
        select(DayFieldProgressOrm)
        .where(DayFieldProgressOrm.day_id == ids)
        .order_by(DayFieldProgressOrm.field_id)
    ):
        progress[step.day_id].append(_progress(step))
    return tuple(
        dto.ExportDay(
            r.id,
            r.status,
            r.completed_at,
            r.created_at,
            r.updated_at,
            tuple(answers[r.id]),
            tuple(progress[r.id]),
            r.date,
        )
        for r in rows
    )


async def _events(
    session: AsyncSession, owner: UUID, period: DateRange | None
) -> tuple[dto.ExportEvent, ...]:
    """Load active owner events with their answers and progress."""
    query = select(EventOrm).where(
        EventOrm.user_id == owner, EventOrm.deleted_at.is_(None)
    )
    if period:
        query = query.where(*event_window(period.date_from, period.date_to))
    rows = [
        r
        for r in await session.scalars(
            query.order_by(EventOrm.occurred_at, EventOrm.id)
        )
        if not period or period.contains(local_date(r.occurred_at, r.occurred_timezone))
    ]
    if not rows:
        return ()
    ids = any_(literal([row.id for row in rows], ARRAY(Uuid())))
    answers: dict[UUID, list[dto.ExportAnswer]] = defaultdict(list)
    progress: dict[UUID, list[dto.ExportProgress]] = defaultdict(list)
    for value in await session.scalars(
        select(EventValueOrm)
        .where(EventValueOrm.event_id == ids)
        .order_by(EventValueOrm.field_id)
    ):
        answers[value.event_id].append(_answer(value))
    for step in await session.scalars(
        select(EventFieldProgressOrm)
        .where(EventFieldProgressOrm.event_id == ids)
        .order_by(EventFieldProgressOrm.field_id)
    ):
        progress[step.event_id].append(_progress(step))
    return tuple(
        dto.ExportEvent(
            r.id,
            r.status,
            r.completed_at,
            r.created_at,
            r.updated_at,
            tuple(answers[r.id]),
            tuple(progress[r.id]),
            r.occurred_at,
            r.occurred_timezone,
        )
        for r in rows
    )


def _answer(row: DayValueOrm | EventValueOrm) -> dto.ExportAnswer:
    """Map a stored answer to its export representation."""
    return dto.ExportAnswer(
        row.id,
        row.field_id,
        row.field_version_id,
        row.value["value"],
        row.normalized_value,
        row.created_at,
        row.updated_at,
    )


def _progress(row: DayFieldProgressOrm | EventFieldProgressOrm) -> dto.ExportProgress:
    """Map stored question progress to its export representation."""
    return dto.ExportProgress(row.id, row.field_id, row.field_version_id, row.skipped)
