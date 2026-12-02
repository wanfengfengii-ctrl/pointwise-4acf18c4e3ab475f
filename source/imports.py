import sqlite3

from source.films import register_track
from source.segments import Segment, insert_segments, read_segments
from source.timing import validate_time_range


class InvalidSegment(ValueError):
    pass


class DuplicateSegment(ValueError):
    pass


_SEGMENT_FIELDS = {'segment_id', 'text', 'start_ms', 'end_ms'}


def _parse_segment(row: object, position: int) -> Segment:
    if not isinstance(row, dict) or row.keys() != _SEGMENT_FIELDS:
        raise InvalidSegment(f'第 {position} 行须提供编号、原文和起止毫秒')
    segment_id = row['segment_id']
    if not isinstance(segment_id, str) or not segment_id:
        raise InvalidSegment(f'第 {position} 行缺少有效原段号')
    if not isinstance(row['text'], str):
        raise InvalidSegment(f'原段 {segment_id} 的原文须为字符串')
    timing = validate_time_range(row['start_ms'], row['end_ms'])
    return Segment(segment_id, row['text'], timing)


def import_track(db: sqlite3.Connection, film_id: str, segments: object) -> dict:
    if not isinstance(segments, list) or not segments:
        raise InvalidSegment('字幕批次须包含至少一行原段')
    batch = [_parse_segment(row, position) for position, row in enumerate(segments, 1)]
    segment_ids = [segment.segment_id for segment in batch]
    known = set(read_segments(db, film_id))
    for segment_id in segment_ids:
        if segment_id in known:
            raise DuplicateSegment(f'片内原段号重复：{segment_id}')
        known.add(segment_id)
    track = register_track(db, film_id)
    insert_segments(db, track.film_id, batch)
    return {'film_id': track.film_id, 'segment_ids': segment_ids}
