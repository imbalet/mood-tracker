from datetime import datetime
from unittest.mock import AsyncMock, patch

from aiogram.types import CallbackQuery, Chat, Message, Update, User

from mood_tracker.presentation.screens.menu import MainMenuScreen
from mood_tracker.presentation.utils.sender import Sender
from mood_tracker.presentation.utils.update_message import update_main_message


async def test_update_main_message_renders_screen_before_sending(mocker) -> None:
    sender = mocker.create_autospec(Sender, instance=True)
    sender.answer = AsyncMock(return_value=None)
    presentation_data = mocker.Mock()
    presentation_data.main_message_id = AsyncMock(return_value=None)
    event = Message(
        message_id=1,
        date=datetime.now(),
        chat=Chat(id=123, type="private"),
        from_user=User(id=123, is_bot=False, first_name="Test"),
        text="/test",
    )

    await update_main_message(
        sender,
        presentation_data,
        Update(update_id=1, message=event),
        MainMenuScreen(),
        create_new=True,
    )

    sender.answer.assert_awaited_once()


async def test_callback_screen_update_acknowledges_and_edits(mocker) -> None:
    sender = mocker.create_autospec(Sender, instance=True)
    sender.edit_by_id = AsyncMock(return_value=True)
    presentation_data = mocker.Mock()
    presentation_data.main_message_id = AsyncMock(return_value=1)
    presentation_data.set_main_message_id = AsyncMock()
    user = User(id=123, is_bot=False, first_name="Test")
    message = Message(
        message_id=1,
        date=datetime.now(),
        chat=Chat(id=123, type="private"),
        from_user=user,
    )
    query = CallbackQuery(id="q", from_user=user, chat_instance="c", message=message)
    with patch.object(CallbackQuery, "answer", new_callable=AsyncMock) as answer:
        await update_main_message(
            sender,
            presentation_data,
            Update(update_id=1, callback_query=query),
            "content",
        )
    answer.assert_awaited_once_with()
    sender.edit_by_id.assert_awaited_once_with(123, 1, "content", None)
