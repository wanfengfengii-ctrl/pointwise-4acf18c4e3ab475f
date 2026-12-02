from dataclasses import dataclass
from typing import Iterable


class InvalidTimeRange(ValueError):
    pass


@dataclass(frozen=True)
class TimeRange:
    start_ms: int
    end_ms: int

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


def validate_time_range(start_ms: object, end_ms: object) -> TimeRange:
    if type(start_ms) is not int or type(end_ms) is not int:
        raise InvalidTimeRange('字幕起止必须为整数毫秒')
    if start_ms >= end_ms:
        raise InvalidTimeRange('字幕开始必须早于结束')
    return TimeRange(start_ms, end_ms)


def enclosing_time_range(ranges: Iterable[TimeRange]) -> TimeRange:
    iterator = iter(ranges)
    first = next(iterator, None)
    if first is None:
        raise InvalidTimeRange('空分组没有时间跨度')
    start_ms, end_ms = first.start_ms, first.end_ms
    for window in iterator:
        start_ms = min(start_ms, window.start_ms)
        end_ms = max(end_ms, window.end_ms)
    return TimeRange(start_ms, end_ms)
