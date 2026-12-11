import os
from datetime import UTC, date, datetime
from uuid import uuid7

from sqlalchemy import event as sqlalchemy_event

from mood_tracker.application.contracts.users import RegisterUser
from mood_tracker.application.use_cases.registration import RegisterUserUseCase
from mood_tracker.domain.entities import Event, FieldVersion, ScaleConfig, TextConfig
from mood_tracker.domain.value_objects import UserTimezone
from mood_tracker.infrastructure.db.session import create_session_factory
from mood_tracker.infrastructure.db.uow import SqlAlchemyUnitOfWork


class FixedClock:
    def now(self) -> datetime:
        return datetime(2025, 1, 2, tzinfo=UTC)


class Ids:
    def new(self):
        return uuid7()


async def test_events_for_date_are_batched_and_keep_local_dates_and_answers() -> None:
    engine, session_factory = create_session_factory(os.environ["TEST_DATABASE_URL"])
    try:
        registration = RegisterUserUseCase(
            SqlAlchemyUnitOfWork(session_factory), FixedClock(), Ids()
        )
        user = await registration.execute(RegisterUser(7781001, UserTimezone("UTC")))
        other = await registration.execute(RegisterUser(7781002, UserTimezone("UTC")))
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            fields = await uow.fields.list_for_user(user.id)
            scale = next(
                f for f in fields if isinstance(f.current_version.config, ScaleConfig)
            )
            text = next(
                f for f in fields if isinstance(f.current_version.config, TextConfig)
            )
            old_scale_version = scale.current_version
            events = [
                Event(
                    uuid7(),
                    user.id,
                    datetime(2025, 1, 1, 10, tzinfo=UTC),
                    UserTimezone("Pacific/Kiritimati"),
                ),
                Event(
                    uuid7(),
                    user.id,
                    datetime(2025, 1, 2, 9, 59, tzinfo=UTC),
                    UserTimezone("Pacific/Kiritimati"),
                ),
                Event(
                    uuid7(),
                    user.id,
                    datetime(2025, 1, 2, 12, tzinfo=UTC),
                    UserTimezone("Etc/GMT+12"),
                ),
                Event(
                    uuid7(),
                    user.id,
                    datetime(2025, 1, 3, 11, 59, tzinfo=UTC),
                    UserTimezone("Etc/GMT+12"),
                ),
            ]
            events[0].save_value(old_scale_version, 5)
            events[0].skip_field(text.current_version)
            events[1].save_value(text.current_version, "тест")
            events[1].complete(datetime(2025, 1, 4, tzinfo=UTC))
            scale.add_version(
                FieldVersion(uuid7(), scale.id, ScaleConfig(0, 20), FixedClock().now())
            )
            await uow.fields.save(scale)
            outside = Event(
                uuid7(),
                user.id,
                datetime(2025, 1, 3, 12, tzinfo=UTC),
                UserTimezone("Etc/GMT+12"),
            )
            deleted = Event(
                uuid7(),
                user.id,
                datetime(2025, 1, 2, 13, tzinfo=UTC),
                UserTimezone("UTC"),
            )
            deleted.delete(datetime(2025, 1, 4, tzinfo=UTC))
            foreign = Event(
                uuid7(),
                other.id,
                datetime(2025, 1, 2, 14, tzinfo=UTC),
                UserTimezone("UTC"),
            )
            spring = Event(
                uuid7(),
                user.id,
                datetime(2025, 3, 30, 1, 30, tzinfo=UTC),
                UserTimezone("Europe/Berlin"),
            )
            autumn = Event(
                uuid7(),
                user.id,
                datetime(2025, 10, 26, 1, 30, tzinfo=UTC),
                UserTimezone("Europe/Berlin"),
            )
            for entry in (*events, outside, deleted, foreign, spring, autumn):
                await uow.events.add(entry)
            await uow.commit()

        statements: list[str] = []

        def count(_conn, _cursor, statement, _parameters, _context, _executemany):
            statements.append(statement)

        sqlalchemy_event.listen(engine.sync_engine, "before_cursor_execute", count)
        try:
            async with SqlAlchemyUnitOfWork(session_factory) as uow:
                loaded = await uow.events.list_for_date(user.id, date(2025, 1, 2))
                assert len(statements) == 3
                assert [item.id for item in loaded] == [item.id for item in events]
                assert list(loaded) == events
                assert (
                    loaded[0].response.answers[scale.id].field_version_id
                    == old_scale_version.id
                )
                assert loaded[0].response.answers[scale.id].normalized_value is not None
                assert loaded[0].response.progress[text.id].skipped
                statements.clear()
                assert await uow.events.list_for_date(user.id, date(2024, 1, 1)) == []
                assert len(statements) == 1
                statements.clear()
                assert await uow.events.get(user.id, events[0].id) == events[0]
                assert len(statements) == 3
                assert [
                    item.id
                    for item in await uow.events.list_for_date(
                        user.id, date(2025, 3, 30)
                    )
                ] == [spring.id]
                assert [
                    item.id
                    for item in await uow.events.list_for_date(
                        user.id, date(2025, 10, 26)
                    )
                ] == [autumn.id]
                assert [
                    item.id
                    for item in await uow.events.list_for_date(
                        user.id, date(2025, 1, 3)
                    )
                ] == [outside.id]
        finally:
            sqlalchemy_event.remove(engine.sync_engine, "before_cursor_execute", count)
    finally:
        await engine.dispose()
