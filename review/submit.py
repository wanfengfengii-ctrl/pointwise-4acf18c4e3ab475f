import sqlite3

from closeout.receipts import Receipt, match_receipt, store_receipt
from closeout.snapshot import load_snapshot
from review.changes import append_changes
from review.conflicts import check_conflicts
from review.pages import read_page
from review.selection import resolve_selection


class FilmSealed(ValueError):
    pass


class InvalidReviewMark(ValueError):
    pass


def submit_review(db: sqlite3.Connection, page_id: int, unit_ids: object,
                  mark: object, request_id: str) -> dict:
    page = read_page(db, page_id)
    parameters = {'page_id': page_id, 'unit_ids': unit_ids, 'mark': mark}
    receipt = match_receipt(db, page.film_id, request_id, 'submit', parameters)
    if receipt is not None:
        return receipt.result
    if load_snapshot(db, page.film_id) is not None:
        raise FilmSealed(f'片次 {page.film_id} 已结片')
    if not isinstance(mark, str) or not mark:
        raise InvalidReviewMark('标记值须为非空字符串')
    segment_ids = resolve_selection(db, page, unit_ids)
    check_conflicts(db, page, segment_ids)
    changed = append_changes(db, page.film_id, segment_ids, mark)
    result = {
        'operation': 'submit',
        'request_id': request_id,
        'film_id': page.film_id,
        'edition': page.edition,
        'page_id': page.page_id,
        'mark': mark,
        'segment_ids': list(segment_ids),
        'changed_segment_ids': changed,
    }
    store_receipt(db, Receipt(page.film_id, request_id, 'submit', parameters, result))
    return result
