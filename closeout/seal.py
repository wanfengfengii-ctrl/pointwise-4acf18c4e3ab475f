import sqlite3

from closeout.receipts import Receipt, match_receipt, store_receipt
from closeout.snapshot import ArchiveSnapshot, load_snapshot, store_snapshot
from joint.storage import load_group, load_joint_archive, store_joint_archive
from release.revisions import current_edition_number
from review.coverage import read_coverage


class NoEditionToSeal(ValueError):
    pass


def seal_film(db: sqlite3.Connection, film_id: str, request_id: str) -> dict:
    parameters = {'film_id': film_id}
    receipt = match_receipt(db, film_id, request_id, 'seal', parameters)
    if receipt is not None:
        return receipt.result

    # 双席组先做欠席/欠据检查；未齐备时抛待办，不产生成功原执。
    from joint.actions import joint_seal_pending
    joint_seal_pending(db, film_id)

    group = load_group(db, film_id)
    snapshot = load_snapshot(db, film_id)
    if snapshot is None:
        if group is not None:
            edition = group.edition
        else:
            edition = current_edition_number(db, film_id)
            if edition is None:
                raise NoEditionToSeal(f'片次 {film_id} 没有可结片的发行版')
        coverage = read_coverage(db, film_id, edition)
        snapshot = ArchiveSnapshot(film_id, edition, request_id, coverage['units'])
        store_snapshot(db, snapshot)
        if group is not None:
            joint_payload = _build_joint_payload(db, group.film_id)
            store_joint_archive(db, group.film_id, joint_payload)
    result = snapshot.result(request_id)
    joint_archive = load_joint_archive(db, film_id)
    if joint_archive is not None:
        result = {**result, 'joint_review': joint_archive}
    store_receipt(db, Receipt(film_id, request_id, 'seal', parameters, result))
    return result


def _build_joint_payload(db: sqlite3.Connection, film_id: str) -> dict:
    from closeout.receipts import find_receipt
    from joint.storage import load_claims

    claims = load_claims(db, film_id)
    claim_originals = {}
    proof_ids_by_seat = {}
    for seat, claim in claims.items():
        original = find_receipt(db, film_id, claim.request_id)
        claim_originals[seat] = original.result
        fixed = claim.fixed_proof_ids or claim.proof_ids
        if fixed is not None:
            proof_ids_by_seat[seat] = list(fixed)
    return {'claims': claim_originals, 'proof_ids_by_seat': proof_ids_by_seat}
