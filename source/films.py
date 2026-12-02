import sqlite3
from dataclasses import dataclass


class UnknownTrack(LookupError):
    pass


@dataclass(frozen=True)
class FilmTrack:
    film_id: str


def initialize_films(db: sqlite3.Connection) -> None:
    db.execute('CREATE TABLE IF NOT EXISTS films (film_id TEXT PRIMARY KEY)')


def read_track(db: sqlite3.Connection, film_id: str) -> FilmTrack:
    row = db.execute('SELECT film_id FROM films WHERE film_id = ?', (film_id,)).fetchone()
    if row is None:
        raise UnknownTrack(f'片次 {film_id} 没有已登记字幕轨')
    return FilmTrack(row[0])


def register_track(db: sqlite3.Connection, film_id: str) -> FilmTrack:
    db.execute('INSERT INTO films VALUES (?) ON CONFLICT(film_id) DO NOTHING', (film_id,))
    return read_track(db, film_id)
