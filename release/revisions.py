import sqlite3

from release.manifest import list_edition_numbers


def current_edition_number(db: sqlite3.Connection, film_id: str) -> int | None:
    editions = list_edition_numbers(db, film_id)
    return editions[-1] if editions else None


def next_edition_number(db: sqlite3.Connection, film_id: str) -> int:
    current = current_edition_number(db, film_id)
    return 1 if current is None else current + 1
