import calendar
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import date
from uuid import UUID

from aiogram.types import BufferedInputFile

from mood_tracker.application.contracts.calendar import MonthCalendar
from mood_tracker.domain.entities import Field
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import (
    DayStatus,
    FieldType,
    QuestionnaireFieldRole,
    ReferenceType,
)
from mood_tracker.presentation.rendering.calendar.orchestrator import (
    RenderedImage,
    RenderOrchestrator,
    VisualizationKind,
)
from mood_tracker.presentation.rendering.calendar.renderer import (
    CalendarRenderer,
    DayInfo,
)
from mood_tracker.presentation.rendering.calendar.theme import (
    CalendarTheme,
    DayBackgroundMode,
    DayStyle,
)


@dataclass(frozen=True, slots=True)
class FieldData:
    """Only field attributes needed to prepare a calendar image."""

    id: UUID
    is_core: bool
    is_text: bool
    sort_order: int
    emoji: str | None
    show_in_calendar: bool
    state_palette: tuple[str, str, str] | None


@dataclass(frozen=True, slots=True)
class DayValueData:
    normalized_value: float | None


@dataclass(frozen=True, slots=True)
class DayData:
    """Aggregated facts for one diary date, independent of the renderer."""

    date: date
    status: DayStatus
    record_types: frozenset[ReferenceType]
    values: Mapping[UUID, DayValueData]


@dataclass(frozen=True, slots=True)
class DiaryVisualizationData:
    days: tuple[DayData, ...]
    fields: tuple[FieldData, ...]
    event_dates: frozenset[date] = frozenset()


@dataclass(frozen=True, slots=True)
class MonthCalendarRequest:
    """Input DTO for the month-calendar visualization."""

    month: date
    data: DiaryVisualizationData
    kind: VisualizationKind = dataclass_field(
        init=False, default=VisualizationKind.MONTH_CALENDAR
    )


class MonthCalendarMapper:
    """Resolve diary facts into a complete, renderer-only month model."""

    def __init__(self, theme: CalendarTheme, max_emojis: int) -> None:
        self._theme = theme
        self._max_emojis = max_emojis

    def map(self, request: MonthCalendarRequest) -> dict[int, DayInfo]:
        year, month = request.month.year, request.month.month
        fields = {item.id: item for item in request.data.fields}
        core = next((item for item in fields.values() if item.is_core), None)
        emoji_fields = self._emoji_fields(fields.values())
        days = {day.date: day for day in request.data.days}
        event_dates = request.data.event_dates

        result: dict[int, DayInfo] = {}
        for number in range(1, calendar.monthrange(year, month)[1] + 1):
            current = date(year, month, number)
            day = days.get(current)
            has_events = current in event_dates
            result[number] = (
                self._day_info(self._theme.mapping.empty_day, has_events=has_events)
                if day is None
                else self._filled_day(day, fields, core, emoji_fields, has_events)
            )
        return result

    def _filled_day(
        self,
        day: DayData,
        fields: Mapping[UUID, FieldData],
        core: FieldData | None,
        emoji_fields: Sequence[FieldData],
        has_events: bool,
    ) -> DayInfo:
        dot_color = self._state_color(day, core)
        style = self._style(day, dot_color, self._has_comment(day, fields))
        stroke_color = (
            _blend(dot_color, "#000000", self._theme.mapping.dot_stroke_darken)
            if dot_color is not None and style.dot_stroke is not None
            else None
        )
        return self._day_info(
            style,
            dot_color=dot_color,
            dot_stroke_color=stroke_color,
            emojis=self._emojis(day, emoji_fields),
            has_events=has_events,
        )

    def _style(
        self, day: DayData, dot_color: str | None, has_comment: bool
    ) -> DayStyle:
        policy = self._theme.mapping
        is_draft = day.status is DayStatus.DRAFT
        style = policy.filled_day.apply_to(policy.empty_day)
        if is_draft:
            style = policy.draft_day.apply_to(style)
        if has_comment:
            style = policy.commented_day.apply_to(style)
            if is_draft:
                style = policy.commented_draft_day.apply_to(style)
        if (
            policy.day_background_mode is DayBackgroundMode.STATUS_TINT
            and dot_color is not None
        ):
            style = style.with_background(
                _blend(style.background, dot_color, policy.status_tint_opacity)
            )
        if len(day.record_types) == 1:
            (record,) = day.record_types
            override = (
                policy.best_record
                if record is ReferenceType.BEST
                else policy.worst_record
            )
            style = override.apply_to(style)
        return style

    def _emoji_fields(self, fields: Iterable[FieldData]) -> tuple[FieldData, ...]:
        candidates = (
            item
            for item in fields
            if not item.is_core and item.show_in_calendar and item.emoji is not None
        )
        ordered = sorted(candidates, key=lambda item: item.sort_order)
        return tuple(ordered[: self._max_emojis])

    @staticmethod
    def _emojis(
        day: DayData, emoji_fields: Sequence[FieldData]
    ) -> tuple[str | None, ...]:
        def has_value(item: FieldData) -> bool:
            value = day.values.get(item.id)
            return value is not None and (value.normalized_value or 0) > 0

        return tuple(item.emoji if has_value(item) else None for item in emoji_fields)

    @staticmethod
    def _has_comment(day: DayData, fields: Mapping[UUID, FieldData]) -> bool:
        """A text answer exists for a text field that is shown in the calendar."""
        return any(
            (item := fields.get(field_id)) is not None
            and item.is_text
            and item.show_in_calendar
            for field_id in day.values
        )

    def _state_color(self, day: DayData, core: FieldData | None) -> str | None:
        if core is None or core.state_palette is None:
            return None
        value = day.values.get(core.id)
        if value is None or value.normalized_value is None:
            return None
        return _palette_color(value.normalized_value, core.state_palette)

    @staticmethod
    def _day_info(
        style: DayStyle,
        *,
        dot_color: str | None = None,
        dot_stroke_color: str | None = None,
        emojis: tuple[str | None, ...] = (),
        has_events: bool = False,
    ) -> DayInfo:
        return DayInfo(
            background=style.background,
            text_color=style.text_color,
            border_color=style.border_color,
            border_width=style.border_width,
            dot_color=dot_color,
            dot_style=style.dot_style,
            dot_stroke=style.dot_stroke if dot_stroke_color is not None else None,
            dot_stroke_color=dot_stroke_color,
            emojis=emojis,
            has_events=has_events,
        )


class MonthCalendarVisualization:
    kind = VisualizationKind.MONTH_CALENDAR

    def __init__(self, theme: CalendarTheme) -> None:
        self._renderer = CalendarRenderer(theme.renderer)
        self._mapper = MonthCalendarMapper(theme, len(theme.renderer.emoji.positions))

    def render(self, request: object) -> RenderedImage:
        if not isinstance(request, MonthCalendarRequest):
            raise TypeError(
                "Month calendar visualization requires MonthCalendarRequest"
            )
        return RenderedImage(
            data=self._renderer.render_calendar(
                year=request.month.year,
                month=request.month.month,
                day_data=self._mapper.map(request),
            ),
            filename=f"mood-calendar-{request.month:%Y-%m}.png",
        )


class MonthCalendarImageService:
    def __init__(self, theme: CalendarTheme | None = None) -> None:
        visualization = MonthCalendarVisualization(theme or CalendarTheme.default())
        self._orchestrator = RenderOrchestrator((visualization,))

    def render(self, data: MonthCalendar) -> BufferedInputFile:
        image = self._orchestrator.render(
            MonthCalendarRequest(data.month, _to_visualization_data(data))
        )
        return BufferedInputFile(image.data, filename=image.filename)


def _to_visualization_data(source: MonthCalendar) -> DiaryVisualizationData:
    records: dict[UUID, set[ReferenceType]] = {}
    if source.references is not None:
        for day_id, reference_type in (
            (source.references.best_day_id, ReferenceType.BEST),
            (source.references.worst_day_id, ReferenceType.WORST),
        ):
            if day_id is not None:
                records.setdefault(day_id, set()).add(reference_type)
    return DiaryVisualizationData(
        days=tuple(
            DayData(
                date=day.date,
                status=day.status,
                record_types=frozenset(records.get(day.id, set())),
                values={
                    field_id: DayValueData(answer.normalized_value)
                    for field_id, answer in day.response.answers.items()
                },
            )
            for day in source.days
        ),
        fields=tuple(
            _field_data(item, placement)
            for item in source.fields
            if (placement := source.placements.get(item.id)) is not None
            and placement.deleted_at is None
        ),
        event_dates=source.event_dates,
    )


def _field_data(item: Field, placement: QuestionnaireField) -> FieldData:
    palette = item.display_config.state_palette
    return FieldData(
        id=item.id,
        is_core=placement.role is QuestionnaireFieldRole.DAY_STATE,
        is_text=item.current_version.type is FieldType.TEXT,
        sort_order=placement.sort_order,
        emoji=item.display_config.emoji,
        show_in_calendar=item.display_config.show_in_calendar,
        state_palette=None
        if palette is None
        else (palette.minimum, palette.middle, palette.maximum),
    )


def _palette_color(value: float, palette: tuple[str, str, str]) -> str:
    start, end, fraction = (
        (palette[0], palette[1], value * 2)
        if value <= 0.5
        else (palette[1], palette[2], (value - 0.5) * 2)
    )
    return _blend(start, end, fraction)


def _blend(background: str, foreground: str, opacity: float) -> str:
    first = tuple(int(background[index : index + 2], 16) for index in (1, 3, 5))
    second = tuple(int(foreground[index : index + 2], 16) for index in (1, 3, 5))
    return "#" + "".join(
        f"{round(left * (1 - opacity) + right * opacity):02X}"
        for left, right in zip(first, second, strict=True)
    )
