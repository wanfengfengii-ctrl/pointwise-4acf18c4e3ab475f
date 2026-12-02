import sqlite3
from dataclasses import dataclass

from release.reader import read_edition
from release.units import FrozenUnit, encode_unit
from review.changes import read_marks


@dataclass(frozen=True)
class UnitCoverage:
    unit: FrozenUnit
    marked: tuple[tuple[str, str], ...]

    def as_dict(self) -> dict:
        if not self.marked:
            status = 'none'
        elif len(self.marked) == len(self.unit.segment_ids):
            status = 'all'
        else:
            status = 'partial'
        return {
            **encode_unit(self.unit),
            'coverage': status,
            'marked_segments': [
                {'segment_id': segment_id, 'mark': mark} for segment_id, mark in self.marked
            ],
        }


def read_coverage(db: sqlite3.Connection, film_id: str, edition: int) -> dict:
    manifest = read_edition(db, film_id, edition)
    marks = read_marks(db, film_id)
    units = []
    for unit in manifest.units:
        marked = tuple((segment_id, marks[segment_id]) for segment_id in unit.segment_ids
                       if segment_id in marks)
        units.append(UnitCoverage(unit, marked).as_dict())
    return {'film_id': film_id, 'edition': edition, 'units': units}
