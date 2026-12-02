from dataclasses import dataclass

from layout.grouping import GroupPreview
from source.timing import TimeRange


@dataclass(frozen=True)
class FrozenUnit:
    unit_id: int
    segment_ids: tuple[str, ...]
    text: str
    timing: TimeRange


def freeze_units(groups: tuple[GroupPreview, ...]) -> tuple[FrozenUnit, ...]:
    return tuple(
        FrozenUnit(unit_id, group.segment_ids, group.text, group.timing)
        for unit_id, group in enumerate(groups, 1)
    )


def encode_unit(unit: FrozenUnit) -> dict:
    return {
        'unit_id': unit.unit_id,
        'segment_ids': list(unit.segment_ids),
        'text': unit.text,
        'start_ms': unit.timing.start_ms,
        'end_ms': unit.timing.end_ms,
        'duration_ms': unit.timing.duration_ms,
    }


def decode_unit(record: dict) -> FrozenUnit:
    return FrozenUnit(
        unit_id=record['unit_id'],
        segment_ids=tuple(record['segment_ids']),
        text=record['text'],
        timing=TimeRange(record['start_ms'], record['end_ms']),
    )
