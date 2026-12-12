"""Presentation-wide dependency injection and callback guards."""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any, cast, override

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, InaccessibleMessage, TelegramObject, Update

from mood_tracker.application.ports import Clock
from mood_tracker.presentation.rendering.calendar import MonthCalendarImageService
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import PresentationData
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.sender import Sender
from mood_tracker.presentation.utils.update_message import update_main_message


class ApplicationMiddleware(BaseMiddleware):
    """Inject the authenticated Telegram ID and use-case factory into handlers."""

    def __init__(
        self,
        services: ApplicationServices,
        sender: Sender,
        calendar_images: MonthCalendarImageService,
        clock: Clock,
    ) -> None:
        self._services = services
        self._sender = sender
        self._clock = clock
        self._calendar_images = calendar_images

    @override
    async def __call__[ResultT](
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[ResultT]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> ResultT | None:
        if not isinstance(event, Update):
            return None
        if event.message is not None and event.message.from_user is not None:
            if event.message.chat.type != ChatType.PRIVATE:
                return None
            telegram_id = event.message.from_user.id
        elif event.callback_query is not None:
            message = event.callback_query.message
            if (
                message is None
                or isinstance(message, InaccessibleMessage)
                or message.chat.type != ChatType.PRIVATE
            ):
                await event.callback_query.answer()
                return None
            telegram_id = event.callback_query.from_user.id
        else:
            return None
        data["telegram_id"] = telegram_id
        data["services"] = self._services
        data["clock"] = self._clock
        data["calendar_images"] = self._calendar_images
        presentation_data = PresentationData(data["state"])
        data["presentation_data"] = presentation_data
        data["update_main_message"] = partial(
            update_main_message,
            self._sender,
            presentation_data,
            event,
            # TODO: check
        )
        return await handler(event, data)


class CallbackMessageMiddleware(BaseMiddleware):
    """Reject callbacks whose source message is no longer accessible."""

    @override
    async def __call__[ResultT](
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[ResultT]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> ResultT | None:
        if not isinstance(event, CallbackQuery):
            return await handler(event, data)
        await event.answer()
        if event.message is None or isinstance(event.message, InaccessibleMessage):
            await event.answer("Сообщение недоступно.", show_alert=True)
            return None
        return await handler(cast(CallbackQueryWithMessage, event), data)
