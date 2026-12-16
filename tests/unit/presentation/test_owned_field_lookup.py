from copy import deepcopy
from unittest.mock import AsyncMock, Mock

from mood_tracker.application.contracts.questionnaires import (
    GetConfigurableField,
    SetFieldDefault,
)
from mood_tracker.domain.entities import FieldDefault, ScaleConfig
from mood_tracker.domain.enums import QuestionnaireKind
from mood_tracker.presentation.callbacks.fields import (
    FieldAction,
    FieldCallback,
)
from mood_tracker.presentation.handlers.fields.defaults import change_default
from mood_tracker.presentation.handlers.fields.display import save_emoji
from mood_tracker.presentation.handlers.fields.form import _finish_version_config
from mood_tracker.presentation.queries import get_owned_field
from mood_tracker.presentation.screens.fields_cards import FieldCardScreen
from mood_tracker.presentation.state import FieldDisplayData


async def test_event_only_field_is_available(user_factory, field_factory) -> None:
    profile = user_factory.build()
    field = field_factory.scale(user_id=profile.id)
    services = Mock()
    services.list_questionnaire_fields.return_value.execute = AsyncMock(return_value=())
    services.get_configurable_field.return_value.execute = AsyncMock(return_value=field)

    assert await get_owned_field(profile, field.id, services) is field
    services.get_configurable_field.return_value.execute.assert_awaited_once_with(
        GetConfigurableField(profile.id, field.id)
    )


async def test_event_only_version_change_reports_removed_default(
    user_factory, field_factory
) -> None:
    profile = user_factory.build()
    field = field_factory.scale(user_id=profile.id)
    field.set_default(FieldDefault(9))
    updated = deepcopy(field)
    updated.set_default(None)
    services = Mock()
    services.get_user_by_telegram_id.return_value.execute = AsyncMock(
        return_value=profile
    )
    services.get_configurable_field.return_value.execute = AsyncMock(return_value=field)
    services.add_field_version.return_value.execute = AsyncMock(return_value=updated)
    state, data, update = AsyncMock(), AsyncMock(), AsyncMock()
    await _finish_version_config(
        state, data, profile.telegram_id, services, update, field.id, ScaleConfig(0, 5)
    )
    screen = update.await_args.args[0]
    assert isinstance(screen, FieldCardScreen)
    assert (
        screen.notice
        == "Прежнее значение по умолчанию больше не подходит и было удалено."
    )


async def test_event_only_default_can_be_set(user_factory, field_factory) -> None:
    profile = user_factory.build()
    field = field_factory.scale(user_id=profile.id)
    services = Mock()
    services.get_user_by_telegram_id.return_value.execute = AsyncMock(
        return_value=profile
    )
    services.get_configurable_field.return_value.execute = AsyncMock(return_value=field)
    services.set_field_default.return_value.execute = AsyncMock(return_value=field)
    services.list_questionnaire_fields.return_value.execute = AsyncMock(return_value=())
    callback = FieldCallback(
        action=FieldAction.DEFAULT_SKIP, field_id=field.id, kind=QuestionnaireKind.EVENT
    )
    await change_default(
        AsyncMock(),
        callback,
        AsyncMock(),
        AsyncMock(),
        profile.telegram_id,
        services,
        AsyncMock(),
    )
    services.set_field_default.return_value.execute.assert_awaited_once_with(
        SetFieldDefault(profile.id, field.id, FieldDefault(None))
    )


async def test_event_only_emoji_can_be_saved(user_factory, field_factory) -> None:
    profile = user_factory.build()
    field = field_factory.scale(user_id=profile.id)
    services = Mock()
    services.get_user_by_telegram_id.return_value.execute = AsyncMock(
        return_value=profile
    )
    services.get_configurable_field.return_value.execute = AsyncMock(return_value=field)
    services.set_field_display.return_value.execute = AsyncMock(return_value=field)
    data = AsyncMock()
    data.require.return_value = FieldDisplayData(field.id)
    await save_emoji(
        Mock(text="🌙"), AsyncMock(), data, profile.telegram_id, services, AsyncMock()
    )
    command = services.set_field_display.return_value.execute.await_args.args[0]
    assert command.user_id == profile.id and command.field_id == field.id
    assert command.display_config.emoji == "🌙"
