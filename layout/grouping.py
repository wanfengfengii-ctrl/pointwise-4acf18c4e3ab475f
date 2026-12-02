from dataclasses import dataclass

from source.segments import Segment
from source.timing import TimeRange, enclosing_time_range


@dataclass(frozen=True)
class GroupPreview:
    segment_ids: tuple[str, ...]
    text: str
    timing: TimeRange

    def as_dict(self) -> dict:
        return {
            'segment_ids': list(self.segment_ids),
            'text': self.text,
            'start_ms': self.timing.start_ms,
            'end_ms': self.timing.end_ms,
            'duration_ms': self.timing.duration_ms,
        }


def compose_group(segments: tuple[Segment, ...]) -> GroupPreview:
    return GroupPreview(
        segment_ids=tuple(segment.segment_id for segment in segments),
        text='\n'.join(segment.text for segment in segments),
        timing=enclosing_time_range(segment.timing for segment in segments),
    )
