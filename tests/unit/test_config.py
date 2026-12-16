import asyncio
import os
import sys

from sqlalchemy.engine import make_url

from mood_tracker.config import Settings


def test_database_url_preserves_special_characters() -> None:
    settings = Settings(
        BOT_TOKEN="test",  # noqa: S106
        DB_HOST="localhost",
        DB_NAME="test",
        DB_USER="user@name",
        DB_PASS="secret:@/%?#",  # noqa: S106
    )

    url = settings.DB_URL
    assert url.password == "secret:@/%?#"  # noqa: S105
    assert make_url(url.render_as_string(hide_password=False)) == url


async def test_alembic_offline_accepts_special_characters_without_logging_them() -> (
    None
):
    password = "sample:@/%?#"  # noqa: S105
    env = os.environ | {
        "BOT_TOKEN": "test",
        "DB_HOST": "localhost",
        "DB_NAME": "test",
        "DB_USER": "user@name",
        "DB_PASS": password,
    }
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        "upgrade",
        "head",
        "--sql",
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    assert process.returncode == 0, stderr.decode()
    assert b"CREATE TABLE" in stdout
    assert password.encode() not in stdout + stderr


async def test_alembic_requires_expected_database_for_explicit_url() -> None:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        "-x",
        "database_url=postgresql+asyncpg://localhost/test",
        "upgrade",
        "head",
        "--sql",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    assert process.returncode != 0
    assert b"explicit database_url requires expected_database" in stderr
