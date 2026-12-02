import sqlite3

from closeout.receipts import find_receipt


class UnknownRequest(LookupError):
    pass


def lookup_request(db: sqlite3.Connection, film_id: str, request_id: str) -> dict:
    receipt = find_receipt(db, film_id, request_id)
    if receipt is None:
        raise UnknownRequest(f'片次 {film_id} 找不到成功请求号 {request_id}')
    return receipt.result
