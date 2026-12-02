import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class MarkChange:
    change_id: int
    segment_id: str
    mark: str


def initialize_changes(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS mark_changes (
            change_id INTEGER PRIMARY KEY,
            film_id TEXT NOT NULL,
            segment_id TEXT NOT NULL,
            mark TEXT NOT NULL,
            FOREIGN KEY (film_id, segment_id) REFERENCES segments(film_id, segment_id)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS mark_changes_by_film ON mark_changes(film_id, change_id)')


def read_cutoff(db: sqlite3.Connection, film_id: str) -> int:
    row = db.execute('SELECT COALESCE(MAX(change_id), 0) FROM mark_changes WHERE film_id = ?',
                     (film_id,)).fetchone()
    return row[0]


def changes_after(db: sqlite3.Connection, film_id: str, cutoff: int) -> tuple[MarkChange, ...]:
    rows = db.execute('''
        SELECT change_id, segment_id, mark FROM mark_changes
        WHERE film_id = ? AND change_id > ? ORDER BY change_id
    ''', (film_id, cutoff))
    return tuple(MarkChange(change_id, segment_id, mark) for change_id, segment_id, mark in rows)


def read_marks(db: sqlite3.Connection, film_id: str) -> dict[str, str]:
    return {change.segment_id: change.mark for change in changes_after(db, film_id, 0)}


def append_changes(db: sqlite3.Connection, film_id: str,
                   segment_ids: tuple[str, ...], mark: str) -> list[str]:
    marks = read_marks(db, film_id)
    changed = [segment_id for segment_id in segment_ids if marks.get(segment_id) != mark]
    db.executemany('INSERT INTO mark_changes (film_id, segment_id, mark) VALUES (?, ?, ?)',
                   ((film_id, segment_id, mark) for segment_id in changed))
    return changed
