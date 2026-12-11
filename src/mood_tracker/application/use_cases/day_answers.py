"""Write use cases for values and explicit skips in a diary day."""

from mood_tracker.application.contracts.diary import (
    ClearDayText,
    CompleteDay,
    ReferenceReview,
    SaveDayValue,
    SkipDayText,
)
from mood_tracker.application.ports import Clock, IdGenerator, UnitOfWork
from mood_tracker.application.use_cases._day_workflow import (
    load_day_for_edit,
    persist_day,
)
from mood_tracker.application.use_cases._loaders import (
    list_questionnaire_fields,
    require_questionnaire,
    require_user,
)
from mood_tracker.application.use_cases._reference_workflow import ReferenceWorkflow
from mood_tracker.application.use_cases._transactions import execute_write
from mood_tracker.domain.enums import (
    DayStatus,
    FieldType,
    QuestionnaireFieldRole,
    QuestionnaireKind,
)
from mood_tracker.domain.errors import IncompleteDay, InvalidFieldValue


class SaveDayValueUseCase:
    """Save an answer, advance the draft and surface reference decisions."""

    def __init__(
        self, uow: UnitOfWork, clock: Clock, id_generator: IdGenerator
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._id_generator = id_generator

    async def execute(self, command: SaveDayValue) -> ReferenceReview | None:
        """Save the value and return a reference review only when it is needed."""

        async def operation() -> ReferenceReview | None:
            field, day, is_new = await load_day_for_edit(
                self._uow,
                self._id_generator,
                command.user_id,
                command.day_date,
                command.field_id,
            )
            day.save_value(field.current_version, command.value)
            await persist_day(self._uow, day, is_new)
            questionnaire = await require_questionnaire(
                self._uow, command.user_id, QuestionnaireKind.DAY
            )
            placement = questionnaire.fields.get(field.id)
            if (
                placement is None
                or placement.role is not QuestionnaireFieldRole.DAY_STATE
            ):
                return None
            update = await ReferenceWorkflow(
                self._uow, self._clock, self._id_generator
            ).on_state_saved(command.user_id, day, field)
            if update.changed and update.reference_days is not None:
                await self._uow.reference_days.save(update.reference_days)
            return update.review

        return await execute_write(self._uow, operation)


class SkipDayTextUseCase:
    """Persist an explicit Text skip and advance the draft."""

    def __init__(
        self, uow: UnitOfWork, clock: Clock, id_generator: IdGenerator
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._id_generator = id_generator

    async def execute(self, command: SkipDayText) -> None:
        """Create or update a day after a deliberate Text skip."""

        async def operation() -> None:
            field, day, is_new = await load_day_for_edit(
                self._uow,
                self._id_generator,
                command.user_id,
                command.day_date,
                command.field_id,
            )
            if field.default is None or field.id in day.response.answers:
                raise InvalidFieldValue("Field cannot be skipped")
            day.response.skip(field.current_version)
            await persist_day(self._uow, day, is_new)

        await execute_write(self._uow, operation)


class CompleteDayUseCase:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow, self._clock = uow, clock

    async def execute(self, command: CompleteDay) -> None:
        async def operation() -> None:
            await self._uow.users.lock(command.user_id)
            await require_user(self._uow, command.user_id)
            day = await self._uow.days.get_by_date(command.user_id, command.day_date)
            if day is None:
                raise IncompleteDay("Day has no answers")
            if day.status is DayStatus.COMPLETE:
                return
            questionnaire = await require_questionnaire(
                self._uow, command.user_id, QuestionnaireKind.DAY
            )
            items = await list_questionnaire_fields(
                self._uow, command.user_id, questionnaire
            )
            enabled = [item for item in items if item.placement.is_enabled]
            missing = [
                item.field.name
                for item in enabled
                if item.field.default is None
                and item.field.id not in day.response.answers
            ]
            if missing:
                raise IncompleteDay(", ".join(missing))
            for item in enabled:
                field = item.field
                if day.has_completed_step(field.id):
                    continue
                if field.default is None:
                    raise IncompleteDay("Required field is unfinished")
                if field.default.value is None:
                    day.response.skip(field.current_version)
                else:
                    day.save_value(field.current_version, field.default.value)
            day.complete((item.field.id for item in enabled), self._clock.now())
            await self._uow.days.save(day)

        await execute_write(self._uow, operation)


class ClearDayTextUseCase:
    def __init__(
        self, uow: UnitOfWork, clock: Clock, id_generator: IdGenerator
    ) -> None:
        self._uow, self._clock, self._id_generator = uow, clock, id_generator

    async def execute(self, command: ClearDayText) -> None:
        async def operation() -> None:
            field, day, is_new = await load_day_for_edit(
                self._uow,
                self._id_generator,
                command.user_id,
                command.day_date,
                command.field_id,
            )
            if (
                is_new
                or field.default is None
                or field.current_version.type is not FieldType.TEXT
            ):
                raise InvalidFieldValue("Text answer cannot be cleared")
            day.response.answers.pop(field.id, None)
            day.response.progress.pop(field.id, None)
            await self._uow.days.save(day)

        await execute_write(self._uow, operation)
