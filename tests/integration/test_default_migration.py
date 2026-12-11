import asyncio
import os
import sys
from uuid import uuid7

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine


async def test_existing_questionnaire_settings_migrate_to_shared_defaults() -> None:
    admin_url = make_url(os.environ["TEST_DATABASE_URL"])
    if (
        admin_url.database != "mood_tracker_test"
        or admin_url.host not in {"localhost", "127.0.0.1"}
        or admin_url.port != 54329
    ):
        raise RuntimeError("Migration test requires the isolated test database")
    name = f"mood_tracker_migration_{uuid7().hex}"
    test_url = admin_url.set(database=name)
    admin = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    engine = create_async_engine(test_url)
    try:
        async with admin.connect() as connection:
            await connection.exec_driver_sql(f'CREATE DATABASE "{name}"')

        async def migrate(revision: str, action: str = "upgrade") -> None:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "alembic",
                "-x",
                f"database_url={test_url.render_as_string(hide_password=False)}",
                "-x",
                f"expected_database={name}",
                action,
                revision,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await process.communicate()
            assert process.returncode == 0, stderr.decode()

        await migrate("5b4bc14fc096")
        user, day, event = uuid7(), uuid7(), uuid7()
        shared, mixed, state = uuid7(), uuid7(), uuid7()
        versions = {field_id: uuid7() for field_id in (shared, mixed, state)}
        recorded_day = uuid7()
        recorded_event = uuid7()
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO users (id, telegram_id, timezone) "
                    "VALUES (:id, 1, 'UTC')"
                ),
                {"id": user},
            )
            await connection.execute(
                text(
                    "INSERT INTO questionnaires (id, user_id, kind) "
                    "VALUES (:day, :user, 'day'), (:event, :user, 'event')"
                ),
                {"day": day, "event": event, "user": user},
            )
            for field_id in (shared, mixed, state):
                version = versions[field_id]
                await connection.execute(
                    text(
                        "INSERT INTO fields (id, user_id, name, current_version_id, "
                        "display_config) VALUES (:field, :user, 'поле', "
                        ":version, '{}'::jsonb)"
                    ),
                    {"field": field_id, "user": user, "version": version},
                )
                await connection.execute(
                    text(
                        "INSERT INTO field_versions (id, field_id, type, "
                        "config, created_at) "
                        "VALUES (:version, :field, 'text', '{}'::jsonb, now())"
                    ),
                    {"version": version, "field": field_id},
                )
            for questionnaire, field_id, position, required, role in (
                (day, shared, 0, False, "ordinary"),
                (event, shared, 0, False, "ordinary"),
                (day, mixed, 1, True, "ordinary"),
                (event, mixed, 1, False, "ordinary"),
                (day, state, 2, True, "day_state"),
            ):
                await connection.execute(
                    text(
                        "INSERT INTO questionnaire_fields (id, questionnaire_id, "
                        "field_id, "
                        "sort_order, is_enabled, is_required, role) "
                        "VALUES (:id, :questionnaire, :field, :position, "
                        "true, :required, :role)"
                    ),
                    {
                        "id": uuid7(),
                        "questionnaire": questionnaire,
                        "field": field_id,
                        "position": position,
                        "required": required,
                        "role": role,
                    },
                )
            await connection.execute(
                text(
                    "INSERT INTO days (id, user_id, date, status, completed_at) "
                    "VALUES (:id, :user, '2025-01-02', 'complete', now())"
                ),
                {"id": recorded_day, "user": user},
            )
            await connection.execute(
                text(
                    "INSERT INTO events (id, user_id, occurred_at, "
                    "occurred_timezone, status) "
                    "VALUES (:id, :user, '2025-01-02 12:00+00', 'UTC', 'draft')"
                ),
                {"id": recorded_event, "user": user},
            )
            await connection.execute(
                text(
                    "INSERT INTO day_values (id, day_id, field_id, "
                    "field_version_id, value) VALUES (:id, :day, :field, :version, "
                    "CAST(:value AS jsonb))"
                ),
                {
                    "id": uuid7(),
                    "day": recorded_day,
                    "field": shared,
                    "version": versions[shared],
                    "value": '{"value": "старый ответ"}',
                },
            )
        await migrate("head")
        async with engine.connect() as connection:
            rows = dict(
                (
                    await connection.execute(
                        text("SELECT id, default_config FROM fields")
                    )
                ).all()
            )
            saved = (
                await connection.execute(
                    text("SELECT value FROM day_values WHERE day_id = :day"),
                    {"day": recorded_day},
                )
            ).scalar_one()
            status = (
                await connection.execute(
                    text("SELECT status FROM days WHERE id = :day"),
                    {"day": recorded_day},
                )
            ).scalar_one()
            settings = (
                await connection.execute(
                    text(
                        "SELECT sequential_day, day_question_order "
                        "FROM users WHERE id = :id"
                    ),
                    {"id": user},
                )
            ).one()
        assert rows[shared] == {"value": None}
        assert rows[mixed] is None
        assert rows[state] is None
        assert saved == {"value": "старый ответ"}
        assert status == "complete"
        assert settings.sequential_day is False
        assert settings.day_question_order == [str(shared), str(mixed), str(state)]
        async with engine.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT to_regclass('events_user_occurred_active_idx')")
                )
            ).scalar_one() is not None
        await migrate("d76f8e98f921", "downgrade")
        async with engine.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT to_regclass('events_user_occurred_active_idx')")
                )
            ).scalar_one() is None
            assert (
                await connection.execute(
                    text("SELECT user_id FROM events WHERE id = :id"),
                    {"id": recorded_event},
                )
            ).scalar_one() == user
        await migrate("head")
        async with engine.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT to_regclass('events_user_occurred_active_idx')")
                )
            ).scalar_one() is not None
            assert (
                await connection.execute(
                    text("SELECT user_id FROM events WHERE id = :id"),
                    {"id": recorded_event},
                )
            ).scalar_one() == user
    finally:
        await engine.dispose()
        async with admin.connect() as connection:
            await connection.exec_driver_sql(
                f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'
            )
        await admin.dispose()
