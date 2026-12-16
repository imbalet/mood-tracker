from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from typing import ClassVar, override
from uuid import UUID

from aiogram.types import InlineKeyboardMarkup, InputRichMessage

from mood_tracker.application.contracts.questionnaires import (
    QuestionnaireFieldItem,
)
from mood_tracker.domain.entities import (
    Event,
    Field,
    OrdinalConfig,
    ScaleConfig,
    TextConfig,
)
from mood_tracker.domain.enums import EventStatus
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.presentation.callbacks.day import (
    ReturnDayContextCallback,
)
from mood_tracker.presentation.callbacks.events import (
    EventAction,
    EventCallback,
    EventTimeCallback,
    EventValueCallback,
    SkipEventFieldCallback,
)
from mood_tracker.presentation.callbacks.navigation import (
    MenuCallback,
    MenuSection,
)
from mood_tracker.presentation.constants.text import TEXTS, TextKey
from mood_tracker.presentation.screens.screen import Screen, ScreenContent


@dataclass
class ChooseEventCompleteScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.HOW_TO_CREATE_EVENT
    date: date

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        return (
            self._kbuilder.row(
                (
                    TextKey.FILL_QUESTIONNAIRE,
                    EventCallback(
                        action=EventAction.START, day=self.date.strftime("%Y%m%d")
                    ),
                )
            )
            .row((TextKey.QUICK_TEXT, EventCallback(action=EventAction.QUICK_TEXT)))
            .as_markup()
        )


@dataclass
class SendTextScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.SEND_EVENT_TEXT


@dataclass
class ChangeTimeScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.SEND_NEW_TIME


@dataclass
class SetTimeScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.SEND_NEW_TIME


@dataclass
class InvalidTimeScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.INVALID_TIME_FORMAT


@dataclass
class NonEmptyTextRequiredScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.EMPTY_TEXT_ENTERED


@dataclass
class EventEmptyScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.EVENT_NOT_CREATED


@dataclass
class PromptTextScreen(Screen):
    item: QuestionnaireFieldItem
    event_id: UUID

    @override
    def _text(self) -> ScreenContent:
        return (
            f"<b>{escape(self.item.field.name)}</b>\n"
            f"{TEXTS[TextKey.SEND_EVENT_TEXT_FIELD]}"
        )

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        if self.item.field.default is not None:
            self._kbuilder.row(
                (
                    TextKey.SKIP,
                    SkipEventFieldCallback(
                        event_id=self.event_id, field_id=self.item.field.id
                    ),
                )
            )
            return self._kbuilder.as_markup()
        return None


@dataclass
class PromptValueScreen(Screen):
    item: QuestionnaireFieldItem
    event_id: UUID

    @override
    def _text(self) -> ScreenContent:
        return (
            f"<b>{escape(self.item.field.name)}</b>\n"
            f"{TEXTS[TextKey.CHOOSE_EVENT_VALUE_FIELD]}"
        )

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        config = self.item.field.current_version.config
        if isinstance(config, ScaleConfig):
            choices = (
                (value, str(value))
                for value in range(config.minimum, config.maximum + 1)
            )
        elif isinstance(config, OrdinalConfig):
            choices = ((option.value, option.label) for option in config.options)
        else:
            raise TypeError(f"Unsupported event choice config: {type(config).__name__}")
        for value, label in choices:
            self._kbuilder.row(
                (
                    label,
                    EventValueCallback(
                        event_id=self.event_id, field_id=self.item.field.id, value=value
                    ),
                )
            )

        if self.item.field.default is not None:
            self._kbuilder.row(
                (
                    TextKey.SKIP,
                    SkipEventFieldCallback(
                        event_id=self.event_id, field_id=self.item.field.id
                    ),
                )
            )
        return self._kbuilder.as_markup()


@dataclass
class DeleteEventConfirmScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.DELETE_EVENT_CONFIRMATION
    event_id: UUID

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        return self._kbuilder.row(
            (
                TextKey.DELETE,
                EventCallback(
                    action=EventAction.CONFIRM_DELETE, event_id=self.event_id
                ),
            )
        ).as_markup()


@dataclass
class AskTimeScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.WHEN_EVENT_OCCURRED
    allow_now: bool
    day_date: date

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        if self.allow_now:
            self._kbuilder.row(
                (
                    TextKey.EVENT_NOW_TIME,
                    EventTimeCallback(day=self.day_date.strftime("%Y%m%d"), now=True),
                )
            )
        self._kbuilder.row(
            (
                TextKey.EVENT_SET_TIME,
                EventTimeCallback(day=self.day_date.strftime("%Y%m%d"), now=False),
            )
        )
        return self._kbuilder.as_markup()


@dataclass
class EventScreen(Screen):
    local_occurred_at: datetime
    event: Event
    items: tuple[QuestionnaireFieldItem, ...]
    timezone: UserTimezone
    return_day: str | None = None

    @override
    def _text(self) -> ScreenContent:
        lines = [
            "<b>Событие</b>",
            (
                f"{self.local_occurred_at:%d.%m.%Y %H:%M}"
                + (
                    f" ({self.event.occurred_timezone.name})"
                    if self.event.occurred_timezone != self.timezone
                    else ""
                )
            ),
            f"Статус: {'черновик' if self.event.status is EventStatus.DRAFT else 'завершено'}",  # noqa: E501
        ]
        for item in self.items:
            value = self.event.response.answers.get(item.field.id)
            progress = self.event.response.progress.get(item.field.id)
            if value is not None:
                rendered = self._render_value(
                    item.field, value.value, value.field_version_id
                )
                lines.append(f"<b>{escape(item.field.name)}</b>: {rendered}")
            elif progress is not None and progress.skipped:
                lines.append(f"<b>{escape(item.field.name)}</b>: пропущено")
        text = "\n".join(lines)
        if len(text) > 3500:
            return InputRichMessage(html=f"<p>{text}</p>")
        return text

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        if self.event.status is EventStatus.DRAFT:
            self._kbuilder.row(
                (
                    TextKey.EVENT_CONTINUE,
                    EventCallback(action=EventAction.CONTINUE, event_id=self.event.id),
                )
            )
        self._kbuilder.row(
            (
                TextKey.EVENT_CHANGE_TIME,
                EventCallback(action=EventAction.CHANGE_TIME, event_id=self.event.id),
            ),
            (
                TextKey.DELETE,
                EventCallback(action=EventAction.DELETE, event_id=self.event.id),
            ),
        )
        if self.return_day:
            self._kbuilder.row(
                (
                    TextKey.EVENT_RETURN_TO_DAY,
                    ReturnDayContextCallback(day=self.return_day),
                )
            )
        else:
            self._kbuilder.row(
                (TextKey.BACK_TO_MENU, MenuCallback(section=MenuSection.HOME))
            )
        return self._kbuilder.as_markup()

    @staticmethod
    def _render_value(field: Field, value: int | str, version_id: UUID) -> str:
        version = field.get_version(version_id)
        if version is None:
            return escape(str(value))
        config = version.config
        if isinstance(config, OrdinalConfig) and isinstance(value, int):
            return next(
                (
                    escape(option.label)
                    for option in config.options
                    if option.value == value
                ),
                escape(str(value)),
            )
        if isinstance(config, ScaleConfig):
            return f"{value}/{config.maximum}"
        if isinstance(config, TextConfig):
            return f"<code>{escape(str(value))}</code>"
        return escape(str(value))
