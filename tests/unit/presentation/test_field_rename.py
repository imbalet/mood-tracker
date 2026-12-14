from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid7

from mood_tracker.application.contracts.questionnaires import RenameField
from mood_tracker.application.errors import FieldNotFound
from mood_tracker.presentation.handlers.fields.rename import save_renamed_field
from mood_tracker.presentation.screens.fields_cards import FieldCardScreen
from mood_tracker.presentation.screens.fields_input import InvalidateScreen
from mood_tracker.presentation.state import InvalidPresentationData, RenameFieldData


async def test_rename_saves_owned_field_and_shows_card(user_factory, field_factory):
    user = user_factory.build()
    field = field_factory.text(user_id=user.id, name="Новое")
    state, data, update = AsyncMock(), AsyncMock(), AsyncMock()
    data.require.return_value = RenameFieldData(field.id)
    services = Mock()
    services.rename_field.return_value.execute = AsyncMock(return_value=field)
    with patch(
        "mood_tracker.presentation.handlers.fields.rename.get_user_profile",
        AsyncMock(return_value=user),
    ):
        await save_renamed_field(
            Mock(text=" Новое "), state, data, user.telegram_id, services, update
        )
    services.rename_field.return_value.execute.assert_awaited_once_with(
        RenameField(user.id, field.id, "Новое")
    )
    assert isinstance(update.await_args.args[0], FieldCardScreen)
    data.clear_flow.assert_awaited_once()


async def test_rename_rejects_foreign_field(user_factory):
    user = user_factory.build()
    state, data, update = AsyncMock(), AsyncMock(), AsyncMock()
    data.require.return_value = RenameFieldData(uuid7())
    services = Mock()
    services.rename_field.return_value.execute = AsyncMock(side_effect=FieldNotFound)
    with patch(
        "mood_tracker.presentation.handlers.fields.rename.get_user_profile",
        AsyncMock(return_value=user),
    ):
        await save_renamed_field(
            Mock(text="Имя"), state, data, user.telegram_id, services, update
        )
    assert isinstance(update.await_args.args[0], InvalidateScreen)
    data.clear_flow.assert_awaited_once()


async def test_rename_discards_invalid_form():
    state, data, update = AsyncMock(), AsyncMock(), AsyncMock()
    data.require.side_effect = InvalidPresentationData
    services = Mock()
    await save_renamed_field(Mock(text="Имя"), state, data, 123, services, update)
    assert isinstance(update.await_args.args[0], InvalidateScreen)
    state.set_state.assert_awaited_once_with(None)
    data.clear_flow.assert_awaited_once()
    services.rename_field.assert_not_called()
