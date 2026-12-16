"""Field ordering and palette screens."""

from dataclasses import dataclass
from typing import ClassVar, override
from uuid import UUID

from aiogram.types import (
    InlineKeyboardMarkup,
    InputMediaPhoto,
    InputRichMessage,
    InputRichMessageMedia,
)

from mood_tracker.domain.entities import (
    Field,
    ScaleConfig,
    StatePalette,
)
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import (
    MoveDirection,
    QuestionnaireFieldRole,
    QuestionnaireKind,
)
from mood_tracker.presentation.callbacks.fields import (
    FieldAction,
    FieldCallback,
    FieldMoveCallback,
    PaletteCallback,
    PalettePreset,
)
from mood_tracker.presentation.callbacks.navigation import (
    MenuCallback,
    MenuSection,
)
from mood_tracker.presentation.constants import TEXTS, TextKey
from mood_tracker.presentation.rendering.palette_preview import render_palette_preview
from mood_tracker.presentation.screens.screen import Screen, ScreenContent


@dataclass(frozen=True, slots=True)
class FieldOrderItemView:
    """One field shown in the in-place order editor."""

    id: UUID
    name: str
    is_selected: bool


@dataclass(frozen=True, slots=True)
class FieldOrderView:
    """Fields plus the currently movable selected item."""

    items: tuple[FieldOrderItemView, ...]
    selected_id: UUID | None
    can_move_up: bool
    can_move_down: bool
    kind: QuestionnaireKind = QuestionnaireKind.DAY


def make_field_order_view(
    fields: tuple[Field, ...],
    selected_id: UUID | None,
    kind: QuestionnaireKind = QuestionnaireKind.DAY,
) -> FieldOrderView:
    """Map field order and selection into move-button availability."""
    selected_index = next(
        (index for index, field in enumerate(fields) if field.id == selected_id), None
    )
    return FieldOrderView(
        items=tuple(
            FieldOrderItemView(field.id, field.name, field.id == selected_id)
            for field in fields
        ),
        selected_id=selected_id if selected_index is not None else None,
        can_move_up=selected_index is not None and selected_index > 0,
        can_move_down=selected_index is not None and selected_index < len(fields) - 1,
        kind=kind,
    )


@dataclass
class FieldOrderScreen(Screen):
    text: ClassVar[str | TextKey | None] = TextKey.FIELD_ORDER_TITLE

    view: FieldOrderView

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        for item in self.view.items:
            label = (
                TEXTS[TextKey.FIELD_ORDER_SELECTED].format(name=item.name)
                if item.is_selected
                else item.name
            )
            self._kbuilder.row(
                (
                    label,
                    FieldCallback(
                        action=FieldAction.ORDER, field_id=item.id, kind=self.view.kind
                    ),
                )
            )
        if self.view.selected_id is not None:
            move_buttons = []
            if self.view.can_move_up:
                move_buttons.append(
                    (
                        TEXTS[TextKey.FIELD_MOVE_UP],
                        FieldMoveCallback(
                            field_id=self.view.selected_id,
                            direction=MoveDirection.UP,
                            kind=self.view.kind,
                        ),
                    )
                )
            if self.view.can_move_down:
                move_buttons.append(
                    (
                        TEXTS[TextKey.FIELD_MOVE_DOWN],
                        FieldMoveCallback(
                            field_id=self.view.selected_id,
                            direction=MoveDirection.DOWN,
                            kind=self.view.kind,
                        ),
                    )
                )
            if move_buttons:
                self._kbuilder.row(*move_buttons)
            self._kbuilder.row(
                (TextKey.FIELD_ORDER_DONE, MenuCallback(section=MenuSection.FIELDS))
            )
        self._kbuilder.row((TextKey.BACK, MenuCallback(section=MenuSection.FIELDS)))
        return self._kbuilder.as_markup()


@dataclass(frozen=True, slots=True)
class PaletteView:
    """Display data for the numbered core-state color legend."""

    field_id: UUID
    minimum: int
    maximum: int
    colors: tuple[str, str, str]


def make_palette_view(
    field: Field, placement: QuestionnaireField | None = None
) -> PaletteView | None:
    """Return a core Scale palette ready for visual rendering, if configured."""
    config = field.current_version.config
    palette = field.display_config.state_palette
    if (
        (
            placement is not None
            and placement.role is not QuestionnaireFieldRole.DAY_STATE
        )
        or not isinstance(config, ScaleConfig)
        or palette is None
    ):
        return None
    return PaletteView(
        field_id=field.id,
        minimum=config.minimum,
        maximum=config.maximum,
        colors=(palette.minimum, palette.middle, palette.maximum),
    )


@dataclass
class PaletteScreen(Screen):
    view: PaletteView

    @override
    def _text(self) -> ScreenContent:
        minimum, middle, maximum = self.view.colors
        config = ScaleConfig(self.view.minimum, self.view.maximum)
        palette = StatePalette(minimum, middle, maximum)
        return InputRichMessage(
            html=(
                "<h3>Палитра состояния</h3>"
                '<img src="tg://photo?id=scale"/>'
                "<p><code>"
                f"{minimum} → {middle} → {maximum}"
                "</code></p>"
            ),
            media=[
                InputRichMessageMedia(
                    id="scale",
                    media=InputMediaPhoto(
                        media=render_palette_preview(config, palette)
                    ),
                )
            ],
        )

    @override
    def _reply_markup(self) -> InlineKeyboardMarkup | None:
        for preset, text_key in (
            (PalettePreset.WARM, TextKey.PALETTE_WARM),
            (PalettePreset.FOREST, TextKey.PALETTE_FOREST),
            (PalettePreset.COOL, TextKey.PALETTE_COOL),
            (PalettePreset.CUSTOM, TextKey.PALETTE_CUSTOM),
        ):
            self._kbuilder.row(
                (
                    TEXTS[text_key],
                    PaletteCallback(field_id=self.view.field_id, preset=preset),
                )
            )
        self._kbuilder.row(
            (
                TextKey.BACK,
                FieldCallback(action=FieldAction.OPEN, field_id=self.view.field_id),
            )
        )
        return self._kbuilder.as_markup()
