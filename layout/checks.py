from layout.drafts import Draft
from source.segments import Segment


class InvalidGrouping(ValueError):
    pass


def validate_partition(draft: Draft, segments: dict[str, Segment]) -> None:
    if not draft.groups:
        raise InvalidGrouping('编排须至少有一个显示组')
    used = set()
    for position, group in enumerate(draft.groups, 1):
        if not group:
            raise InvalidGrouping(f'第 {position} 组为空')
        for segment_id in group:
            if segment_id not in segments:
                raise InvalidGrouping(f'第 {position} 组引用未知原段：{segment_id}')
            if segment_id in used:
                raise InvalidGrouping(f'原段重复归组：{segment_id}')
            used.add(segment_id)
    missing = sorted(segments.keys() - used)
    if missing:
        raise InvalidGrouping('未编排原段：' + '、'.join(missing))
