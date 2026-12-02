import json
import sqlite3
from dataclasses import dataclass

SEATS = ('text', 'easy')


class JointInvalidRequest(ValueError):
    pass


class UnknownJointGroup(LookupError):
    pass


class JointReviewConflict(ValueError):
    pass


class PendingJointSeal(Exception):
    def __init__(self, payload: dict):
        super().__init__('双席交片尚未齐备')
        self.payload = payload


@dataclass(frozen=True)
class JointGroup:
    film_id: str
    edition: int
    request_id: str
    policy: str


@dataclass(frozen=True)
class JointProof:
    film_id: str
    proof_id: str
    page_id: int
    segment_ids: tuple[str, ...]
    seats: tuple[str, ...]
    withdrawn: bool

    @property
    def segment_set(self) -> frozenset[str]:
        return frozenset(self.segment_ids)


@dataclass(frozen=True)
class JointClaim:
    film_id: str
    seat: str
    request_id: str
    proof_ids: tuple[str, ...] | None  # None 表示 deferred 政策下尚未定据的交片承诺
    fixed_proof_ids: tuple[str, ...] | None = None  # 两席领齐后固定的实际用据


def initialize_joint(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS joint_review_groups (
            film_id TEXT PRIMARY KEY REFERENCES films(film_id),
            edition INTEGER NOT NULL,
            request_id TEXT NOT NULL,
            policy TEXT NOT NULL
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS joint_review_proofs (
            film_id TEXT NOT NULL,
            proof_id TEXT NOT NULL,
            page_id INTEGER NOT NULL,
            segment_ids_json TEXT NOT NULL,
            seats_json TEXT NOT NULL,
            withdrawn INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (film_id, proof_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS joint_review_claims (
            film_id TEXT NOT NULL,
            seat TEXT NOT NULL,
            request_id TEXT NOT NULL,
            proof_ids_json TEXT,
            fixed_proof_ids_json TEXT,
            PRIMARY KEY (film_id, seat)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS joint_archives (
            film_id TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL
        )
    ''')


def load_group(db: sqlite3.Connection, film_id: str) -> JointGroup | None:
    row = db.execute('''
        SELECT edition, request_id, policy FROM joint_review_groups WHERE film_id = ?
    ''', (film_id,)).fetchone()
    if row is None:
        return None
    edition, request_id, policy = row
    return JointGroup(film_id, edition, request_id, policy)


def insert_group(db: sqlite3.Connection, group: JointGroup) -> None:
    db.execute('INSERT INTO joint_review_groups VALUES (?, ?, ?, ?)',
               (group.film_id, group.edition, group.request_id, group.policy))


def _proof_from_row(row: tuple) -> JointProof:
    film_id, proof_id, page_id, segment_ids_json, seats_json, withdrawn = row
    return JointProof(
        film_id=film_id,
        proof_id=proof_id,
        page_id=page_id,
        segment_ids=tuple(json.loads(segment_ids_json)),
        seats=tuple(json.loads(seats_json)),
        withdrawn=bool(withdrawn),
    )


def load_proofs(db: sqlite3.Connection, film_id: str) -> tuple[JointProof, ...]:
    rows = db.execute('''
        SELECT film_id, proof_id, page_id, segment_ids_json, seats_json, withdrawn
        FROM joint_review_proofs WHERE film_id = ? ORDER BY rowid
    ''', (film_id,))
    return tuple(_proof_from_row(row) for row in rows)


def load_active_proofs(db: sqlite3.Connection, film_id: str) -> tuple[JointProof, ...]:
    return tuple(proof for proof in load_proofs(db, film_id) if not proof.withdrawn)


def load_proof(db: sqlite3.Connection, film_id: str, proof_id: str) -> JointProof | None:
    row = db.execute('''
        SELECT film_id, proof_id, page_id, segment_ids_json, seats_json, withdrawn
        FROM joint_review_proofs WHERE film_id = ? AND proof_id = ?
    ''', (film_id, proof_id)).fetchone()
    return None if row is None else _proof_from_row(row)


def insert_proof(db: sqlite3.Connection, proof: JointProof) -> None:
    db.execute('INSERT INTO joint_review_proofs VALUES (?, ?, ?, ?, ?, ?)',
               (proof.film_id, proof.proof_id, proof.page_id,
                json.dumps(list(proof.segment_ids)), json.dumps(list(proof.seats)),
                1 if proof.withdrawn else 0))


def mark_proof_withdrawn(db: sqlite3.Connection, film_id: str, proof_id: str) -> None:
    db.execute('''
        UPDATE joint_review_proofs SET withdrawn = 1 WHERE film_id = ? AND proof_id = ?
    ''', (film_id, proof_id))


def load_claims(db: sqlite3.Connection, film_id: str) -> dict[str, JointClaim]:
    rows = db.execute('''
        SELECT seat, request_id, proof_ids_json, fixed_proof_ids_json
        FROM joint_review_claims WHERE film_id = ? ORDER BY rowid
    ''', (film_id,))
    claims = {}
    for seat, request_id, proof_ids_json, fixed_json in rows:
        proof_ids = None if proof_ids_json is None else tuple(json.loads(proof_ids_json))
        fixed = None if fixed_json is None else tuple(json.loads(fixed_json))
        claims[seat] = JointClaim(film_id, seat, request_id, proof_ids, fixed)
    return claims


def insert_claim(db: sqlite3.Connection, claim: JointClaim) -> None:
    payload = None if claim.proof_ids is None else json.dumps(list(claim.proof_ids))
    fixed = None if claim.fixed_proof_ids is None else json.dumps(list(claim.fixed_proof_ids))
    db.execute('INSERT INTO joint_review_claims VALUES (?, ?, ?, ?, ?)',
               (claim.film_id, claim.seat, claim.request_id, payload, fixed))


def fix_claim(db: sqlite3.Connection, film_id: str, seat: str,
              proof_ids: tuple[str, ...]) -> None:
    db.execute('''
        UPDATE joint_review_claims SET fixed_proof_ids_json = ?
        WHERE film_id = ? AND seat = ?
    ''', (json.dumps(list(proof_ids)), film_id, seat))


def store_joint_archive(db: sqlite3.Connection, film_id: str, payload: dict) -> None:
    db.execute('INSERT INTO joint_archives VALUES (?, ?)',
               (film_id, json.dumps(payload, allow_nan=False)))


def load_joint_archive(db: sqlite3.Connection, film_id: str) -> dict | None:
    row = db.execute('SELECT payload_json FROM joint_archives WHERE film_id = ?',
                     (film_id,)).fetchone()
    return None if row is None else json.loads(row[0])
