import calendar
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache, partial
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image, ImageChops, ImageColor, ImageDraw

from mood_tracker.presentation.rendering.calendar.layout import Box, Placed, column, row
from mood_tracker.presentation.rendering.calendar.typography import CalendarText

type XYPair = tuple[int, int]
DotStyle = Literal["solid", "hatched"]
DotStroke = Literal["solid", "dashed"]
_FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"


@dataclass(slots=True)
class Constants:
    """Localized labels rendered in the calendar header and weekday row."""

    weekdays: tuple[str, ...] = ("ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС")
    months: Mapping[int, str] = field(
        default_factory=lambda: {
            1: "Январь",
            2: "Февраль",
            3: "Март",
            4: "Апрель",
            5: "Май",
            6: "Июнь",
            7: "Июль",
            8: "Август",
            9: "Сентябрь",
            10: "Октябрь",
            11: "Ноябрь",
            12: "Декабрь",
        }
    )


@dataclass(slots=True)
class Header:
    height: int = 58
    radius: int = 14
    background: str = "#EAEFF5"
    text_color: str = "#1C2430"
    font_path: Path = _FONT_DIR / "NotoSans-Regular.ttf"
    font_size: int = 20
    font_weight: int = 700
    padding: XYPair = (0, 18)


@dataclass(slots=True)
class Weekday:
    """Shared geometry of weekday labels and day cards."""

    text_color: str = "#7A828E"
    font_size: int = 12
    font_weight: int = 600
    weekday_name_height: int = 28
    card_size: int = 96
    grid_gap: int = 10
    card_radius: int = 12
    day_number_size: int = 15
    grid_size: XYPair = (3, 3)  # (rows, columns) inside one day card
    grid_anchors: tuple[str, str, str] = ("16.6667%", "50%", "83.3333%")
    # Percentage anchor for each row and column of the card grid.


@dataclass(slots=True)
class DayNumber:
    """Position of the numeric day label in the card grid."""

    position: XYPair = (0, 0)


@dataclass(slots=True)
class StatusDot:
    """Size, position and outline geometry of the core-state marker."""

    size: int = 40
    position: XYPair = (1, 1)
    stroke_width: int = 3  # drawn inside the dot radius, the size stays the same
    stroke_dashes: int = 14  # number of dashes of a "dashed" outline


@dataclass(slots=True)
class EventMarker:
    """Small dot telling that the date has at least one event."""

    position: XYPair = (0, 1)  # between the day number and the first emoji
    size: int = 8
    color: str = "#7A828E"


@dataclass(slots=True)
class Emoji:
    """Slots and typography for non-core field emoji."""

    positions: tuple[XYPair, ...] = ((0, 2), (1, 2), (2, 0), (2, 1), (2, 2))
    font_path: Path = _FONT_DIR / "NotoColorEmoji.ttf"
    size: int = 22
    gap: int = 0


@dataclass(slots=True)
class Config:
    """Renderer-only layout and typography configuration."""

    constants: Constants = field(default_factory=Constants)
    header: Header = field(default_factory=Header)
    weekday: Weekday = field(default_factory=Weekday)
    day_number: DayNumber = field(default_factory=DayNumber)
    status_dot: StatusDot = field(default_factory=StatusDot)
    event_marker: EventMarker = field(default_factory=EventMarker)
    emoji: Emoji = field(default_factory=Emoji)
    first_weekday: calendar.Day = calendar.Day.MONDAY
    background: str = "#FFFFFF"
    outer_padding: int = 30
    content_gap: int = 12

    @property
    def calendar_width(self) -> int:
        columns = len(self.constants.weekdays)
        return self.weekday.card_size * columns + self.weekday.grid_gap * max(
            columns - 1, 0
        )

    @property
    def root_width(self) -> int:
        return self.calendar_width + self.outer_padding * 2


@dataclass(frozen=True, slots=True)
class DayInfo:
    """Fully resolved appearance of a real calendar date."""

    background: str = "#F7F8FA"
    text_color: str = "#22252A"
    border_color: str | None = None
    border_width: float = 1.5
    dot_color: str | None = None
    dot_style: DotStyle = "solid"
    dot_stroke: DotStroke | None = None
    # `None` preserves a field's reserved emoji slot when it has no value today.
    emojis: tuple[str | None, ...] = ()
    dot_stroke_color: str | None = None
    has_events: bool = False

    def __post_init__(self) -> None:
        if self.border_width <= 0:
            raise ValueError("border_width must be positive")
        if self.dot_style not in ("solid", "hatched"):
            raise ValueError(f"Unknown dot style: {self.dot_style!r}")
        if self.dot_stroke not in (None, "solid", "dashed"):
            raise ValueError(f"Unknown dot stroke: {self.dot_stroke!r}")
        if self.dot_stroke is not None and self.dot_stroke_color is None:
            raise ValueError("dot_stroke requires dot_stroke_color")


def _png_from_alpha(alpha: Image.Image, color: str, size: int) -> bytes:
    """Fill the alpha mask with one color, downscale it and encode as PNG."""
    image = Image.new("RGBA", alpha.size, (*ImageColor.getrgb(color), 255))
    image.putalpha(alpha)
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    with BytesIO() as output:
        image.save(output, "PNG")
        return output.getvalue()


@lru_cache(maxsize=128)
def _hatched_dot(color: str, size: int) -> bytes:
    render_size = size * 4
    mask = Image.new("L", (render_size, render_size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((4, 4, render_size - 5, render_size - 5), fill=255)
    hatch = Image.new("L", (render_size, render_size), 0)
    hatch_draw = ImageDraw.Draw(hatch)
    for x in range(-render_size, render_size * 2, 40):
        hatch_draw.line((x, render_size, x + render_size, 0), fill=255, width=8)
    alpha = ImageChops.multiply(mask, hatch)
    draw = ImageDraw.Draw(alpha)
    draw.ellipse((4, 4, render_size - 5, render_size - 5), outline=255, width=4)
    return _png_from_alpha(alpha, color, size)


@lru_cache(maxsize=128)
def _dot_ring(
    color: str, size: int, width: int, stroke: DotStroke, dashes: int
) -> bytes:
    """Outline that follows the dot edge from the inside: solid or dashed."""
    scale = 4
    render_size = size * scale
    bbox = (0, 0, render_size - 1, render_size - 1)
    line_width = width * scale
    alpha = Image.new("L", (render_size, render_size), 0)
    draw = ImageDraw.Draw(alpha)
    if stroke == "solid":
        draw.ellipse(bbox, outline=255, width=line_width)
    else:
        step = 360 / dashes
        for index in range(dashes):
            start = index * step
            draw.arc(bbox, start, start + step * 0.55, fill=255, width=line_width)
    return _png_from_alpha(alpha, color, size)


def _paint_text(
    font: CalendarText,
    text: str,
    position: XYPair,
    color: str,
    image: Image.Image,
    x: int,
    y: int,
) -> None:
    font.draw_centered(image, text, x + position[0], y + position[1], color)


class CalendarRenderer:
    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()

    def render_calendar(
        self, *, year: int, month: int, day_data: Mapping[int, DayInfo]
    ) -> bytes:
        self._validate_days(year, month, day_data)
        config = self.config
        weekday = config.weekday
        header_font = CalendarText(
            config.header.font_path,
            config.emoji.font_path,
            config.header.font_size,
            config.header.font_weight,
        )
        weekday_font = CalendarText(
            _FONT_DIR / "InterVariable.ttf",
            config.emoji.font_path,
            weekday.font_size,
            weekday.font_weight,
        )
        day_font = CalendarText(
            _FONT_DIR / "InterVariable.ttf",
            config.emoji.font_path,
            weekday.day_number_size,
            400,
        )
        emoji_font = CalendarText(
            _FONT_DIR / "InterVariable.ttf", config.emoji.font_path, config.emoji.size
        )
        title = f"{config.constants.months[month]} {year}"
        title_width = round(header_font.font.getlength(title))
        header_width = title_width + 2 * config.header.padding[1]
        header = Box(
            header_width,
            config.header.height,
            background=config.header.background,
            radius=config.header.radius,
            paint=lambda image, x, y: header_font.draw_centered(
                image,
                title,
                x + header_width // 2,
                y + config.header.height // 2,
                config.header.text_color,
            ),
        )
        names = row(
            [
                Box(
                    weekday.card_size,
                    weekday.weekday_name_height,
                    paint=partial(
                        _paint_text,
                        weekday_font,
                        name,
                        (weekday.card_size // 2, weekday.weekday_name_height // 2),
                        weekday.text_color,
                    ),
                )
                for name in config.constants.weekdays
            ],
            weekday.grid_gap,
        )
        weeks = calendar.Calendar(config.first_weekday).monthdayscalendar(year, month)
        weeks.extend([[0] * 7 for _ in range(6 - len(weeks))])
        week_rows = [
            row(
                [
                    self._day_card(day, day_data[day], day_font, emoji_font)
                    if day
                    else Box(weekday.card_size, weekday.card_size)
                    for day in week
                ],
                weekday.grid_gap,
            )
            for week in weeks
        ]
        grid = column([names, *week_rows], weekday.grid_gap)
        content = column([header, grid], config.content_gap)
        root = Box(
            config.root_width,
            content.height + 2 * config.outer_padding,
            children=(Placed(content, config.outer_padding, config.outer_padding),),
            background=config.background,
        )
        image = Image.new("RGB", (root.width, root.height), config.background)
        root.draw(image)
        with BytesIO() as output:
            image.save(output, format="PNG")
            return output.getvalue()

    def _validate_days(
        self, year: int, month: int, data: Mapping[int, DayInfo]
    ) -> None:
        expected = set(range(1, calendar.monthrange(year, month)[1] + 1))
        if set(data) != expected:
            raise ValueError("day_data must contain every real day of the month")
        if any(not isinstance(info, DayInfo) for info in data.values()):
            raise TypeError("day_data values must be DayInfo")
        if len(self.config.constants.weekdays) != 7:
            raise ValueError("Exactly seven weekday names are required")

    def _center(self, position: XYPair) -> XYPair:
        row_index, column_index = position
        rows, columns = self.config.weekday.grid_size
        if not 0 <= row_index < rows or not 0 <= column_index < columns:
            raise ValueError(f"Position {position!r} is outside {rows}x{columns}")
        anchors = self.config.weekday.grid_anchors
        if len(anchors) < max(rows, columns):
            raise ValueError(
                "grid_anchors must cover every configured grid row and column"
            )
        size = self.config.weekday.card_size
        return (
            round(size * float(anchors[column_index].removesuffix("%")) / 100),
            round(size * float(anchors[row_index].removesuffix("%")) / 100),
        )

    def _day_card(
        self, day: int, info: DayInfo, day_font: CalendarText, emoji_font: CalendarText
    ) -> Box:
        config = self.config
        size = config.weekday.card_size
        if len(info.emojis) > len(config.emoji.positions):
            raise ValueError("Too many emojis for the configured calendar card")
        number_x, number_y = self._center(config.day_number.position)
        children: list[Placed] = [
            Placed(
                Box(
                    size,
                    size,
                    paint=lambda image, x, y: day_font.draw_centered(
                        image, str(day), x + number_x, y + number_y, info.text_color
                    ),
                )
            )
        ]
        if info.dot_color is not None:
            dot_x, dot_y = self._center(config.status_dot.position)
            dot_size = config.status_dot.size

            def paint_dot(image: Image.Image, x: int, y: int) -> None:
                left, top = x + dot_x - dot_size // 2, y + dot_y - dot_size // 2
                if info.dot_style == "solid":
                    ImageDraw.Draw(image).ellipse(
                        (left, top, left + dot_size - 1, top + dot_size - 1),
                        fill=info.dot_color,
                    )
                else:
                    with Image.open(
                        BytesIO(_hatched_dot(info.dot_color or "#000000", dot_size))
                    ) as dot:
                        image.paste(dot, (left, top), dot)
                if info.dot_stroke is not None and info.dot_stroke_color is not None:
                    png = _dot_ring(
                        info.dot_stroke_color,
                        dot_size,
                        config.status_dot.stroke_width,
                        info.dot_stroke,
                        config.status_dot.stroke_dashes,
                    )
                    with Image.open(BytesIO(png)) as ring:
                        image.paste(ring, (left, top), ring)

            children.append(Placed(Box(size, size, paint=paint_dot)))
        if info.has_events:
            event_x, event_y = self._center(config.event_marker.position)
            marker_size = config.event_marker.size

            def paint_event(image: Image.Image, x: int, y: int) -> None:
                left, top = (
                    x + event_x - marker_size // 2,
                    y + event_y - marker_size // 2,
                )
                ImageDraw.Draw(image).ellipse(
                    (left, top, left + marker_size - 1, top + marker_size - 1),
                    fill=config.event_marker.color,
                )

            children.append(Placed(Box(size, size, paint=paint_event)))
        rows, columns = config.weekday.grid_size
        slot_width, slot_height = size // columns, size // rows
        for value, position in zip(info.emojis, config.emoji.positions):
            # Validate reserved empty slots too, just as the old renderer did.
            self._center(position)
            if value is not None:
                r, c = position
                x = c * (slot_width + config.emoji.gap) + slot_width // 2
                y = r * (slot_height + config.emoji.gap) + slot_height // 2
                children.append(
                    Placed(
                        Box(
                            size,
                            size,
                            paint=partial(
                                _paint_text, emoji_font, value, (x, y), "#000000"
                            ),
                        )
                    )
                )
        return Box(
            size,
            size,
            tuple(children),
            background=info.background,
            radius=config.weekday.card_radius,
            border=info.border_color,
            border_width=info.border_width,
        )

    def render_to_file(
        self,
        path: str | Path,
        *,
        year: int,
        month: int,
        day_data: Mapping[int, DayInfo],
    ) -> Path:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(
            self.render_calendar(year=year, month=month, day_data=day_data)
        )
        return output
