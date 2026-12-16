"""Compact UUID encoding for callback payloads with multiple identifiers."""

import base64
from typing import Any, override
from uuid import UUID

from aiogram.filters.callback_data import CallbackData
from pydantic import field_validator


class CompactCallbackData(CallbackData, prefix="compact"):
    @override
    def _encode_value(self, key: str, value: Any) -> str:
        if isinstance(value, UUID):
            return base64.urlsafe_b64encode(value.bytes).rstrip(b"=").decode()
        return super()._encode_value(key, value)

    @field_validator(
        "field_id", "version_id", "event_id", mode="before", check_fields=False
    )
    @classmethod
    def decode_compact_uuid(cls, value: Any) -> Any:
        if isinstance(value, str) and len(value) == 22:
            return UUID(bytes=base64.urlsafe_b64decode(value + "=="))
        return value
