import json
import sqlite3
from dataclasses import dataclass

from release.units import FrozenUnit, decode_unit, encode_unit


@dataclass(frozen=True)
class EditionManifest:
    film_id: str
    edition: int
    units: tuple[FrozenUnit, ...]

    def as_dict(self) -> dict:
        return {
            'film_id': self.film_id,
            'edition': self.edition,
            'units': [encode_unit(unit) for unit in self.units],
        }


def initialize_manifests(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS manifests (
            film_id TEXT NOT NULL REFERENCES films(film_id),
            edition INTEGER NOT NULL CHECK (edition >= 1),
            units_json TEXT NOT NULL,
            PRIMARY KEY (film_id, edition)
        )
    ''')


def insert_manifest(db: sqlite3.Connection, manifest: EditionManifest) -> None:
    units_json = json.dumps([encode_unit(unit) for unit in manifest.units])
    db.execute('INSERT INTO manifests VALUES (?, ?, ?)',
               (manifest.film_id, manifest.edition, units_json))


def load_manifest(db: sqlite3.Connection, film_id: str, edition: int) -> EditionManifest | None:
    row = db.execute('SELECT units_json FROM manifests WHERE film_id = ? AND edition = ?',
                     (film_id, str(edition))).fetchone()
    if row is None:
        return None
    units = tuple(decode_unit(record) for record in json.loads(row[0]))
    return EditionManifest(film_id, edition, units)


def list_edition_numbers(db: sqlite3.Connection, film_id: str) -> tuple[int, ...]:
    rows = db.execute('SELECT edition FROM manifests WHERE film_id = ? ORDER BY edition',
                      (film_id,))
    return tuple(edition for (edition,) in rows)
