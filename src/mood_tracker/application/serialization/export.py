"""Convert typed diary snapshots into versioned JSON documents."""

from collections import Counter
from datetime import date, datetime
from uuid import UUID

from pydantic import TypeAdapter

from mood_tracker.application.contracts import export as dto
from mood_tracker.application.serialization import models
from mood_tracker.domain.entities import FieldVersion, OrdinalConfig, ScaleConfig
from mood_tracker.domain.enums import FieldType
from mood_tracker.domain.value_objects import DateRange, UserTimezone


def _metadata(
    fmt: dto.ExportFormat, data: dto.ExportData, period: DateRange | None, now: datetime
) -> models.Metadata:
    """Create metadata for one serialized export."""
    return models.Metadata(
        fmt,
        1,
        now,
        "range" if period else "all",
        data.profile.timezone,
        period.date_from if period else None,
        period.date_to if period else None,
    )


def _version(version: FieldVersion) -> models.FieldVersion:
    """Convert a domain field version to its JSON representation."""
    config = version.config
    if isinstance(config, ScaleConfig):
        value: models.ScaleConfig | models.OrdinalConfig | models.TextConfig = (
            models.ScaleConfig(config.minimum, config.maximum)
        )
    elif isinstance(config, OrdinalConfig):
        value = models.OrdinalConfig(config.options)
    else:
        value = models.TextConfig()
    return models.FieldVersion(
        version.id, version.field_id, version.type, value, version.created_at
    )


def full_json(data: dto.ExportData, period: DateRange | None, now: datetime) -> bytes:
    """Serialize a complete or date-limited snapshot as full JSON.

    Args:
        data: Owner-scoped snapshot to serialize.
        period: Inclusive date range, or None for all history.
        now: Timezone-aware UTC export timestamp.

    Returns:
        UTF-8 JSON bytes in the full format.
    """
    metadata = _metadata(dto.ExportFormat.FULL, data, period, now)
    versions = tuple(_version(v) for v in data.field_versions)
    if period:
        fields = tuple(
            models.RangeField(
                f.id, f.name, f.display_config, f.created_at, f.updated_at
            )
            for f in data.fields
        )
        document = models.RangeExport(
            metadata, fields, versions, data.days, data.events
        )
        return TypeAdapter(models.RangeExport).dump_json(
            document, indent=2, ensure_ascii=False
        )
    full = models.FullExport(
        metadata,
        data.fields,
        versions,
        data.days,
        data.events,
        data.profile,
        data.notifications,
        data.questionnaires,
        data.questionnaire_fields,
        models.References(data.references, data.reference_history),
    )
    return TypeAdapter(models.FullExport).dump_json(full, indent=2, ensure_ascii=False)


def _unique(name: str, definitions: dict[str, models.CompactField]) -> str:
    """Choose an unused field name for the compact document."""
    candidate = name
    index = 1
    while candidate in definitions:
        index += 1
        candidate = f"{name} ({index})"
    return candidate


def _catalog(data: dto.ExportData) -> models.CompactCatalog:
    """Build compact field definitions and lookup tables."""
    fields = {f.id: f.name for f in data.fields}
    used = {
        vid for record in (*data.days, *data.events) for vid in record.version_ids()
    }
    versions = sorted(
        (v for v in data.field_versions if v.id in used),
        key=lambda v: (fields[v.field_id], v.created_at, v.id),
    )
    counts = Counter(v.field_id for v in versions)
    indices: Counter[UUID] = Counter()
    definitions: dict[str, models.CompactField] = {}
    names: dict[UUID, str] = {}
    labels: dict[tuple[UUID, int], str] = {}
    roles: dict[UUID, set[str]] = {}
    for link in data.questionnaire_fields:
        if link.role != "ordinary":
            roles.setdefault(link.field_id, set()).add(link.role)
    for version in versions:
        name = fields[version.field_id]
        config = version.config
        if counts[version.field_id] > 1:
            indices[version.field_id] += 1
            suffix = (
                f"{config.minimum}–{config.maximum}"
                if isinstance(config, ScaleConfig)
                else f"версия {indices[version.field_id]}"
            )
            name = f"{name} ({suffix})"
        name = _unique(name, definitions)
        names[version.id] = name
        field_roles = tuple(sorted(roles.get(version.field_id, set())))
        if isinstance(config, ScaleConfig):
            definition: models.CompactField = (
                models.ScaleFieldWithRoles(
                    FieldType.SCALE, config.minimum, config.maximum, field_roles
                )
                if field_roles
                else models.ScaleField(FieldType.SCALE, config.minimum, config.maximum)
            )
        elif isinstance(config, OrdinalConfig):
            definition = (
                models.OrdinalFieldWithRoles(
                    FieldType.ORDINAL, config.options, field_roles
                )
                if field_roles
                else models.OrdinalField(FieldType.ORDINAL, config.options)
            )
            frequencies = Counter(o.label for o in config.options)
            for option in config.options:
                label = config.get_option(option.value).label
                labels[version.id, option.value] = (
                    label
                    if frequencies[label] == 1
                    else f"{label} (значение {option.value})"
                )
        else:
            definition = (
                models.TextFieldWithRoles(roles=field_roles)
                if field_roles
                else models.TextField()
            )
        definitions[name] = definition
    return models.CompactCatalog(definitions, names, labels)


def _answers(entry: dto.ExportEntry, catalog: models.CompactCatalog) -> models.Answers:
    """Render stored answers and skips using compact field names."""
    answers: models.Answers = {}
    for answer in entry.answers:
        value = answer.value
        if isinstance(value, int):
            value = catalog.labels.get((answer.field_version_id, value), value)
        answers[catalog.names[answer.field_version_id]] = value
    for step in entry.progress:
        if step.skipped:
            answers.setdefault(catalog.names[step.field_version_id], None)
    return answers


def compact_json(
    data: dto.ExportData, period: DateRange | None, now: datetime
) -> bytes:
    """Serialize a snapshot as readable, date-grouped JSON.

    Args:
        data: Owner-scoped snapshot to serialize.
        period: Inclusive date range, or None for all history.
        now: Timezone-aware UTC export timestamp.

    Returns:
        UTF-8 JSON bytes in the compact format.
    """
    catalog = _catalog(data)
    days = {
        day.date: models.CompactDay(day.status, _answers(day, catalog))
        for day in data.days
    }
    events: dict[date, list[models.CompactEvent | models.CompactEventWithTimezone]] = {}
    for event in data.events:
        local = UserTimezone(event.occurred_timezone).local_datetime_at(
            event.occurred_at
        )
        local_time = local.isoformat().split("T")[1]
        if event.occurred_timezone != data.profile.timezone:
            item: models.CompactEvent | models.CompactEventWithTimezone = (
                models.CompactEventWithTimezone(
                    local_time,
                    event.status,
                    _answers(event, catalog),
                    event.occurred_timezone,
                )
            )
        else:
            item = models.CompactEvent(
                local_time, event.status, _answers(event, catalog)
            )
        events.setdefault(local.date(), []).append(item)
    timeline = tuple(
        models.TimelineEntry(
            day,
            days.get(day),
            tuple(sorted(events.get(day, []), key=lambda item: item.time)),
        )
        for day in sorted(days.keys() | events.keys())
    )
    document = models.CompactExport(
        _metadata(dto.ExportFormat.COMPACT, data, period, now), catalog.fields, timeline
    )
    return TypeAdapter(models.CompactExport).dump_json(
        document, indent=2, ensure_ascii=False
    )
