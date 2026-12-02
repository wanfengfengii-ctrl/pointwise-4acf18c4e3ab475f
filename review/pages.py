import sqlite3
from dataclasses import dataclass

from release.reader import read_edition
from review.changes import read_cutoff


class UnknownReviewPage(LookupError):
    pass


@dataclass(frozen=True)
class ReviewPage:
    page_id: int
    film_id: str
    edition: int
    cutoff: int


def initialize_pages(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS review_pages (
            page_id INTEGER PRIMARY KEY,
            film_id TEXT NOT NULL,
            edition INTEGER NOT NULL,
            cutoff INTEGER NOT NULL,
            FOREIGN KEY (film_id, edition) REFERENCES manifests(film_id, edition)
        )
    ''')


def open_review(db: sqlite3.Connection, film_id: str, edition: int) -> dict:
    manifest = read_edition(db, film_id, edition)
    cutoff = read_cutoff(db, film_id)
    cursor = db.execute('INSERT INTO review_pages (film_id, edition, cutoff) VALUES (?, ?, ?)',
                        (film_id, edition, cutoff))
    return {**manifest.as_dict(), 'page_id': cursor.lastrowid, 'cutoff': cutoff}


def read_page(db: sqlite3.Connection, page_id: int) -> ReviewPage:
    row = db.execute('SELECT page_id, film_id, edition, cutoff FROM review_pages WHERE page_id = ?',
                     (str(page_id),)).fetchone()
    if row is None:
        raise UnknownReviewPage(f'找不到审阅页 {page_id}')
    return ReviewPage(*row)
