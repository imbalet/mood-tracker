from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, call, patch
from uuid import uuid7

import pytest
from aiogram.types import (
    CallbackQuery,
    Chat,
    InaccessibleMessage,
    Message,
    Update,
    User,
)

from mood_tracker.presentation.callbacks.fields import FieldAction, FieldCallback
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.handlers.fields.display import toggle_calendar
from mood_tracker.presentation.middleware import (
    ApplicationMiddleware,
    CallbackMessageMiddleware,
)


def _update(chat_type: str, *, callback: bool = False) -> Update:
    user = User(id=123, is_bot=False, first_name="Test")
    chat = Chat(id=123, type=chat_type)
    message = Message(message_id=1, date=datetime.now(UTC), chat=chat, from_user=user)
    if callback:
        query = CallbackQuery(
            id="q", from_user=user, chat_instance="c", message=message
        )
        return Update(update_id=1, callback_query=query)
    return Update(update_id=1, message=message)


@pytest.mark.parametrize("callback", [False, True])
async def test_private_chat_reaches_handler(callback: bool) -> None:
    clock = Mock()
    middleware = ApplicationMiddleware(Mock(), Mock(), Mock(), clock)
    handler = AsyncMock(return_value="handled")
    data = {"state": Mock()}

    result = await middleware(handler, _update("private", callback=callback), data)

    assert result == "handled"
    assert data["telegram_id"] == 123
    assert data["clock"] is clock
    clock.now.assert_not_called()
    handler.assert_awaited_once()


@pytest.mark.parametrize("callback", [False, True])
@pytest.mark.parametrize("chat_type", ["group", "supergroup", "channel"])
async def test_non_private_chat_does_not_reach_handler(
    callback: bool, chat_type: str
) -> None:
    middleware = ApplicationMiddleware(Mock(), Mock(), Mock(), Mock())
    handler = AsyncMock()
    with patch.object(CallbackQuery, "answer", new_callable=AsyncMock) as answer:
        await middleware(handler, _update(chat_type, callback=callback), {})
    handler.assert_not_awaited()
    assert answer.await_count == int(callback)


@pytest.mark.parametrize("inaccessible", [False, True])
async def test_callback_without_accessible_message_is_rejected(
    inaccessible: bool,
) -> None:
    user = User(id=123, is_bot=False, first_name="Test")
    message = (
        InaccessibleMessage(message_id=1, date=0, chat=Chat(id=123, type="private"))
        if inaccessible
        else None
    )
    query = CallbackQuery(id="q", from_user=user, chat_instance="c", message=message)
    handler = AsyncMock()
    with patch.object(CallbackQuery, "answer", new_callable=AsyncMock) as answer:
        await ApplicationMiddleware(Mock(), Mock(), Mock(), Mock())(
            handler, Update(update_id=1, callback_query=query), {}
        )
    handler.assert_not_awaited()
    answer.assert_awaited_once()


async def test_unavailable_field_alert_follows_middleware_acknowledgement() -> None:
    update = _update("private", callback=True)
    query = update.callback_query
    assert query is not None

    async def handler(event, data):
        await toggle_calendar(
            event,
            FieldCallback(action=FieldAction.TOGGLE_CALENDAR, field_id=uuid7()),
            Mock(),
            Mock(),
            123,
            Mock(),
            AsyncMock(),
        )

    with (
        patch.object(CallbackQuery, "answer", new_callable=AsyncMock) as answer,
        patch(
            "mood_tracker.presentation.handlers.fields.display.get_user_profile",
            AsyncMock(return_value=None),
        ),
    ):
        await CallbackMessageMiddleware()(handler, query, {})
    assert answer.await_args_list == [
        call(),
        call(TEXTS[TextKey.FIELD_UNAVAILABLE], show_alert=True),
    ]


async def test_callback_middleware_rejects_inaccessible_message() -> None:
    user = User(id=123, is_bot=False, first_name="Test")
    message = InaccessibleMessage(
        message_id=1, date=0, chat=Chat(id=123, type="private")
    )
    query = CallbackQuery(id="q", from_user=user, chat_instance="c", message=message)
    handler = AsyncMock()
    with patch.object(CallbackQuery, "answer", new_callable=AsyncMock) as answer:
        await CallbackMessageMiddleware()(handler, query, {})
    handler.assert_not_awaited()
    assert answer.await_args_list == [
        call(),
        call("Сообщение недоступно.", show_alert=True),
    ]
