"""Field configuration input and selection screens."""

from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from typing import ClassVar, override
from uuid import UUID

from aiogram.types import (
    InlineKeyboardMarkup,
)

from mood_tracker.application.contracts.questionnaires import (
    QuestionnaireFieldItem,
)
from mood_tracker.domain.entities import (
    Field,
    OrdinalConfig,
)
from mood_tracker.domain.enums import (
    FieldType,
    QuestionnaireKind,
)
from mood_tracker.presentation.callbacks.fields import (
    AttachFieldCallback,
    DefaultOptionCallback,
    FieldAction,
    FieldCallback,
    FieldCreateCallback,
    FieldsListAction,
    FieldsListCallback,
    OrdinalBaseCallback,
    OrdinalDraftAction,
    OrdinalDraftCallback,
)
from mood_tracker.presentation.callbacks.navigation import (
    MenuCallback,
    MenuSection,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.screens.screen import Screen, ScreenContent
from mood_tracker.presentation.state.data import CreateOrdinalData, VersionOrdinalData


@dataclass
class InvalidateScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.INVALID_FIELD_INPUT


@dataclass
class InputErrorScreen(Screen):
    error: str
    prompt: str

    @override
    def _text(self) -> ScreenContent:
        return f"{self.error}\n\n{self.prompt}"


@dataclass
class PromptEmojiScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.EMOJI_PROMPT


@dataclass
class DeleteConfirmationScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.FIELD_DELETE_PROMPT

    field_id: UUID
    kind: QuestionnaireKind

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        self._kbuilder.row(
            (
                TextKey.FIELD_DELETE_CONFIRM,
                FieldCallback(
                    action=FieldAction.CONFIRM_DELETE,
                    field_id=self.field_id,
                    kind=self.kind,
                ),
            )
        ).row(
            (
                TextKey.BACK,
                FieldCallback(
                    action=FieldAction.OPEN,
                    field_id=self.field_id,
                    kind=self.kind,
                ),
            )
        )
        return self._kbuilder.as_markup()


@dataclass
class FieldNamePromptScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.FIELD_NAME_PROMPT


@dataclass
class ScaleBoundariesScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.SCALE_PROMPT


@dataclass
class OrdinalFirstOptionDisplayScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.ORDINAL_BASE_PROMPT

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        self._kbuilder.row(
            (TextKey.ORDINAL_HIDDEN_ZERO, OrdinalBaseCallback(value=0))
        ).row((TextKey.ORDINAL_VISIBLE_ONE, OrdinalBaseCallback(value=1)))
        return self._kbuilder.as_markup()


@dataclass
class OrdinalDraftScreen(Screen):
    draft: CreateOrdinalData | VersionOrdinalData

    @override
    def _text(self) -> ScreenContent:
        options = (
            "\n".join(
                f"{index}. {escape(label)}"
                for index, label in enumerate(self.draft.labels, start=1)
            )
            or "—"
        )
        prompt = (
            TEXTS[TextKey.ORDINAL_NEXT_PROMPT]
            if self.draft.labels
            else TEXTS[TextKey.ORDINAL_FIRST_PROMPT]
        )
        text = "\n\n".join(
            part
            for part in (
                TEXTS[TextKey.ORDINAL_DRAFT].format(options=options),
                prompt,
            )
            if part
        )
        return text

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        label_count = len(self.draft.labels)
        if label_count:
            self._kbuilder.row(
                (
                    TextKey.ORDINAL_REMOVE,
                    OrdinalDraftCallback(action=OrdinalDraftAction.REMOVE),
                ),
                (
                    TextKey.ORDINAL_RESET,
                    OrdinalDraftCallback(action=OrdinalDraftAction.RESET),
                ),
            )
        if label_count >= 2:
            self._kbuilder.row(
                (
                    TextKey.ORDINAL_FINISH,
                    OrdinalDraftCallback(action=OrdinalDraftAction.FINISH),
                )
            )
        return self._kbuilder.as_markup()


@dataclass
class FieldSettingsQuestionnaireSelectScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.QUESTIONNAIRES_TITLE

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        self._kbuilder.row(
            (
                TextKey.DIARY,
                FieldsListCallback(
                    action=FieldsListAction.SELECT, kind=QuestionnaireKind.DAY
                ),
            ),
            (
                TextKey.EVENTS,
                FieldsListCallback(
                    action=FieldsListAction.SELECT, kind=QuestionnaireKind.EVENT
                ),
            ),
        )
        self._kbuilder.row(
            (TextKey.BACK_TO_MENU, MenuCallback(section=MenuSection.HOME))
        )
        return self._kbuilder.as_markup()


@dataclass
class DefaultOptionScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.FIELD_DEFAULT_CHOOSE_OPTION
    field: Field
    kind: QuestionnaireKind

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        config = self.field.current_version.config
        if not isinstance(config, OrdinalConfig):
            raise TypeError("Expected an ordinal field")
        for index, option in enumerate(config.options):
            self._kbuilder.row(
                (
                    option.label,
                    DefaultOptionCallback(
                        field_id=self.field.id,
                        version_id=self.field.current_version.id,
                        kind=self.kind,
                        index=index,
                    ),
                )
            )
        self._kbuilder.row(
            (
                TextKey.BACK,
                FieldCallback(
                    action=FieldAction.OPEN, field_id=self.field.id, kind=self.kind
                ),
            )
        )
        return self._kbuilder.as_markup()


@dataclass
class ChooseFieldTypeScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.CREATE_FIELD_TYPE

    kind: QuestionnaireKind

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        self._kbuilder.row(
            (
                TextKey.FIELD_TYPE_SCALE,
                FieldCreateCallback(type=FieldType.SCALE, kind=self.kind),
            )
        ).row(
            (
                TextKey.FIELD_TYPE_ORDINAL,
                FieldCreateCallback(type=FieldType.ORDINAL, kind=self.kind),
            )
        ).row(
            (
                TextKey.FIELD_TYPE_TEXT,
                FieldCreateCallback(type=FieldType.TEXT, kind=self.kind),
            )
        ).row((TextKey.BACK, MenuCallback(section=MenuSection.FIELDS)))
        return self._kbuilder.as_markup()


@dataclass
class AddFieldFromAnotherScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.ADD_FROM_QUESTIONNAIRE

    candidates: Sequence[QuestionnaireFieldItem]
    current: set[UUID]
    kind: QuestionnaireKind

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        for item in self.candidates:
            if item.field.id not in self.current:
                self._kbuilder.row(
                    (
                        item.field.name,
                        AttachFieldCallback(field_id=item.field.id, kind=self.kind),
                    )
                )
        self._kbuilder.row(
            (
                TextKey.BACK,
                FieldsListCallback(action=FieldsListAction.SELECT, kind=self.kind),
            )
        )
        return self._kbuilder.as_markup()
