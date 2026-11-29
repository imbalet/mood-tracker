from dataclasses import dataclass, field, fields, replace
from enum import StrEnum

from mood_tracker.presentation.rendering.calendar.renderer import (
    Config,
    DotStroke,
    DotStyle,
)


class DayBackgroundMode(StrEnum):
    """Whether completed-day backgrounds stay neutral or tint from the status dot."""

    UNIFORM = "uniform"
    STATUS_TINT = "status_tint"


@dataclass(frozen=True, slots=True)
class DayStyle:
    """Complete card style before draft, tint and record overrides."""

    background: str = "#F7F8FA"
    text_color: str = "#22252A"
    border_color: str | None = None
    border_width: float = 1.5
    dot_style: DotStyle = "solid"
    dot_stroke: DotStroke | None = None

    def __post_init__(self) -> None:
        if self.border_width <= 0:
            raise ValueError("border_width must be positive")

    def with_background(self, background: str) -> DayStyle:
        return replace(self, background=background)


class _Unset:
    """Differentiate inherited values from an explicit nullable override."""


UNSET = _Unset()


@dataclass(frozen=True, slots=True)
class DayStyleOverride:
    """Partial style applied over the previous stage of the day-style cascade.

    Every attribute must have a same-named attribute in `DayStyle`.
    """

    background: str | _Unset = UNSET
    text_color: str | _Unset = UNSET
    border_color: str | None | _Unset = UNSET
    border_width: float | _Unset = UNSET
    dot_style: DotStyle | _Unset = UNSET
    dot_stroke: DotStroke | None | _Unset = UNSET

    def apply_to(self, base: DayStyle) -> DayStyle:
        changes = {
            item.name: value
            for item in fields(self)
            if (value := getattr(self, item.name)) is not UNSET
        }
        return replace(base, **changes)


@dataclass(frozen=True, slots=True)
class CalendarVisualPolicy:
    """Resolve empty, filled, draft, comment and record day styles in order."""

    empty_day: DayStyle = DayStyle()
    filled_day: DayStyleOverride = DayStyleOverride()
    draft_day: DayStyleOverride = DayStyleOverride(dot_style="hatched")
    commented_day: DayStyleOverride = DayStyleOverride(dot_stroke="solid")
    commented_draft_day: DayStyleOverride = DayStyleOverride(dot_stroke="dashed")
    best_record: DayStyleOverride = DayStyleOverride(
        border_color="#36A269", border_width=2
    )
    worst_record: DayStyleOverride = DayStyleOverride(
        border_color="#D84A4A", border_width=2
    )
    day_background_mode: DayBackgroundMode = DayBackgroundMode.UNIFORM
    status_tint_opacity: float = 0.16  # Used only in STATUS_TINT mode.
    dot_stroke_darken: float = 0.35  # How much darker the outline is than the dot.

    def __post_init__(self) -> None:
        if not 0 <= self.status_tint_opacity <= 1:
            raise ValueError("status_tint_opacity must be in the 0..1 range")
        if not 0 <= self.dot_stroke_darken <= 1:
            raise ValueError("dot_stroke_darken must be in the 0..1 range")


@dataclass(slots=True)
class CalendarTheme:
    """Built-in theme boundary; JSON loading is deliberately not integrated yet."""

    renderer: Config = field(default_factory=Config)
    mapping: CalendarVisualPolicy = field(default_factory=CalendarVisualPolicy)

    @classmethod
    def default(cls) -> CalendarTheme:
        return cls()
