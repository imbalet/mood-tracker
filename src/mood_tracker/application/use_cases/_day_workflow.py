"""Shared write workflow for editable diary days."""

from datetime import date
from uuid import UUID

from mood_tracker.application.ports import IdGenerator, UnitOfWork
from mood_tracker.application.use_cases._loaders import (
    require_enabled_questionnaire_field,
)
from mood_tracker.domain.entities import Day, Field
from mood_tracker.domain.enums import QuestionnaireKind


async def load_day_for_edit(
    uow: UnitOfWork,
    id_generator: IdGenerator,
    user_id: UUID,
    day_date: date,
    field_id: UUID,
) -> tuple[Field, Day, bool]:
    """Load an enabled day field and its day, creating a draft when absent."""
    await uow.users.lock(user_id)
    _, field, _ = await require_enabled_questionnaire_field(
        uow, user_id, QuestionnaireKind.DAY, field_id
    )
    day = await uow.days.get_by_date(user_id, day_date)
    if day is not None:
        return field, day, False
    return field, Day(id_generator.new(), user_id, day_date), True


async def persist_day(uow: UnitOfWork, day: Day, is_new: bool) -> None:
    """Persist a new or existing day without completing it."""
    if is_new:
        await uow.days.add(day)
    else:
        await uow.days.save(day)
