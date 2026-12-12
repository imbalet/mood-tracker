from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PIL import Image

from mood_tracker.application.contracts.calendar import MonthCalendar
from mood_tracker.domain.entities import FieldDisplayConfig, ReferenceDays, StatePalette
from mood_tracker.domain.entities.questionnaire import QuestionnaireField
from mood_tracker.domain.enums import DayStatus, QuestionnaireFieldRole
from mood_tracker.presentation.rendering.calendar.month import (
    MonthCalendarImageService,
    MonthCalendarMapper,
    MonthCalendarRequest,
    _to_visualization_data,
)
from mood_tracker.presentation.rendering.calendar.renderer import (
    CalendarRenderer,
    Config,
    DayInfo,
    DayNumber,
    Emoji,
)
from mood_tracker.presentation.rendering.calendar.theme import CalendarTheme
from mood_tracker.presentation.rendering.calendar.typography import (
    CalendarText,
    TextRun,
    split_runs,
)


def test_month_calendar_renders_a_png_with_state_color(
    day_factory, field_factory
) -> None:
    state = field_factory.scale(
        is_core=True,
        minimum=0,
        maximum=2,
        display_config=FieldDisplayConfig(
            state_palette=StatePalette("#112233", "#445566", "#778899")
        ),
    )
    day = day_factory.build(day_date=date(2025, 2, 3), status=DayStatus.COMPLETE)
    day.save_value(state.current_version, 0)

    image_file = MonthCalendarImageService().render(
        MonthCalendar(
            month=date(2025, 2, 1),
            days=(day,),
            fields=(state,),
            references=None,
            placements={
                state.id: QuestionnaireField(
                    state.id, 0, role=QuestionnaireFieldRole.DAY_STATE
                )
            },
        )
    )
    opened = Image.open(BytesIO(image_file.data))

    assert opened.format == "PNG"
    assert (17, 34, 51) in opened.convert("RGB").get_flattened_data()


def test_mapper_builds_visual_info_for_every_day_of_the_month(
    day_factory, field_factory
) -> None:
    state = field_factory.scale(is_core=True)
    day = day_factory.build(day_date=date(2025, 2, 3))
    source = MonthCalendar(
        month=date(2025, 2, 1), days=(day,), fields=(state,), references=None
    )
    theme = CalendarTheme.default()

    result = MonthCalendarMapper(theme, len(theme.renderer.emoji.positions)).map(
        MonthCalendarRequest(source.month, _to_visualization_data(source))
    )

    assert set(result) == set(range(1, 29))


def test_current_best_and_worst_on_one_day_do_not_draw_a_record_border(
    day_factory, field_factory
) -> None:
    state = field_factory.scale(is_core=True)
    day = day_factory.build(day_date=date(2025, 2, 3))
    source = MonthCalendar(
        month=date(2025, 2, 1),
        days=(day,),
        fields=(state,),
        references=ReferenceDays(uuid4(), best_day_id=day.id, worst_day_id=day.id),
    )
    theme = CalendarTheme.default()

    result = MonthCalendarMapper(theme, len(theme.renderer.emoji.positions)).map(
        MonthCalendarRequest(source.month, _to_visualization_data(source))
    )

    assert result[3].border_color is None


def test_field_emoji_keeps_its_slot_when_an_earlier_field_is_empty(
    day_factory, field_factory
) -> None:
    hydration = field_factory.ordinal(
        sort_order=0,
        display_config=FieldDisplayConfig(emoji="A"),
    )
    exercise = field_factory.ordinal(
        sort_order=1,
        display_config=FieldDisplayConfig(emoji="B"),
    )
    day = day_factory.build(day_date=date(2025, 2, 3))
    day.save_value(hydration.current_version, 0)
    day.save_value(exercise.current_version, 2)
    source = MonthCalendar(
        month=date(2025, 2, 1),
        days=(day,),
        fields=(hydration, exercise),
        references=None,
        placements={
            hydration.id: QuestionnaireField(hydration.id, 0),
            exercise.id: QuestionnaireField(exercise.id, 1),
        },
    )
    theme = CalendarTheme.default()

    result = MonthCalendarMapper(theme, len(theme.renderer.emoji.positions)).map(
        MonthCalendarRequest(source.month, _to_visualization_data(source))
    )

    assert result[3].emojis == (None, "B")


def test_soft_deleted_field_is_not_in_calendar_data(day_factory, field_factory) -> None:
    field = field_factory.ordinal(display_config=FieldDisplayConfig(emoji="A"))
    day = day_factory.build(day_date=date(2025, 2, 3))
    day.save_value(field.current_version, 1)
    source = MonthCalendar(
        month=date(2025, 2, 1),
        days=(day,),
        fields=(field,),
        references=None,
        placements={
            field.id: QuestionnaireField(
                field.id, 0, deleted_at=datetime(2025, 1, 1, tzinfo=UTC)
            )
        },
    )
    theme = CalendarTheme.default()

    result = MonthCalendarMapper(theme, len(theme.renderer.emoji.positions)).map(
        MonthCalendarRequest(source.month, _to_visualization_data(source))
    )

    assert result[3].emojis == ()


def test_renderer_keeps_day_number_and_emoji_grid_configuration() -> None:
    renderer = CalendarRenderer(
        Config(
            day_number=DayNumber(position=(2, 0)),
            emoji=Emoji(positions=((0, 1), (2, 2)), gap=3),
        )
    )
    day_data = {day: DayInfo() for day in range(1, 29)}
    day_data[1] = DayInfo(dot_color="#336699", dot_style="hatched", emojis=("A", "B"))

    image = Image.open(
        BytesIO(renderer.render_calendar(year=2025, month=2, day_data=day_data))
    )

    assert image.format == "PNG"
    card_x, card_y = 30 + 5 * 106, 30 + 58 + 12 + 28 + 10
    background = image.convert("RGB").getpixel((card_x + 5, card_y + 5))
    for x, y in ((0, 2), (1, 0), (2, 2)):
        crop = image.convert("RGB").crop(
            (
                card_x + x * 32,
                card_y + y * 32,
                card_x + (x + 1) * 32,
                card_y + (y + 1) * 32,
            )
        )
        assert any(pixel != background for pixel in crop.get_flattened_data())


def test_renderer_preserves_text_and_emoji_in_slots() -> None:
    renderer = CalendarRenderer()
    empty = {day: DayInfo() for day in range(1, 29)}
    mixed = dict(empty)
    mixed[1] = DayInfo(emojis=("ABC", "кофе", "😀👍", "💧", "🔪"))
    blank_image = Image.open(
        BytesIO(renderer.render_calendar(year=2025, month=2, day_data=empty))
    ).convert("RGB")
    image = Image.open(
        BytesIO(renderer.render_calendar(year=2025, month=2, day_data=mixed))
    ).convert("RGB")
    # February 1 is in column six; each value changes its reserved slot.
    card_x, card_y = 30 + 5 * 106, 30 + 58 + 12 + 28 + 10
    for x, y in ((2, 0), (2, 1), (0, 2), (1, 2), (2, 2)):
        bounds = (
            card_x + x * 32,
            card_y + y * 32,
            card_x + (x + 1) * 32,
            card_y + (y + 1) * 32,
        )
        assert image.crop(bounds).tobytes() != blank_image.crop(bounds).tobytes()


def test_renderer_preserves_six_week_rows_and_validates_days() -> None:
    renderer = CalendarRenderer()
    data = {day: DayInfo() for day in range(1, 32)}
    image = Image.open(
        BytesIO(renderer.render_calendar(year=2025, month=3, day_data=data))
    )
    assert image.size == (792, 794)
    with pytest.raises(ValueError, match="every real day"):
        renderer.render_calendar(year=2025, month=3, day_data={})


def test_text_splits_graphemes_and_preserves_numbers() -> None:
    config = Config()
    text = CalendarText(config.header.font_path, config.emoji.font_path, 22)
    assert split_runs("2025 ABC💧👩‍💻 кофе", text.emoji_font) == [
        TextRun("2025 ABC", False),
        TextRun("💧👩‍💻", True),
        TextRun(" кофе", False),
    ]
    inter = config.header.font_path.parent / "InterVariable.ttf"
    text = CalendarText(inter, config.emoji.font_path, 22)
    assert split_runs("❤️☀️💧1️⃣", text.emoji_font, text.font) == [
        TextRun("❤️☀️", False),
        TextRun("💧1️⃣", True),
    ]


def test_text_supports_multiline_field_values() -> None:
    renderer = CalendarRenderer()
    values = {day: DayInfo() for day in range(1, 29)}
    values[1] = DayInfo(emojis=("кофе\n💧",))
    result = renderer.render_calendar(year=2025, month=2, day_data=values)
    assert Image.open(BytesIO(result)).format == "PNG"


def test_parallel_calendar_renders_match_independent_serial_renders() -> None:
    renderer = CalendarRenderer()
    days = [
        {day: DayInfo(emojis=(emoji,), dot_color=color) for day in range(1, 29)}
        for emoji, color in (
            ("💧", "#77aaff"),
            ("🔪", "#aa7777"),
            ("💀", "#aaaaaa"),
            ("🍺", "#ffcc77"),
        )
    ]

    def render(data: dict[int, DayInfo]) -> bytes:
        return renderer.render_calendar(year=2025, month=2, day_data=data)

    expected = list(map(render, days))
    with ThreadPoolExecutor(max_workers=4) as executor:
        actual = list(executor.map(render, days))
    assert len(set(expected)) == len(days)
    assert actual == expected


def test_variable_font_weight_affects_typography() -> None:
    font = Config().header.font_path.parent / "InterVariable.ttf"
    emoji = Config().emoji.font_path
    regular = CalendarText(font, emoji, 22, 400)
    bold = CalendarText(font, emoji, 22, 700)
    assert regular.font.getlength("12") != bold.font.getlength("12")


def test_calendar_respects_custom_status_position_and_record_border() -> None:
    config = Config()
    config.status_dot.position = (2, 1)
    values = {day: DayInfo() for day in range(1, 29)}
    values[1] = DayInfo(dot_color="#1258ab", border_color="#fe0000", border_width=3)
    image = Image.open(
        BytesIO(
            CalendarRenderer(config).render_calendar(
                year=2025, month=2, day_data=values
            )
        )
    ).convert("RGB")
    card_x, card_y = 30 + 5 * 106, 30 + 58 + 12 + 28 + 10
    assert image.getpixel((card_x + 48, card_y + 80)) == (18, 88, 171)
    assert image.getpixel((card_x + 48, card_y)) == (254, 0, 0)


def test_calendar_rejects_too_many_emoji_slots() -> None:
    values = {day: DayInfo() for day in range(1, 29)}
    values[1] = DayInfo(emojis=("a", "b", "c", "d", "e", "f"))
    with pytest.raises(ValueError, match="Too many emojis"):
        CalendarRenderer().render_calendar(year=2025, month=2, day_data=values)


def test_text_uses_fallback_font_for_missing_graphemes(monkeypatch) -> None:
    config = Config()
    inter = config.header.font_path.parent / "InterVariable.ttf"
    font = CalendarText(inter, config.emoji.font_path, 22)
    font._fontconfig = "/usr/bin/fc-match"
    monkeypatch.setattr(
        "mood_tracker.presentation.rendering.calendar.typography.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0, stdout=str(config.header.font_path)
        ),
    )
    # This character is absent in Inter but available in the bundled Noto Sans.
    runs = font._text_runs("AŉB")
    assert runs == [
        TextRun("A", False),
        TextRun("ŉ", False, config.header.font_path),
        TextRun("B", False),
    ]
    image = Image.new("RGB", (200, 80), "white")
    font.draw_centered(image, "AŉB", 100, 40, "black")
    assert any(pixel != (255, 255, 255) for pixel in image.get_flattened_data())
