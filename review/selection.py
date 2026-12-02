import sqlite3

from release.reader import read_edition
from review.pages import ReviewPage


class InvalidReviewUnit(ValueError):
    pass


def resolve_selection(db: sqlite3.Connection, page: ReviewPage,
                      unit_ids: object) -> tuple[str, ...]:
    if not isinstance(unit_ids, list) or not unit_ids:
        raise InvalidReviewUnit('至少选择该页的一个显示单元')
    units = read_edition(db, page.film_id, page.edition).units
    by_id = {unit.unit_id: unit for unit in units}
    for unit_id in unit_ids:
        if type(unit_id) is not int or unit_id not in by_id:
            raise InvalidReviewUnit(f'审阅页 {page.page_id} 没有所选单元 {unit_id}')
    members = (segment_id for unit_id in unit_ids for segment_id in by_id[unit_id].segment_ids)
    return tuple(dict.fromkeys(members))
