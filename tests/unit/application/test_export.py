import json
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid7

import pytest

from mood_tracker.application.contracts import export as dto
from mood_tracker.application.use_cases.export import ExportDiaryUseCase
from mood_tracker.domain.entities import FieldDefault, OrdinalOption
from mood_tracker.domain.value_objects import DateRange


@pytest.fixture
def snapshot(
    user_factory, field_factory, day_factory, event_factory, fixed_now, id_generator
):
    """Build a diary snapshot with historical versions and events."""
    user = user_factory.build()
    day = day_factory.build(user_id=user.id)
    scale = field_factory.scale(user_id=user.id)
    newer = field_factory.scale(id=scale.id, user_id=user.id, maximum=100)
    sleep = field_factory.ordinal(
        user_id=user.id,
        name="Сон",
        options=(
            OrdinalOption(0, "Нет"),
            OrdinalOption(1, "Да"),
            OrdinalOption(2, "Да"),
        ),
    )
    text = field_factory.text(user_id=user.id)
    other = field_factory.text(user_id=user.id)
    skip = field_factory.text(user_id=user.id, name="Пропуск")
    fields = (newer, sleep, text, other, skip)
    now = fixed_now

    def answer(f, value):
        """Build a versioned answer with its normalized value."""
        v = f.current_version
        normalized = v.validate_value(value)
        return dto.ExportAnswer(
            id_generator.new(),
            f.id,
            v.id,
            value,
            Decimal(str(normalized)) if normalized is not None else None,
            now,
            now,
        )

    answers = (
        answer(scale, 8),
        answer(sleep, 2),
        answer(text, "текст\n🙂"),
        answer(other, "другой"),
    )
    progress = (
        dto.ExportProgress(id_generator.new(), skip.id, skip.current_version_id, True),
    )
    events = []
    for hour in (5, 6):
        event = event_factory.build(
            user_id=user.id,
            occurred_at=datetime(2026, 11, 1, hour, 30, tzinfo=UTC),
            timezone="America/New_York",
        )
        events.append(
            dto.ExportEvent(
                event.id,
                event.status,
                None,
                now,
                now,
                (answer(newer, 75),),
                (),
                event.occurred_at,
                event.occurred_timezone.name,
            )
        )
    return dto.ExportData(
        dto.ExportProfile(user.timezone.name, False, (), now, now),
        tuple(
            dto.ExportField(
                f.id,
                f.name,
                f.current_version_id,
                f.display_config,
                FieldDefault("нет") if f == skip else None,
                now,
                now,
            )
            for f in fields
        ),
        tuple(f.current_version for f in (scale, *fields)),
        (
            dto.ExportDay(
                day.id, day.status, None, now, now, answers, progress, day.date
            ),
        ),
        tuple(events),
    )


async def test_compact_history(snapshot, clock):
    """Render historical answers and distinguish repeated local times."""
    repo = AsyncMock()
    repo.read.return_value = snapshot
    result = await ExportDiaryUseCase(repo, clock).execute(
        dto.ExportDiaryCommand(uuid7(), dto.ExportFormat.COMPACT)
    )
    archive = json.loads(result.content)
    assert archive["fields"]["Состояние (0–10)"]["max"] == 10
    day, event_day = archive["timeline"]
    assert day["day"]["answers"] == {
        "Состояние (0–10)": 8,
        "Сон": "Да (значение 2)",
        "Комментарий": "текст\n🙂",
        "Комментарий (2)": "другой",
        "Пропуск": None,
    }
    assert event_day["day"] is None
    assert {e["time"] for e in event_day["events"]} == {
        "01:30:00-04:00",
        "01:30:00-05:00",
    }
    assert event_day["events"][0]["answers"] == {"Состояние (0–100)": 75}
    assert str(snapshot.days[0].id) not in result.content.decode()
    assert result.draft_days == 1 and result.events == 2


@pytest.mark.parametrize(
    "period", [None, DateRange(date(2025, 1, 1), date(2026, 12, 1))]
)
async def test_full(snapshot, clock, period):
    """Keep record identities and omit global settings for a date range."""
    repo = AsyncMock()
    repo.read.return_value = snapshot
    owner = uuid7()
    result = await ExportDiaryUseCase(repo, clock).execute(
        dto.ExportDiaryCommand(owner, dto.ExportFormat.FULL, period)
    )
    repo.read.assert_awaited_once_with(owner, period)
    archive = json.loads(result.content)
    assert archive["days"][0]["id"] == str(snapshot.days[0].id)
    assert archive["days"][0]["answers"][0]["normalized_value"] == 0.8
    assert ("profile" in archive) == (period is None)
    if period is None:
        assert archive["fields"][-1]["default_config"] == {"value": "нет"}
    else:
        assert "default_config" not in archive["fields"][-1]


def test_invalid_range():
    """Reject a range whose end precedes its start."""
    with pytest.raises(ValueError):
        DateRange(date(2026, 1, 2), date(2026, 1, 1))


async def test_serialization_preserves_json_types_and_optional_fields(snapshot, clock):
    """Keep numeric, time, role, and null representations in JSON."""
    data = replace(
        snapshot,
        notifications=dto.ExportNotifications(
            True,
            time(20, 0),
            timedelta(minutes=30),
            3,
            datetime(2025, 1, 2, tzinfo=UTC),
            datetime(2025, 1, 2, tzinfo=UTC),
        ),
        questionnaire_fields=(
            dto.ExportPlacement(
                uuid7(),
                uuid7(),
                snapshot.fields[0].id,
                0,
                True,
                True,
                "day_state",
                None,
            ),
        ),
    )
    repo = AsyncMock()
    repo.read.return_value = data
    use_case = ExportDiaryUseCase(repo, clock)
    full = json.loads(
        (
            await use_case.execute(
                dto.ExportDiaryCommand(uuid7(), dto.ExportFormat.FULL)
            )
        ).content
    )
    assert full["metadata"]["exported_at"].endswith("Z")
    assert full["metadata"]["date_from"] is None
    assert full["notifications"]["repeat_interval"] == 1800.0
    assert isinstance(full["notifications"]["repeat_interval"], float)
    assert full["notifications"]["reminder_time"] == "20:00:00"
    assert full["days"][0]["completed_at"] is None
    assert full["days"][0]["answers"][0]["normalized_value"] == 0.8
    assert full["field_versions"][0]["config"] == {"min": 0, "max": 10}
    assert any(
        v["type"] == "text" and v["config"] == {} for v in full["field_versions"]
    )
    compact = json.loads(
        (
            await use_case.execute(
                dto.ExportDiaryCommand(uuid7(), dto.ExportFormat.COMPACT)
            )
        ).content
    )
    assert compact["fields"]["Состояние (0–10)"]["roles"] == ["day_state"]
    assert compact["timeline"][1]["events"][0]["timezone"] == "America/New_York"
    assert compact["timeline"][0]["day"]["answers"]["Пропуск"] is None
