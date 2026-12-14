from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid7

from mood_tracker.domain.entities import ScaleConfig
from mood_tracker.domain.enums import FieldType, QuestionnaireKind
from mood_tracker.presentation.handlers.fields.form import save_scale_config
from mood_tracker.presentation.screens.fields_input import InputErrorScreen
from mood_tracker.presentation.state import (
    CreateFieldConfigData,
    FieldVersionData,
    InvalidPresentationData,
)


async def test_invalid_scale_keeps_input_flow_open():
    state, data, update = AsyncMock(), AsyncMock(), AsyncMock()
    await save_scale_config(Mock(text="5 1"), state, data, 1, Mock(), update)
    assert isinstance(update.await_args.args[0], InputErrorScreen)
    state.set_state.assert_not_awaited()
    data.require.assert_not_awaited()


async def test_scale_creation_preserves_questionnaire():
    state, data, update = AsyncMock(), AsyncMock(), AsyncMock()
    data.require.return_value = CreateFieldConfigData(
        FieldType.SCALE, "Сон", QuestionnaireKind.EVENT
    )
    with patch(
        "mood_tracker.presentation.handlers.fields.form._finish_created_config",
        new_callable=AsyncMock,
    ) as finish:
        await save_scale_config(Mock(text="0 10"), state, data, 1, Mock(), update)
    assert finish.await_args.args[-3:] == (
        "Сон",
        ScaleConfig(0, 10),
        QuestionnaireKind.EVENT,
    )


async def test_scale_version_uses_existing_field():
    field_id = uuid7()
    state, data, update = AsyncMock(), AsyncMock(), AsyncMock()
    data.require.side_effect = [InvalidPresentationData(), FieldVersionData(field_id)]
    with patch(
        "mood_tracker.presentation.handlers.fields.form._finish_version_config",
        new_callable=AsyncMock,
    ) as finish:
        await save_scale_config(Mock(text="0 10"), state, data, 1, Mock(), update)
    assert finish.await_args.args[-2:] == (field_id, ScaleConfig(0, 10))
