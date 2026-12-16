from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid7

import pytest

from mood_tracker.application.contracts.diary import ReferenceReview
from mood_tracker.domain.enums import ReferenceType
from mood_tracker.presentation.callbacks.day import DayValueCallback
from mood_tracker.presentation.handlers.day_answers import save_value
from mood_tracker.presentation.screens.day import (
    ReferenceReviewScreen,
    ReferenceReviewView,
)


@pytest.mark.parametrize(
    ("reference_type", "expected"),
    [
        (ReferenceType.BEST, "Сегодня лучше твоего лучшего дня?"),
        (ReferenceType.WORST, "Сегодня хуже твоего худшего дня?"),
    ],
)
def test_reference_question(reference_type: ReferenceType, expected: str) -> None:
    screen = ReferenceReviewScreen(view=ReferenceReviewView(uuid7(), reference_type))

    assert screen.render().content == expected


@pytest.mark.parametrize(
    ("reference_type", "expected"),
    [
        (ReferenceType.BEST, "Сегодня лучше твоего лучшего дня?"),
        (ReferenceType.WORST, "Сегодня хуже твоего худшего дня?"),
    ],
)
async def test_saved_day_value_prompts_for_reference(reference_type, expected) -> None:
    profile = SimpleNamespace(id=uuid7())
    review = ReferenceReview(uuid7(), reference_type, None)
    services = Mock()
    services.save_day_value.return_value.execute = AsyncMock(return_value=review)
    state = SimpleNamespace(set_state=AsyncMock())
    presentation_data = SimpleNamespace(clear_flow=AsyncMock())
    update = AsyncMock()
    with patch(
        "mood_tracker.presentation.handlers.day_answers.get_day_context",
        AsyncMock(return_value=(profile, date(2025, 1, 2))),
    ):
        await save_value(
            Mock(),
            DayValueCallback(day="20250102", field_id=uuid7(), value=1),
            state,
            presentation_data,
            123,
            services,
            Mock(),
            update,
        )
    assert update.await_args.args[0].render().content == expected
    state.set_state.assert_awaited_once_with(None)
    presentation_data.clear_flow.assert_awaited_once()
