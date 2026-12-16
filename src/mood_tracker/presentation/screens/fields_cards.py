"""Field list and detail screens."""

from dataclasses import dataclass
from html import escape
from typing import override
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
    ScaleConfig,
)
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import (
    FieldType,
    QuestionnaireFieldRole,
    QuestionnaireKind,
)
from mood_tracker.presentation.callbacks.fields import (
    FieldAction,
    FieldCallback,
    FieldsListAction,
    FieldsListCallback,
    QuestionnaireFieldAction,
    QuestionnaireFieldCallback,
)
from mood_tracker.presentation.callbacks.navigation import (
    MenuCallback,
    MenuSection,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.screens.screen import Screen, ScreenContent


@dataclass
class FieldListScreen(Screen):
    items: tuple[QuestionnaireFieldItem, ...]
    kind: QuestionnaireKind

    @override
    def _text(self) -> ScreenContent:
        return (
            "\n\n".join((TEXTS[TextKey.FIELDS_TITLE], TEXTS[TextKey.NO_FIELDS]))
            if not self.items
            else TEXTS[TextKey.FIELDS_TITLE]
        )

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        for item in self.items:
            self._kbuilder.row(
                (
                    item.field.name,
                    FieldCallback(
                        action=FieldAction.OPEN, field_id=item.field.id, kind=self.kind
                    ),
                )
            )
        self._kbuilder.row(
            (
                TextKey.ADD_FIELD,
                FieldsListCallback(action=FieldsListAction.CREATE, kind=self.kind),
            )
        ).row(
            (
                TextKey.ADD_FROM_QUESTIONNAIRE,
                FieldsListCallback(action=FieldsListAction.ATTACH, kind=self.kind),
            )
        ).row(
            (
                TextKey.FIELD_REORDER,
                FieldsListCallback(action=FieldsListAction.ORDER, kind=self.kind),
            )
        ).row((TextKey.BACK_TO_MENU, MenuCallback(section=MenuSection.HOME)))
        return self._kbuilder.as_markup()


@dataclass(frozen=True, slots=True)
class FieldCardView:
    """All data required by one field settings card."""

    id: UUID
    name: str
    is_enabled: bool
    type: FieldType
    is_core: bool
    is_system: bool
    semantic_text: str
    emoji: str | None
    show_in_calendar: bool
    version_count: int
    position: int
    palette_colors: tuple[str, str, str] | None
    can_detach: bool = False
    kind: QuestionnaireKind = QuestionnaireKind.DAY
    default_label: str = "нет"


def make_field_card_view(
    field: Field,
    placement: QuestionnaireField | None = None,
    kind: QuestionnaireKind = QuestionnaireKind.DAY,
) -> FieldCardView:
    """Map current field semantics and display settings into one card."""
    config = field.current_version.config
    if isinstance(config, ScaleConfig):
        semantic_text = f"{TEXTS[TextKey.FIELD_TYPE_SCALE_SHORT]}: {config.minimum}–{config.maximum}"  # noqa: E501
    elif isinstance(config, OrdinalConfig):
        semantic_text = f"{TEXTS[TextKey.FIELD_TYPE_ORDINAL_SHORT]}: " + ", ".join(
            f"{option.value}: {option.label}" for option in config.options
        )
    else:
        semantic_text = TEXTS[TextKey.FIELD_TYPE_TEXT]
    palette = field.display_config.state_palette
    is_core = (
        placement is not None and placement.role is QuestionnaireFieldRole.DAY_STATE
    ) or field.display_config.state_palette is not None
    is_system = (
        placement is not None and placement.role is not QuestionnaireFieldRole.ORDINARY
    )
    return FieldCardView(
        id=field.id,
        name=field.name,
        is_enabled=placement is None or placement.is_enabled,
        type=field.current_version.type,
        is_core=is_core,
        is_system=is_system,
        semantic_text=semantic_text,
        emoji=field.display_config.emoji,
        show_in_calendar=field.display_config.show_in_calendar,
        version_count=len(field.versions),
        position=(placement.sort_order + 1) if placement is not None else 0,
        palette_colors=(palette.minimum, palette.middle, palette.maximum)
        if palette is not None
        else None,
        can_detach=(
            placement is not None and placement.role is QuestionnaireFieldRole.ORDINARY
        ),
        kind=kind,
        default_label=(
            "нет"
            if field.default is None
            else "пропущено"
            if field.default.value is None
            else str(field.default.value)
        ),
    )


@dataclass
class FieldCardScreen(Screen):
    view: FieldCardView

    @override
    def _text(self) -> ScreenContent:
        enabled_text = TEXTS[
            TextKey.FIELD_ENABLED if self.view.is_enabled else TextKey.FIELD_DISABLED
        ]
        lines = [
            TEXTS[TextKey.FIELD_DETAILS].format(name=escape(self.view.name)),
            f"Тип: {_field_type_label(self.view.type)}",
            f"Статус: <b>{enabled_text}</b>",
            f"По умолчанию: {escape(self.view.default_label)}",
            escape(self.view.semantic_text),
            f"Emoji: {escape(self.view.emoji or '—')}",
            f"Показывать в календаре: {'да' if self.view.show_in_calendar else 'нет'}",
            f"Версий значений: {self.view.version_count}",
            TEXTS[TextKey.FIELD_POSITION].format(position=self.view.position),
        ]
        if self.view.palette_colors is not None:
            minimum, middle, maximum = self.view.palette_colors
            lines.append(f"Палитра: <code>{minimum} → {middle} → {maximum}</code>")
        return "\n".join(line for line in lines if line)

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        def field_callback(action: FieldAction) -> FieldCallback:
            return FieldCallback(
                action=action, field_id=self.view.id, kind=self.view.kind
            )

        self._kbuilder.row(
            (
                TextKey.FIELD_RENAME,
                field_callback(FieldAction.RENAME),
            )
        )

        version_key = {
            FieldType.SCALE: TextKey.FIELD_CHANGE_RANGE,
            FieldType.ORDINAL: TextKey.FIELD_CHANGE_OPTIONS,
        }.get(self.view.type)

        if version_key is not None:
            self._kbuilder.row(
                (
                    version_key,
                    field_callback(FieldAction.VERSION),
                )
            )
        self._kbuilder.row(
            (
                TextKey.FIELD_EMOJI,
                field_callback(FieldAction.EMOJI),
            ),
            (
                TextKey.FIELD_CLEAR_EMOJI,
                field_callback(FieldAction.CLEAR_EMOJI),
            ),
        )
        if self.view.kind.value == "day":
            self._kbuilder.row(
                (
                    TextKey.FIELD_TOGGLE_CALENDAR,
                    field_callback(FieldAction.TOGGLE_CALENDAR),
                )
            )
        if self.view.is_core:
            self._kbuilder.row(
                (
                    TextKey.FIELD_PALETTE,
                    field_callback(FieldAction.PALETTE),
                )
            )
        elif not self.view.is_system:
            self._kbuilder.row(
                (
                    TEXTS[
                        TextKey.FIELD_DISABLE
                        if self.view.is_enabled
                        else TextKey.FIELD_ENABLE
                    ],
                    QuestionnaireFieldCallback(
                        action=(
                            QuestionnaireFieldAction.DISABLE
                            if self.view.is_enabled
                            else QuestionnaireFieldAction.ENABLE
                        ),
                        field_id=self.view.id,
                        kind=self.view.kind,
                    ),
                )
            )
        if not self.view.is_core:
            self._kbuilder.row(
                (
                    "Задать умолчание",
                    field_callback(FieldAction.DEFAULT_VALUE),
                ),
            ).row(
                (
                    "Пропущено по умолчанию",
                    field_callback(FieldAction.DEFAULT_SKIP),
                ),
                (
                    "Убрать умолчание",
                    field_callback(FieldAction.DEFAULT_NONE),
                ),
            )
        if self.view.can_detach:
            self._kbuilder.row(
                (
                    TextKey.FIELD_DELETE,
                    field_callback(FieldAction.DELETE),
                )
            )
        self._kbuilder.row((TextKey.BACK, MenuCallback(section=MenuSection.FIELDS)))
        return self._kbuilder.as_markup()


def _field_type_label(type: FieldType) -> str:
    return TEXTS[
        {
            FieldType.SCALE: TextKey.FIELD_TYPE_SCALE,
            FieldType.ORDINAL: TextKey.FIELD_TYPE_ORDINAL,
            FieldType.TEXT: TextKey.FIELD_TYPE_TEXT,
        }[type]
    ]
