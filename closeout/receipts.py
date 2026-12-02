import json
import sqlite3
from dataclasses import dataclass


class RequestNumberConflict(ValueError):
    pass


@dataclass(frozen=True)
class Receipt:
    film_id: str
    request_id: str
    operation: str
    parameters: dict
    result: dict


def initialize_receipts(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS receipts (
            film_id TEXT NOT NULL REFERENCES films(film_id),
            request_id TEXT NOT NULL,
            operation TEXT NOT NULL,
            parameters_json TEXT NOT NULL,
            result_json TEXT NOT NULL,
            PRIMARY KEY (film_id, request_id)
        )
    ''')


def _encode(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def find_receipt(db: sqlite3.Connection, film_id: str, request_id: str) -> Receipt | None:
    row = db.execute('''
        SELECT operation, parameters_json, result_json FROM receipts
        WHERE film_id = ? AND request_id = ?
    ''', (film_id, request_id)).fetchone()
    if row is None:
        return None
    operation, parameters, result = row
    return Receipt(film_id, request_id, operation, json.loads(parameters), json.loads(result))


def match_receipt(db: sqlite3.Connection, film_id: str, request_id: str,
                  operation: str, parameters: dict) -> Receipt | None:
    receipt = find_receipt(db, film_id, request_id)
    if receipt is not None:
        if receipt.operation != operation or _encode(receipt.parameters) != _encode(parameters):
            raise RequestNumberConflict(f'请求号 {request_id} 已用于其他操作或参数')
    return receipt


def store_receipt(db: sqlite3.Connection, receipt: Receipt) -> None:
    db.execute('INSERT INTO receipts VALUES (?, ?, ?, ?, ?)',
               (receipt.film_id, receipt.request_id, receipt.operation,
                _encode(receipt.parameters), json.dumps(receipt.result, allow_nan=False)))
