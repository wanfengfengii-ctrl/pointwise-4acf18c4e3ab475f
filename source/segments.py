import sqlite3
from dataclasses import dataclass
from typing import Iterable

from source.timing import TimeRange


@dataclass(frozen=True)
class Segment:
    segment_id: str
    text: str
    timing: TimeRange


def initialize_segments(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS segments (
            film_id TEXT NOT NULL REFERENCES films(film_id),
            segment_id TEXT NOT NULL,
            text TEXT NOT NULL,
            start_ms TEXT NOT NULL,
            end_ms TEXT NOT NULL,
            PRIMARY KEY (film_id, segment_id)
        )
    ''')


def read_segments(db: sqlite3.Connection, film_id: str) -> dict[str, Segment]:
    rows = db.execute('''
        SELECT segment_id, text, start_ms, end_ms FROM segments
        WHERE film_id = ? ORDER BY segment_id
    ''', (film_id,))
    return {
        segment_id: Segment(segment_id, text, TimeRange(int(start), int(end)))
        for segment_id, text, start, end in rows
    }


def insert_segments(db: sqlite3.Connection, film_id: str, segments: Iterable[Segment]) -> None:
    # Decimal text preserves exact endpoints over the JSON integer range.
    rows = (
        (film_id, segment.segment_id, segment.text,
         str(segment.timing.start_ms), str(segment.timing.end_ms))
        for segment in segments
    )
    db.executemany('INSERT INTO segments VALUES (?, ?, ?, ?, ?)', rows)
