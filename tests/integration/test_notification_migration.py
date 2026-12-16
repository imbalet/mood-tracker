import asyncio
import os
import sys
from datetime import time, timedelta
from uuid import uuid7

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from mood_tracker.infrastructure.db.models import Base


async def test_existing_reminder_settings_survive_migration() -> None:
    admin_url = make_url(os.environ["TEST_DATABASE_URL"])
    if (admin_url.database, admin_url.host, admin_url.port) != (
        "mood_tracker_test",
        "localhost",
        54329,
    ):
        raise RuntimeError("Migration test requires the isolated test database")
    name = f"mood_tracker_migration_{uuid7().hex}"
    test_url = admin_url.set(database=name)
    admin = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    engine = create_async_engine(test_url)
    try:
        async with admin.connect() as connection:
            await connection.exec_driver_sql(f'CREATE DATABASE "{name}"')

        async def migrate(revision: str) -> None:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "alembic",
                "-x",
                f"database_url={test_url.render_as_string(hide_password=False)}",
                "-x",
                f"expected_database={name}",
                "upgrade",
                revision,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await process.communicate()
            assert process.returncode == 0, stderr.decode()

        await migrate("a80c5915a5e3")
        first, second = uuid7(), uuid7()
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO users (id, telegram_id, timezone, "
                    "reminder_enabled, reminder_time) "
                    "VALUES (:first, 1, 'UTC', true, '22:15'), "
                    "(:second, 2, 'UTC', false, NULL)"
                ),
                {"first": first, "second": second},
            )
        await migrate("head")
        invalid_guard = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "alembic",
            "-x",
            f"database_url={test_url.render_as_string(hide_password=False)}",
            "-x",
            "expected_database=wrong_database",
            "upgrade",
            "head",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, guard_error = await invalid_guard.communicate()
        assert invalid_guard.returncode != 0
        assert b"Migration database does not match" in guard_error
        async with engine.connect() as connection:
            rows = {
                row.user_id: row
                for row in (
                    await connection.execute(
                        text(
                            "SELECT user_id, is_enabled, reminder_time, "
                            "repeat_interval, "
                            "max_reminders_per_day FROM notification_settings"
                        )
                    )
                )
            }
            constraints = (
                (
                    await connection.execute(
                        text(
                            "SELECT contype::text FROM pg_constraint WHERE conrelid = "
                            "'notification_deliveries'::regclass "
                            "AND contype IN ('p', 'u')"
                        )
                    )
                )
                .scalars()
                .all()
            )
            differences = await connection.run_sync(
                lambda sync_connection: compare_metadata(
                    MigrationContext.configure(sync_connection), Base.metadata
                )
            )
        assert (rows[first].is_enabled, rows[first].reminder_time) == (
            True,
            time(22, 15),
        )
        assert (rows[second].is_enabled, rows[second].reminder_time) == (
            False,
            time(20),
        )
        assert all(
            row.repeat_interval == timedelta(days=1) and row.max_reminders_per_day == 1
            for row in rows.values()
        )
        assert constraints == ["p"]
        assert not any(
            isinstance(diff, tuple)
            and diff[0] in {"add_constraint", "remove_constraint"}
            and diff[1].table.name == "notification_deliveries"
            for diff in differences
        )
    finally:
        await engine.dispose()
        async with admin.connect() as connection:
            await connection.exec_driver_sql(
                f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'
            )
        await admin.dispose()


async def test_online_alembic_handles_special_password() -> None:
    admin_url = make_url(os.environ["TEST_DATABASE_URL"])
    if (admin_url.database, admin_url.host, admin_url.port) != (
        "mood_tracker_test",
        "localhost",
        54329,
    ):
        raise RuntimeError("Migration test requires the isolated test database")
    suffix = uuid7().hex
    role, name = f"migration_user_{suffix}", f"migration_db_{suffix}"
    password = "sample:@/%?#"  # noqa: S105
    admin = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with admin.connect() as connection:
            await connection.exec_driver_sql(
                f"CREATE ROLE \"{role}\" LOGIN PASSWORD '{password}'"
            )
            await connection.exec_driver_sql(f'CREATE DATABASE "{name}" OWNER "{role}"')
        env = os.environ | {
            "BOT_TOKEN": "test",
            "DB_HOST": "localhost",
            "DB_PORT": "54329",
            "DB_USER": role,
            "DB_PASS": password,
            "DB_NAME": name,
        }
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "alembic",
            "upgrade",
            "head",
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        assert process.returncode == 0, stderr.decode()
        assert password.encode() not in stdout + stderr
        engine = create_async_engine(
            admin_url.set(username=role, password=password, database=name)
        )
        try:
            async with engine.connect() as connection:
                assert (
                    await connection.execute(
                        text("SELECT version_num FROM alembic_version")
                    )
                ).scalar_one() == "f4a31b0d7c92"
        finally:
            await engine.dispose()
    finally:
        async with admin.connect() as connection:
            await connection.exec_driver_sql(
                f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'
            )
            await connection.exec_driver_sql(f'DROP ROLE IF EXISTS "{role}"')
        await admin.dispose()
