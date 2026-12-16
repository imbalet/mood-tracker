from uuid import UUID

import pytest
from pydantic import ValidationError

from mood_tracker.domain.enums import QuestionnaireKind
from mood_tracker.presentation.callbacks.events import (
    EventValueCallback,
    SkipEventFieldCallback,
)
from mood_tracker.presentation.callbacks.fields import DefaultOptionCallback


@pytest.mark.parametrize(
    ("callback", "wire"),
    [
        (
            DefaultOptionCallback(
                field_id=UUID(int=1),
                version_id=UUID(int=2),
                kind=QuestionnaireKind.DAY,
                index=2,
            ),
            "defopt:AAAAAAAAAAAAAAAAAAAAAQ:AAAAAAAAAAAAAAAAAAAAAg:day:2",
        ),
        (
            EventValueCallback(event_id=UUID(int=1), field_id=UUID(int=2), value=3),
            "evnt_vle:AAAAAAAAAAAAAAAAAAAAAQ:AAAAAAAAAAAAAAAAAAAAAg:3",
        ),
        (
            SkipEventFieldCallback(event_id=UUID(int=1), field_id=UUID(int=2)),
            "evntskp:AAAAAAAAAAAAAAAAAAAAAQ:AAAAAAAAAAAAAAAAAAAAAg",
        ),
    ],
)
def test_compact_callback_wire_compatibility(callback, wire: str) -> None:
    assert callback.pack() == wire
    assert type(callback).unpack(wire) == callback
    assert len(wire.encode()) <= 64
    with pytest.raises((ValueError, ValidationError)):
        type(callback).unpack(wire.replace("AAAAAAAAAAAAAAAAAAAAAQ", "invalid"))


@pytest.mark.parametrize(
    ("callback_type", "fields", "number_field", "max_value"),
    [
        (
            EventValueCallback,
            {"event_id": UUID(int=1), "field_id": UUID(int=2)},
            "value",
            999999999,
        ),
        (
            DefaultOptionCallback,
            {
                "field_id": UUID(int=1),
                "version_id": UUID(int=2),
                "kind": QuestionnaireKind.DAY,
            },
            "index",
            9999999,
        ),
    ],
)
def test_compact_callback_enforces_telegram_byte_limit(
    callback_type, fields, number_field, max_value
) -> None:
    valid = callback_type(**fields, **{number_field: max_value})
    assert len(valid.pack().encode()) == 64
    assert callback_type.unpack(valid.pack()) == valid
    with pytest.raises(ValueError):
        callback_type(**fields, **{number_field: max_value * 10 + 9}).pack()
