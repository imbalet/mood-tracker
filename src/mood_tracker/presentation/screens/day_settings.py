"""Controls for daily questionnaire mode and question order."""

from dataclasses import dataclass
from typing import ClassVar, override
from uuid import UUID

from aiogram.types import InlineKeyboardMarkup

from mood_tracker.application.contracts.questionnaires import QuestionnaireFieldItem
from mood_tracker.application.use_cases.day_settings import ordered_questions
from mood_tracker.domain.entities import UserProfile
from mood_tracker.presentation.callbacks.day import (
    DayModeCallback,
    DayQuestionMoveCallback,
)
from mood_tracker.presentation.callbacks.navigation import (
    MenuCallback,
    MenuSection,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.screens.screen import Screen, ScreenContent


@dataclass
class DaySettingsScreen(Screen):
    KEYBOARD_ROW_WIDTH: ClassVar[int] = 3
    profile: UserProfile
    items: tuple[QuestionnaireFieldItem, ...]
    selected_id: UUID | None = None

    @override
    def _text(self) -> ScreenContent:
        mode = TEXTS[
            TextKey.DAY_MODE_SEQUENTIAL
            if self.profile.sequential_day
            else TextKey.DAY_MODE_CARD
        ]
        questions = [
            item
            for item in ordered_questions(self.profile, self.items)
            if item.placement.is_enabled and item.field.default is None
        ]
        order_hint = (
            TEXTS[TextKey.DAY_ORDER_HINT]
            if questions
            else TEXTS[TextKey.DAY_ORDER_EMPTY]
        )
        return TEXTS[TextKey.DAY_SETTINGS_TITLE].format(mode=mode, hint=order_hint)

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        self._kbuilder.row(
            (
                TextKey.DAY_MODE_CARD_LABEL
                if self.profile.sequential_day
                else TextKey.DAY_MODE_SEQUENTIAL_LABEL,
                DayModeCallback(sequential=not self.profile.sequential_day),
            ),
        )
        questions = [
            item
            for item in ordered_questions(self.profile, self.items)
            if item.placement.is_enabled and item.field.default is None
        ]
        selected = next(
            (
                index
                for index, item in enumerate(questions)
                if item.field.id == self.selected_id
            ),
            None,
        )
        for item in questions:
            label = (
                TEXTS[TextKey.FIELD_ORDER_SELECTED].format(name=item.field.name)
                if item.field.id == self.selected_id
                else item.field.name
            )
            self._kbuilder.row(
                (label, DayQuestionMoveCallback(field_id=item.field.id, direction=0))
            )
        if selected is not None and self.selected_id is not None:
            moves = []
            if selected > 0:
                moves.append(
                    (
                        TEXTS[TextKey.FIELD_MOVE_UP],
                        DayQuestionMoveCallback(
                            field_id=self.selected_id, direction=-1
                        ),
                    )
                )
            if selected < len(questions) - 1:
                moves.append(
                    (
                        TEXTS[TextKey.FIELD_MOVE_DOWN],
                        DayQuestionMoveCallback(field_id=self.selected_id, direction=1),
                    )
                )
            if moves:
                self._kbuilder.row(*moves)
            self._kbuilder.row(
                (
                    TextKey.FIELD_ORDER_DONE,
                    MenuCallback(section=MenuSection.DAY_SETTINGS),
                )
            )
        self._kbuilder.row(
            (TextKey.DAY_SETTINGS_BACK, MenuCallback(section=MenuSection.HOME))
        )
        return self._kbuilder.as_markup()
