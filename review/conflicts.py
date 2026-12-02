import sqlite3

from review.changes import changes_after
from review.pages import ReviewPage


class ReviewConflict(ValueError):
    pass


def check_conflicts(db: sqlite3.Connection, page: ReviewPage, segment_ids: tuple[str, ...]) -> None:
    touched = {change.segment_id for change in changes_after(db, page.film_id, page.cutoff)}
    conflicts = [segment_id for segment_id in segment_ids if segment_id in touched]
    if conflicts:
        raise ReviewConflict('开页后实际变更的所选原段：' + '、'.join(conflicts))
