import json
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class ArchiveSnapshot:
    film_id: str
    edition: int
    seal_request_id: str
    units: list[dict]

    def result(self, request_id: str) -> dict:
        return {
            'operation': 'seal',
            'request_id': request_id,
            'seal_request_id': self.seal_request_id,
            'film_id': self.film_id,
            'edition': self.edition,
            'units': self.units,
        }


def initialize_snapshots(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS archive_snapshots (
            film_id TEXT PRIMARY KEY,
            edition INTEGER NOT NULL,
            seal_request_id TEXT NOT NULL,
            coverage_json TEXT NOT NULL,
            FOREIGN KEY (film_id, edition) REFERENCES manifests(film_id, edition)
        )
    ''')


def load_snapshot(db: sqlite3.Connection, film_id: str) -> ArchiveSnapshot | None:
    row = db.execute('''
        SELECT edition, seal_request_id, coverage_json FROM archive_snapshots WHERE film_id = ?
    ''', (film_id,)).fetchone()
    if row is None:
        return None
    edition, seal_request_id, coverage_json = row
    return ArchiveSnapshot(film_id, edition, seal_request_id, json.loads(coverage_json))


def store_snapshot(db: sqlite3.Connection, snapshot: ArchiveSnapshot) -> None:
    db.execute('INSERT INTO archive_snapshots VALUES (?, ?, ?, ?)',
               (snapshot.film_id, snapshot.edition, snapshot.seal_request_id,
                json.dumps(snapshot.units)))
