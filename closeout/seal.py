import sqlite3

from closeout.receipts import Receipt, match_receipt, store_receipt
from closeout.snapshot import ArchiveSnapshot, load_snapshot, store_snapshot
from release.revisions import current_edition_number
from review.coverage import read_coverage


class NoEditionToSeal(ValueError):
    pass


def seal_film(db: sqlite3.Connection, film_id: str, request_id: str) -> dict:
    parameters = {'film_id': film_id}
    receipt = match_receipt(db, film_id, request_id, 'seal', parameters)
    if receipt is not None:
        return receipt.result
    snapshot = load_snapshot(db, film_id)
    if snapshot is None:
        edition = current_edition_number(db, film_id)
        if edition is None:
            raise NoEditionToSeal(f'片次 {film_id} 没有可结片的发行版')
        coverage = read_coverage(db, film_id, edition)
        snapshot = ArchiveSnapshot(film_id, edition, request_id, coverage['units'])
        store_snapshot(db, snapshot)
    result = snapshot.result(request_id)
    store_receipt(db, Receipt(film_id, request_id, 'seal', parameters, result))
    return result
