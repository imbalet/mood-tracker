import json
import os
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid7

from sqlalchemy import select

from mood_tracker.application.contracts.export import (
    ExportDiaryCommand,
    ExportFormat,
)
from mood_tracker.application.contracts.users import RegisterUser
from mood_tracker.application.use_cases import RegisterUserUseCase
from mood_tracker.application.use_cases.export import ExportDiaryUseCase
from mood_tracker.domain.value_objects import DateRange, UserTimezone
from mood_tracker.infrastructure.db.models import (
    DayFieldProgressOrm,
    DayOrm,
    DayReferenceOrm,
    DayValueOrm,
    EventOrm,
    EventValueOrm,
    FieldOrm,
    FieldVersionOrm,
    NotificationSettingsOrm,
    QuestionnaireFieldOrm,
    ReferenceStateOrm,
    UserOrm,
)
from mood_tracker.infrastructure.db.repositories.export import (
    SqlAlchemyExportRepository,
)
from mood_tracker.infrastructure.db.session import create_session_factory
from mood_tracker.infrastructure.db.uow import SqlAlchemyUnitOfWork


class Clock:
    """Provide a deterministic instant for integration tests."""

    def now(self):
        """Return the fixed integration-test instant."""
        return datetime(2026, 12, 24, tzinfo=UTC)


class Ids:
    """Generate identifiers for integration-test aggregates."""

    def new(self):
        """Generate a UUID for a new aggregate."""
        return uuid7()


async def test_export_is_owner_scoped_and_uses_event_local_date():
    """Export only owned records and filter events by their local date."""
    engine, factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        register = RegisterUserUseCase(SqlAlchemyUnitOfWork(factory), Clock(), Ids())
        owner = await register.execute(
            RegisterUser(83725101, UserTimezone("Europe/Moscow"))
        )
        other = await register.execute(RegisterUser(83725102, UserTimezone("UTC")))
        day_id, event_id, foreign_id = uuid7(), uuid7(), uuid7()
        async with factory.begin() as session:
            field, placement = (
                await session.execute(
                    select(FieldOrm, QuestionnaireFieldOrm)
                    .join(
                        QuestionnaireFieldOrm,
                        QuestionnaireFieldOrm.field_id == FieldOrm.id,
                    )
                    .join(
                        FieldVersionOrm,
                        FieldVersionOrm.id == FieldOrm.current_version_id,
                    )
                    .where(
                        FieldOrm.user_id == owner.id,
                        FieldVersionOrm.type == "text",
                        QuestionnaireFieldOrm.role == "ordinary",
                    )
                )
            ).one()
            placement.deleted_at = Clock().now()
            field.default_config = {"value": "пропущено"}
            session.add(
                EventOrm(
                    id=uuid7(),
                    user_id=owner.id,
                    occurred_at=Clock().now(),
                    occurred_timezone="UTC",
                    status="draft",
                    deleted_at=Clock().now(),
                )
            )
            session.add_all(
                [
                    DayOrm(
                        id=day_id,
                        user_id=owner.id,
                        date=date(2026, 12, 22),
                        status="draft",
                    ),
                    DayOrm(
                        id=foreign_id,
                        user_id=other.id,
                        date=date(2026, 12, 22),
                        status="draft",
                    ),
                    EventOrm(
                        id=event_id,
                        user_id=owner.id,
                        occurred_at=datetime(2026, 12, 21, 23, 30, tzinfo=UTC),
                        occurred_timezone="Asia/Tokyo",
                        status="draft",
                    ),
                ]
            )
            await session.flush()
            session.add(
                EventValueOrm(
                    id=uuid7(),
                    event_id=event_id,
                    field_id=field.id,
                    field_version_id=field.current_version_id,
                    value={"value": "запись"},
                )
            )
            session.add(
                DayValueOrm(
                    id=uuid7(),
                    day_id=day_id,
                    field_id=field.id,
                    field_version_id=field.current_version_id,
                    value={"value": "тест"},
                )
            )
        use_case = ExportDiaryUseCase(SqlAlchemyExportRepository(factory), Clock())
        full = json.loads(
            (
                await use_case.execute(ExportDiaryCommand(owner.id, ExportFormat.FULL))
            ).content
        )
        repeated = json.loads(
            (
                await use_case.execute(ExportDiaryCommand(owner.id, ExportFormat.FULL))
            ).content
        )
        assert repeated["days"][0]["id"] == full["days"][0]["id"]
        assert [d["id"] for d in full["days"]] == [str(day_id)]
        assert [e["id"] for e in full["events"]] == [str(event_id)]
        assert str(foreign_id) not in json.dumps(full)
        assert "telegram_id" not in full["profile"]
        assert full["events"][0]["answers"][0]["value"] == "запись"
        assert any(link["deleted_at"] for link in full["questionnaire_fields"])
        assert any(
            f["default_config"] == {"value": "пропущено"} for f in full["fields"]
        )
        assert full["days"][0]["answers"][0]["value"] == "тест"
        partial = json.loads(
            (
                await use_case.execute(
                    ExportDiaryCommand(
                        owner.id,
                        ExportFormat.FULL,
                        DateRange(date(2026, 12, 22), date(2026, 12, 22)),
                    )
                )
            ).content
        )
        assert [e["id"] for e in partial["events"]] == [str(event_id)]
        assert {v["id"] for v in partial["field_versions"]} == {
            str(field.current_version_id)
        }
        outside = json.loads(
            (
                await use_case.execute(
                    ExportDiaryCommand(
                        owner.id,
                        ExportFormat.COMPACT,
                        DateRange(date(2026, 12, 21), date(2026, 12, 21)),
                    )
                )
            ).content
        )
        assert outside["timeline"] == []
    finally:
        await engine.dispose()


async def test_full_export_is_self_contained_for_historical_user_data():
    """Preserve settings, historical versions, skips, and their references."""
    engine, factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        owner = await RegisterUserUseCase(
            SqlAlchemyUnitOfWork(factory), Clock(), Ids()
        ).execute(RegisterUser(83725103, UserTimezone("Europe/Moscow")))
        day_id, event_id, reference_id, new_version_id = (uuid7() for _ in range(4))
        async with factory.begin() as session:
            state_field = await session.scalar(
                select(FieldOrm)
                .join(
                    QuestionnaireFieldOrm, QuestionnaireFieldOrm.field_id == FieldOrm.id
                )
                .where(
                    FieldOrm.user_id == owner.id,
                    QuestionnaireFieldOrm.role == "day_state",
                )
            )
            text_field = await session.scalar(
                select(FieldOrm)
                .join(
                    FieldVersionOrm, FieldOrm.current_version_id == FieldVersionOrm.id
                )
                .where(FieldOrm.user_id == owner.id, FieldVersionOrm.type == "text")
                .order_by(FieldOrm.name)
                .limit(1)
            )
            assert state_field is not None and text_field is not None
            historical_version = state_field.current_version_id
            session.add(
                FieldVersionOrm(
                    id=new_version_id,
                    field_id=state_field.id,
                    type="scale",
                    config={"min": 0, "max": 100},
                    created_at=Clock().now(),
                )
            )
            state_field.current_version_id = new_version_id
            text_field.default_config = {"value": None}
            profile = await session.get(UserOrm, owner.id)
            settings = await session.get(NotificationSettingsOrm, owner.id)
            assert profile is not None and settings is not None
            profile.sequential_day = True
            settings.is_enabled = True
            session.add_all(
                [
                    DayOrm(
                        id=day_id,
                        user_id=owner.id,
                        date=date(2026, 12, 20),
                        status="complete",
                        completed_at=Clock().now(),
                    ),
                    EventOrm(
                        id=event_id,
                        user_id=owner.id,
                        occurred_at=datetime(2026, 12, 21, 23, 30, tzinfo=UTC),
                        occurred_timezone="Asia/Tokyo",
                        status="draft",
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    DayValueOrm(
                        id=uuid7(),
                        day_id=day_id,
                        field_id=state_field.id,
                        field_version_id=historical_version,
                        value={"value": 8},
                        normalized_value=Decimal("0.8"),
                    ),
                    DayFieldProgressOrm(
                        id=uuid7(),
                        day_id=day_id,
                        field_id=state_field.id,
                        field_version_id=historical_version,
                        skipped=False,
                    ),
                    DayFieldProgressOrm(
                        id=uuid7(),
                        day_id=day_id,
                        field_id=text_field.id,
                        field_version_id=text_field.current_version_id,
                        skipped=True,
                    ),
                    EventValueOrm(
                        id=uuid7(),
                        event_id=event_id,
                        field_id=text_field.id,
                        field_version_id=text_field.current_version_id,
                        value={"value": "Встреча"},
                    ),
                    ReferenceStateOrm(
                        user_id=owner.id, best_day_id=day_id, worst_day_id=day_id
                    ),
                    DayReferenceOrm(
                        id=reference_id,
                        user_id=owner.id,
                        day_id=day_id,
                        type="best",
                        previous_reference_day_id=None,
                        created_at=Clock().now(),
                    ),
                ]
            )
        use_case = ExportDiaryUseCase(SqlAlchemyExportRepository(factory), Clock())
        full = json.loads(
            (
                await use_case.execute(ExportDiaryCommand(owner.id, ExportFormat.FULL))
            ).content
        )
        fields = {item["id"]: item for item in full["fields"]}
        versions = {item["id"]: item for item in full["field_versions"]}
        questionnaires = {item["id"]: item for item in full["questionnaires"]}
        assert {item["kind"] for item in questionnaires.values()} == {"day", "event"}
        assert full["profile"]["timezone"] == "Europe/Moscow"
        assert full["profile"]["sequential_day"] is True
        assert full["notifications"]["is_enabled"] is True
        assert full["notifications"]["repeat_interval"] == 86400
        assert fields[str(state_field.id)]["current_version_id"] == str(new_version_id)
        assert fields[str(text_field.id)]["default_config"] == {"value": None}
        assert versions[str(historical_version)]["config"] == {"min": 0, "max": 10}
        assert versions[str(new_version_id)]["config"] == {"min": 0, "max": 100}
        assert full["days"][0]["status"] == "complete"
        assert full["days"][0]["answers"][0]["field_version_id"] == str(
            historical_version
        )
        assert any(
            p["skipped"] and p["field_id"] == str(text_field.id)
            for p in full["days"][0]["progress"]
        )
        assert full["events"][0]["occurred_timezone"] == "Asia/Tokyo"
        assert full["events"][0]["answers"][0]["value"] == "Встреча"
        assert full["references"]["current"]["best_day_id"] == str(day_id)
        assert full["references"]["history"][0]["id"] == str(reference_id)
        assert all(version["field_id"] in fields for version in versions.values())
        assert all(
            link["field_id"] in fields and link["questionnaire_id"] in questionnaires
            for link in full["questionnaire_fields"]
        )
        assert all(
            entry["field_id"] in fields
            and entry["field_version_id"] in versions
            and versions[entry["field_version_id"]]["field_id"] == entry["field_id"]
            for record in [*full["days"], *full["events"]]
            for entry in [*record["answers"], *record["progress"]]
        )
        assert set(full["profile"]["day_question_order"]) <= set(fields)
        assert all(
            ref["day_id"] in {day["id"] for day in full["days"]}
            for ref in full["references"]["history"]
        )
    finally:
        await engine.dispose()
