"""Personal settings for the sequential daily questionnaire."""

from uuid import UUID

from mood_tracker.application.contracts.questionnaires import QuestionnaireFieldItem
from mood_tracker.application.ports import UnitOfWork
from mood_tracker.application.use_cases._loaders import (
    list_questionnaire_fields,
    require_questionnaire,
    require_user,
)
from mood_tracker.application.use_cases._transactions import execute_transaction
from mood_tracker.domain.entities import UserProfile
from mood_tracker.domain.enums import QuestionnaireKind


def ordered_questions(
    profile: UserProfile, items: tuple[QuestionnaireFieldItem, ...]
) -> tuple[QuestionnaireFieldItem, ...]:
    """Return placements in the user's independent question order."""
    rank = {
        field_id: index for index, field_id in enumerate(profile.day_question_order)
    }
    return tuple(
        sorted(
            items,
            key=lambda item: rank.get(
                item.field.id, len(rank) + item.placement.sort_order
            ),
        )
    )


class SetDayModeUseCase:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def execute(self, user_id: UUID, sequential: bool) -> None:
        async def operation() -> None:
            await self._uow.users.lock(user_id)
            user = await require_user(self._uow, user_id)
            user.sequential_day = sequential
            await self._uow.users.save(user)

        await execute_transaction(self._uow, operation)


class MoveDayQuestionUseCase:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def execute(self, user_id: UUID, field_id: UUID, direction: int) -> None:
        async def operation() -> None:
            await self._uow.users.lock(user_id)
            user = await require_user(self._uow, user_id)
            questionnaire = await require_questionnaire(
                self._uow, user_id, QuestionnaireKind.DAY
            )
            available = [p.field_id for p in questionnaire.ordered_fields()]
            order = [item for item in user.day_question_order if item in available]
            order.extend(item for item in available if item not in order)
            items = await list_questionnaire_fields(self._uow, user_id, questionnaire)
            eligible = {
                item.field.id
                for item in items
                if item.placement.is_enabled and item.field.default is None
            }
            visible = [item for item in order if item in eligible]
            if field_id not in visible or direction not in (-1, 1):
                return
            current = visible.index(field_id)
            target = current + direction
            if 0 <= target < len(visible):
                left, right = (
                    order.index(visible[current]),
                    order.index(visible[target]),
                )
                order[left], order[right] = order[right], order[left]
            user.day_question_order = order
            await self._uow.users.save(user)

        await execute_transaction(self._uow, operation)
