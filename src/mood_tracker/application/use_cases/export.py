"""Application use case for exporting a diary snapshot."""

import asyncio

from mood_tracker.application.contracts.export import (
    ExportDiaryCommand,
    ExportFormat,
    ExportResult,
)
from mood_tracker.application.ports import Clock, ExportRepository
from mood_tracker.application.serialization.export import compact_json, full_json


class ExportDiaryUseCase:
    """Build an export from one owner-scoped snapshot."""

    def __init__(self, repository: ExportRepository, clock: Clock) -> None:
        """Initialize the use case.

        Args:
            repository: Source of owner-scoped snapshots.
            clock: Clock used for the export timestamp.
        """
        self._repository = repository
        self._clock = clock

    async def execute(self, command: ExportDiaryCommand) -> ExportResult:
        """Build the requested JSON export and count included records.

        Args:
            command: Owner, format, and optional date range to export.

        Returns:
            The encoded JSON and day and event counts.

        Raises:
            UserNotFound: If the owner no longer exists.
        """
        data = await self._repository.read(command.user_id, command.period)
        serialize = full_json if command.format is ExportFormat.FULL else compact_json
        content = await asyncio.to_thread(
            serialize, data, command.period, self._clock.now()
        )
        completed = sum(d.status == "complete" for d in data.days)
        return ExportResult(
            content, completed, len(data.days) - completed, len(data.events)
        )
