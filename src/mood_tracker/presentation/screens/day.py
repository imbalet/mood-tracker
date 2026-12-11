from dataclasses import dataclass
from enum import StrEnum
from html import escape
from typing import ClassVar, override
from uuid import UUID
from zoneinfo import ZoneInfo

from aiogram.types import InlineKeyboardMarkup, InputRichMessage

from mood_tracker.application.contracts.diary import DayForm, ReferenceReview
from mood_tracker.application.contracts.questionnaires import QuestionnaireFieldItem
from mood_tracker.domain.entities import (
    Event,
    Field,
    OrdinalConfig,
    ScaleConfig,
    TextConfig,
)
from mood_tracker.domain.enums import DayStatus, QuestionnaireFieldRole, ReferenceType
from mood_tracker.presentation.callbacks.callbacks import (
    ClearDayTextCallback,
    CompleteDayCallback,
    DayValueCallback,
    EditDayValueCallback,
    EventAction,
    EventCallback,
    MenuCallback,
    MenuSection,
    OpenDayCallback,
    ReferenceCallback,
    SkipTextCallback,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.screens.screen import Screen, ScreenContent


class DayFieldAction(StrEnum):
    """One action a user may take from the day summary."""

    ADD = "add"
    EDIT = "edit"


class DayPromptKind(StrEnum):
    """Input control appropriate for a selected field."""

    CHOICES = "choices"
    TEXT = "text"


@dataclass(frozen=True, slots=True)
class DayCardView:
    """All display-ready data for one daily entry summary."""

    day: str
    date_label: str
    is_complete: bool
    entries: tuple[DayEntryView, ...]
    actions: tuple[DayFieldActionView, ...]
    events: tuple[DayEventView, ...] = ()


@dataclass(frozen=True, slots=True)
class DayEntryView:
    """One visible answered or skipped field on a day card."""

    name: str
    rendered_value: str | None
    emoji: str | None
    is_skipped: bool
    is_default: bool = False


@dataclass(frozen=True, slots=True)
class DayFieldActionView:
    """One field that can be added or edited from the card."""

    field_id: UUID
    name: str
    action: DayFieldAction
    emoji: str = ""


@dataclass(frozen=True, slots=True)
class DayEventView:
    event_id: UUID
    label: str


@dataclass(frozen=True, slots=True)
class DayValueOptionView:
    """One numeric answer choice shown on an inline keyboard."""

    value: int
    label: str


@dataclass(frozen=True, slots=True)
class DayValuePromptView:
    """A day card with one active answer prompt."""

    card: DayCardView
    field_id: UUID
    field_name: str
    kind: DayPromptKind
    options: tuple[DayValueOptionView, ...]
    can_skip: bool = False
    can_clear: bool = False


@dataclass
class DayCardScreen(Screen):
    KEYBOARD_ROW_WIDTH: ClassVar[int] = 1

    form: DayForm
    events: tuple[Event, ...] = ()
    event_items: tuple[QuestionnaireFieldItem, ...] = ()

    @staticmethod
    def _render_value(value: int | str, config: object) -> str:
        if isinstance(config, OrdinalConfig) and isinstance(value, int):
            return next(
                (
                    escape(option.label)
                    for option in config.options
                    if option.value == value
                ),
                escape(str(value)),
            )
        value = escape(str(value))
        if isinstance(config, ScaleConfig):
            return f"{value}/{config.maximum}"
        if isinstance(config, TextConfig):
            return f"<code>{str(value)}</code>"
        return value

    @staticmethod
    def _entry_views(form: DayForm) -> list[DayEntryView]:
        entries: list[DayEntryView] = []
        for field in form.fields:
            value = form.day.response.answers.get(field.id) if form.day else None
            progress = form.day.response.progress.get(field.id) if form.day else None
            if value is None and progress is None:
                placement = form.placements.get(field.id)
                if (
                    (form.day is None or form.day.status is DayStatus.DRAFT)
                    and field.default is not None
                    and placement is not None
                    and placement.is_enabled
                ):
                    default = field.default.value
                    entries.append(
                        DayEntryView(
                            name=field.name,
                            rendered_value=(
                                DayCardScreen._render_value(
                                    default, field.current_version.config
                                )
                                if default is not None
                                else None
                            ),
                            emoji=field.display_config.emoji,
                            is_skipped=default is None,
                            is_default=True,
                        )
                    )
                continue
            if value is None:
                entries.append(
                    DayEntryView(
                        name=field.name,
                        rendered_value=None,
                        emoji=field.display_config.emoji,
                        is_skipped=True,
                    )
                )
                continue
            version = field.get_version(value.field_version_id)
            if version is None:
                continue
            entries.append(
                DayEntryView(
                    name=field.name,
                    rendered_value=DayCardScreen._render_value(
                        value.value, version.config
                    ),
                    emoji=field.display_config.emoji,
                    is_skipped=False,
                )
            )
        return entries

    @staticmethod
    def _action_views(form: DayForm) -> list[DayFieldActionView]:
        actions: list[DayFieldActionView] = []
        for field in form.fields:
            placement = form.placements.get(field.id)
            if placement is None:
                continue
            is_completed = form.day is not None and form.day.has_completed_step(
                field.id
            )
            if is_completed:
                action = DayFieldAction.EDIT
            elif placement.is_enabled:
                action = DayFieldAction.ADD
            else:
                continue
            actions.append(
                DayFieldActionView(
                    field.id,
                    field.name,
                    action,
                    (field.display_config.emoji or ""),
                )
            )
        return actions

    @override
    def _text(self) -> ScreenContent:
        is_complete = (
            self.form.day is not None and self.form.day.status is DayStatus.COMPLETE
        )
        date_label = self.form.day_date.strftime("%d.%m.%Y")
        entries = self._entry_views(self.form)

        status = TextKey.DAY_COMPLETE if is_complete else TextKey.DAY_DRAFT
        lines = [f"<b>{date_label}</b> · {TEXTS[status]}"]
        if not entries:
            lines.append(TEXTS[TextKey.EMPTY_DAY])
        for entry in entries:
            emoji = f"{escape(entry.emoji)} " if entry.emoji else ""
            value = (
                TEXTS[TextKey.DAY_SKIPPED]
                if entry.is_skipped
                else entry.rendered_value or ""
            )
            suffix = TEXTS[TextKey.DAY_DEFAULT_SUFFIX] if entry.is_default else ""
            lines.append(f"{emoji}<b>{escape(entry.name)}</b>: {value}{suffix}")
        text = "\n".join(lines)
        if self.events:
            context = render_event_context(self.events, self.event_items)
            return InputRichMessage(html=f"<p>{text}</p>{context}")
        if len(text) > 3500:
            return InputRichMessage(html=f"<p>{text}</p>")
        return text

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        day = self.form.day_date.strftime("%Y%m%d")
        actions = self._action_views(self.form)
        events = tuple(
            DayEventView(
                event.id,
                (
                    f"{'⏳ ' if event.status.value == 'draft' else ''}"
                    f"{event.occurred_at.astimezone(ZoneInfo(event.occurred_timezone.name)):%H:%M}"
                ),
            )
            for event in self.events
        )

        for action in actions:
            text = (
                TEXTS[
                    TextKey.EDIT_FIELD
                    if action.action is DayFieldAction.EDIT
                    else TextKey.ADD_FIELD_VALUE
                ]
                .format(name=action.name, emoji=action.emoji)
                .lstrip()
            )
            self._kbuilder.row(
                (text, EditDayValueCallback(day=day, field_id=action.field_id))
            )
        for item in events:
            self._kbuilder.row(
                (
                    item.label,
                    EventCallback(
                        action=EventAction.OPEN, event_id=item.event_id, day=day
                    ),
                )
            )
        if self.form.day is None or self.form.day.status is DayStatus.DRAFT:
            self._kbuilder.row((TextKey.DAY_FINISH, CompleteDayCallback(day=day)))
        self._kbuilder.row(
            (
                TextKey.DAY_ADD_EVENT,
                EventCallback(action=EventAction.START, day=day),
            )
        ).row((TextKey.BACK_TO_MENU, MenuCallback(section=MenuSection.HOME)))
        return self._kbuilder.as_markup()


@dataclass
class DayValuePromptScreen(Screen):
    KEYBOARD_ROW_WIDTH: ClassVar[int] = 4

    view: DayValuePromptView
    error: str | None = None
    events: tuple[Event, ...] = ()
    event_items: tuple[QuestionnaireFieldItem, ...] = ()

    @staticmethod
    def _card_text(view: DayCardView) -> str:
        # TODO: maybe reuse from `text` method above
        status = TextKey.DAY_COMPLETE if view.is_complete else TextKey.DAY_DRAFT
        lines = [f"<b>{view.date_label}</b> · {TEXTS[status]}"]
        if not view.entries:
            lines.append(TEXTS[TextKey.EMPTY_DAY])
            return "\n\n".join(lines)
        for entry in view.entries:
            emoji = f"{escape(entry.emoji)} " if entry.emoji else ""
            value = (
                TEXTS[TextKey.DAY_SKIPPED]
                if entry.is_skipped
                else entry.rendered_value or ""
            )
            suffix = TEXTS[TextKey.DAY_DEFAULT_SUFFIX] if entry.is_default else ""
            lines.append(f"{emoji}<b>{escape(entry.name)}</b>: {value}{suffix}")
        return "\n".join(lines)

    @override
    def _text(self) -> ScreenContent:
        prompt = (
            TEXTS[TextKey.DAY_TEXT_PROMPT].format(name=escape(self.view.field_name))
            if self.view.kind is DayPromptKind.TEXT
            else TEXTS[TextKey.SELECT_VALUE].format(name=escape(self.view.field_name))
        )
        parts = [self._card_text(self.view.card), self.error, prompt]

        text = "\n\n".join(part for part in parts if part)
        if self.events:
            context = render_event_context(self.events, self.event_items)
            return InputRichMessage(html=f"<p>{text}</p>{context}")
        if len(text) > 3500:
            return InputRichMessage(html=f"<p>{text}</p>")
        return text

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        if self.view.kind is DayPromptKind.CHOICES:
            self._kbuilder.buttons_iterable(
                (
                    option.label,
                    DayValueCallback(
                        day=self.view.card.day,
                        field_id=self.view.field_id,
                        value=option.value,
                    ),
                )
                for option in self.view.options
            )
        if self.view.can_skip:
            self._kbuilder.row(
                (
                    TextKey.SKIP,
                    SkipTextCallback(
                        day=self.view.card.day, field_id=self.view.field_id
                    ),
                )
            )
        if self.view.can_clear:
            self._kbuilder.row(
                (
                    TextKey.DAY_CLEAR_ANSWER,
                    ClearDayTextCallback(
                        day=self.view.card.day, field_id=self.view.field_id
                    ),
                )
            )
        for event in self.events:
            label = event.occurred_at.astimezone(
                ZoneInfo(event.occurred_timezone.name)
            ).strftime("%H:%M")
            self._kbuilder.row(
                (
                    label,
                    EventCallback(
                        action=EventAction.OPEN,
                        event_id=event.id,
                        day=self.view.card.day,
                    ),
                )
            )
        self._kbuilder.row(
            (TextKey.BACK_TO_DAY, OpenDayCallback(day=self.view.card.day))
        )
        return self._kbuilder.as_markup()


def render_event_context(
    events: tuple[Event, ...], items: tuple[QuestionnaireFieldItem, ...]
) -> str:
    """Show compact context without embedding unbounded user data in a screen."""
    blocks = [f"<p><b>{TEXTS[TextKey.DAY_EVENTS_TITLE]}</b></p>"]
    for event in events:
        time = event.occurred_at.astimezone(
            ZoneInfo(event.occurred_timezone.name)
        ).strftime("%H:%M")
        lines: list[str] = []
        description = next(
            (
                event.response.answers[item.field.id].value
                for item in items
                if item.placement.role is QuestionnaireFieldRole.EVENT_DESCRIPTION
                and item.field.id in event.response.answers
                and isinstance(event.response.answers[item.field.id].value, str)
            ),
            "",
        )
        preview = str(description)[:80] + ("…" if len(str(description)) > 80 else "")
        remaining = min(600, 9000 // max(len(events), 1))
        for item in items:
            answer = event.response.answers.get(item.field.id)
            if answer is None:
                continue
            version = item.field.get_version(answer.field_version_id)
            if remaining <= 0:
                lines.append("…")
                break
            config = version.config if version else None
            raw = str(answer.value)
            if isinstance(config, OrdinalConfig) and isinstance(answer.value, int):
                raw = next(
                    (
                        option.label
                        for option in config.options
                        if option.value == answer.value
                    ),
                    raw,
                )
            elif isinstance(config, ScaleConfig):
                raw = f"{raw}/{config.maximum}"
            name = item.field.name[:100]
            allowed = min(250, max(0, remaining - len(name) - 20))
            value = raw[:allowed] + ("…" if len(raw) > allowed else "")
            rendered = escape(value)
            if isinstance(config, TextConfig):
                rendered = f"<code>{rendered}</code>"
            remaining -= len(value) + len(name) + 20
            lines.append(f"<b>{escape(name)}</b>: {rendered}")
            if len(lines) == 10:
                break
        summary = escape(f"{time} {preview}".strip())
        body = "<br>".join(lines) or TEXTS[TextKey.DAY_EVENTS_NO_ANSWERS]
        blocks.append(f"<details><summary>{summary}</summary><p>{body}</p></details>")
    return "".join(blocks)


def make_day_card_view(form: DayForm, events: tuple[Event, ...] = ()) -> DayCardView:
    """Map a day aggregate into the values needed by its Telegram card."""
    entries = tuple(DayCardScreen._entry_views(form))
    actions = tuple(DayCardScreen._action_views(form))
    return DayCardView(
        day=form.day_date.strftime("%Y%m%d"),
        date_label=form.day_date.strftime("%d.%m.%Y"),
        is_complete=form.day is not None and form.day.status is DayStatus.COMPLETE,
        entries=entries,
        actions=actions,
        events=tuple(
            DayEventView(
                event.id,
                (
                    f"{'⏳ ' if event.status.value == 'draft' else ''}"
                    f"{event.occurred_at.astimezone(ZoneInfo(event.occurred_timezone.name)):%H:%M}"
                ),
            )
            for event in events
        ),
    )


def make_day_value_prompt_view(form: DayForm, field: Field) -> DayValuePromptView:
    """Map one current field configuration into an answer prompt."""
    config = field.current_version.config
    if isinstance(config, ScaleConfig):
        options = tuple(
            DayValueOptionView(value=value, label=str(value))
            for value in range(config.minimum, config.maximum + 1)
        )
        kind = DayPromptKind.CHOICES
    elif isinstance(config, OrdinalConfig):
        options = tuple(
            DayValueOptionView(value=option.value, label=option.label)
            for option in config.options
        )
        kind = DayPromptKind.CHOICES
    else:
        options = ()
        kind = DayPromptKind.TEXT
    return DayValuePromptView(
        card=make_day_card_view(form),
        field_id=field.id,
        field_name=field.name,
        kind=kind,
        options=options,
        can_skip=field.default is not None
        and (form.day is None or field.id not in form.day.response.answers),
        can_clear=field.default is not None
        and isinstance(config, TextConfig)
        and form.day is not None
        and field.id in form.day.response.answers,
    )


@dataclass(frozen=True, slots=True)
class ReferenceReviewView:
    """Display data for a best/worst personal-reference question."""

    day_id: UUID
    type: ReferenceType


def make_reference_review_view(review: ReferenceReview) -> ReferenceReviewView:
    """Map an application reference decision into presentation data."""
    return ReferenceReviewView(day_id=review.day_id, type=review.type)


@dataclass
class ReferenceReviewScreen(Screen):
    KEYBOARD_ROW_WIDTH: ClassVar[int] = 4

    view: ReferenceReviewView

    @override
    def _text(self) -> ScreenContent:
        adjective = "лучше" if self.view.type.value == "best" else "хуже"
        return TEXTS[TextKey.REFERENCE_QUESTION].format(adjective=adjective)

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        self._kbuilder.row(
            *(
                (
                    label,
                    ReferenceCallback(
                        day_id=self.view.day_id,
                        type=self.view.type,
                        is_new_record=is_new_record,
                    ),
                )
                for is_new_record, label in (
                    (True, TEXTS[TextKey.YES]),
                    (False, TEXTS[TextKey.NO]),
                )
            )
        ).row((TextKey.BACK_TO_MENU, MenuCallback(section=MenuSection.HOME)))
        return self._kbuilder.as_markup()
