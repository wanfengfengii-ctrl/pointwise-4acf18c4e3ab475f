"""双席审阅交片的业务入口。"""

import sqlite3

from closeout.receipts import Receipt, match_receipt, store_receipt
from closeout.snapshot import load_snapshot
from joint.assignment import plan_assignment
from joint.storage import (
    SEATS,
    JointClaim,
    JointGroup,
    JointInvalidRequest,
    JointProof,
    JointReviewConflict,
    PendingJointSeal,
    UnknownJointGroup,
    fix_claim,
    insert_claim,
    insert_group,
    insert_proof,
    load_active_proofs,
    load_claims,
    load_group,
    load_proof,
    mark_proof_withdrawn,
)
from release.reader import read_edition
from release.revisions import current_edition_number
from review.pages import read_page
from review.selection import resolve_selection
from review.submit import FilmSealed

# 全服务统一首单口径：deferred 先承诺交片，两席领齐时固定实际用据。
JOINT_POLICY = 'deferred'


def _group_or_raise(db: sqlite3.Connection, film_id: str) -> JointGroup:
    group = load_group(db, film_id)
    if group is None:
        raise UnknownJointGroup(f'片次 {film_id} 未启用双席审阅交片')
    return group


def _edition_segments(db: sqlite3.Connection, film_id: str, edition: int) -> tuple[str, ...]:
    manifest = read_edition(db, film_id, edition)
    return tuple(dict.fromkeys(segment_id
                               for unit in manifest.units
                               for segment_id in unit.segment_ids))


def _proof_result(proof: JointProof, group: JointGroup) -> dict:
    return {
        'operation': 'review-proof',
        'request_id': proof.proof_id,
        'film_id': proof.film_id,
        'edition': group.edition,
        'page_id': proof.page_id,
        'proof_id': proof.proof_id,
        'seats': list(proof.seats),
        'segment_ids': list(proof.segment_ids),
    }


def _claim_result(claim: JointClaim, group: JointGroup) -> dict:
    return {
        'operation': 'joint-claim',
        'request_id': claim.request_id,
        'film_id': claim.film_id,
        'edition': group.edition,
        'seat': claim.seat,
        'proof_ids': None if claim.proof_ids is None else list(claim.proof_ids),
    }


def open_joint_review(db: sqlite3.Connection, film_id: str, edition: int,
                      request_id: str) -> dict:
    parameters = {'film_id': film_id, 'edition': edition}
    receipt = match_receipt(db, film_id, request_id, 'joint-review', parameters)
    if receipt is not None:
        return receipt.result
    if load_snapshot(db, film_id) is not None:
        raise FilmSealed(f'片次 {film_id} 已结片')
    current = current_edition_number(db, film_id)
    if current is None:
        from source.films import UnknownTrack
        raise UnknownTrack(f'片次 {film_id} 没有已登记字幕轨')
    if edition != current:
        raise JointReviewConflict(f'开组版 {edition} 不是片次 {film_id} 的当前版 {current}')
    if load_group(db, film_id) is not None:
        raise JointReviewConflict(f'片次 {film_id} 已开过双席审阅组')
    group = JointGroup(film_id, edition, request_id, JOINT_POLICY)
    insert_group(db, group)
    result = {
        'operation': 'joint-review',
        'request_id': request_id,
        'film_id': film_id,
        'edition': edition,
        'policy': JOINT_POLICY,
    }
    store_receipt(db, Receipt(film_id, request_id, 'joint-review', parameters, result))
    return result


def checkout_proof(db: sqlite3.Connection, page_id: int, unit_ids: object,
                   seats: object, request_id: str) -> dict:
    page = read_page(db, page_id)
    parameters = {'page_id': page_id, 'unit_ids': unit_ids, 'seats': seats}
    receipt = match_receipt(db, page.film_id, request_id, 'review-proof', parameters)
    if receipt is not None:
        return receipt.result
    if load_snapshot(db, page.film_id) is not None:
        raise FilmSealed(f'片次 {page.film_id} 已结片')
    group = _group_or_raise(db, page.film_id)
    if page.edition != group.edition:
        raise JointReviewConflict(
            f'审阅页属于第 {page.edition} 版，双席组开组版为第 {group.edition} 版')
    if not isinstance(seats, list) or not seats:
        raise JointInvalidRequest('seats 须为非空数组')
    if any(not isinstance(seat, str) for seat in seats):
        raise JointInvalidRequest('席位须为 text 或 easy')
    if len(set(seats)) != len(seats):
        raise JointInvalidRequest('适用席不可重复')
    if any(seat not in SEATS for seat in seats):
        raise JointInvalidRequest('席位须为 text 或 easy')
    segment_ids = resolve_selection(db, page, unit_ids)
    proof = JointProof(page.film_id, request_id, page_id, segment_ids,
                       tuple(seats), False)
    insert_proof(db, proof)
    result = _proof_result(proof, group)
    store_receipt(db, Receipt(page.film_id, request_id, 'review-proof', parameters, result))
    return result


def submit_joint_claim(db: sqlite3.Connection, film_id: str, seat: object,
                       request_id: str) -> dict:
    parameters = {'film_id': film_id, 'seat': seat}
    receipt = match_receipt(db, film_id, request_id, 'joint-claim', parameters)
    if receipt is not None:
        return receipt.result
    if load_snapshot(db, film_id) is not None:
        raise FilmSealed(f'片次 {film_id} 已结片')
    group = _group_or_raise(db, film_id)
    if not isinstance(seat, str) or seat not in SEATS:
        raise JointInvalidRequest('席位须为 text 或 easy')
    claims = load_claims(db, film_id)
    if seat in claims:
        raise JointReviewConflict(f'席位 {seat} 已领取首单')
    proofs = load_active_proofs(db, film_id)
    segments = _edition_segments(db, film_id, group.edition)
    fixed = {claimed.seat: (claimed.fixed_proof_ids or claimed.proof_ids)
             for claimed in claims.values()
             if claimed.fixed_proof_ids is not None or claimed.proof_ids is not None}
    assignment = plan_assignment(proofs, segments, fixed)
    if assignment is None:
        raise JointReviewConflict('当前有效原据无法为两席配齐互不共用的覆盖')
    proof_ids = assignment[seat]
    if group.policy == 'fixed':
        claim = JointClaim(film_id, seat, request_id, proof_ids)
        insert_claim(db, claim)
    else:
        # deferred：首单先作交片承诺，两席领齐时才固定双方实际用据。
        if not claims:
            claim = JointClaim(film_id, seat, request_id, None)
            insert_claim(db, claim)
        else:
            claim = JointClaim(film_id, seat, request_id, proof_ids)
            insert_claim(db, claim)
            for other_seat, other_proof_ids in assignment.items():
                if other_seat != seat:
                    fix_claim(db, film_id, other_seat, other_proof_ids)
    result = _claim_result(claim, group)
    store_receipt(db, Receipt(film_id, request_id, 'joint-claim', parameters, result))
    return result


def return_proof(db: sqlite3.Connection, film_id: str, proof_id: object,
                 request_id: str) -> dict:
    parameters = {'film_id': film_id, 'proof_id': proof_id}
    receipt = match_receipt(db, film_id, request_id, 'review-proof-return', parameters)
    if receipt is not None:
        return receipt.result
    if load_snapshot(db, film_id) is not None:
        raise FilmSealed(f'片次 {film_id} 已结片')
    group = _group_or_raise(db, film_id)
    if not isinstance(proof_id, str) or not proof_id:
        raise JointInvalidRequest('proof_id 须为非空字符串')
    proof = load_proof(db, film_id, proof_id)
    if proof is None:
        raise UnknownJointGroup(f'片次 {film_id} 找不到原据 {proof_id}')
    if proof.withdrawn:
        raise JointReviewConflict(f'原据 {proof_id} 已撤回')
    claims = load_claims(db, film_id)
    fixed = {claim.seat: (claim.fixed_proof_ids or claim.proof_ids)
             for claim in claims.values()
             if claim.fixed_proof_ids is not None or claim.proof_ids is not None}
    for seat, proof_ids in fixed.items():
        if proof_id in proof_ids:
            raise JointReviewConflict(f'原据 {proof_id} 已是席位 {seat} 的固定用据')
    remaining = tuple(item for item in load_active_proofs(db, film_id)
                      if item.proof_id != proof_id)
    segments = _edition_segments(db, film_id, group.edition)
    if plan_assignment(remaining, segments, fixed) is None:
        raise JointReviewConflict('撤回后已有首单将无法由两席共同兑现')
    mark_proof_withdrawn(db, film_id, proof_id)
    result = {
        'operation': 'review-proof-return',
        'request_id': request_id,
        'film_id': film_id,
        'proof_id': proof_id,
    }
    store_receipt(db, Receipt(film_id, request_id, 'review-proof-return',
                              parameters, result))
    return result


def read_joint_status(db: sqlite3.Connection, film_id: str) -> dict:
    group = _group_or_raise(db, film_id)
    proofs = load_active_proofs(db, film_id)
    claims = load_claims(db, film_id)
    result = {
        'film_id': film_id,
        'edition': group.edition,
        'policy': group.policy,
        'valid_proofs': [_proof_result(proof, group) for proof in proofs],
    }
    if claims:
        result['claims'] = {seat: _claim_result(claim, group)
                            for seat, claim in claims.items()}
    fixed = {seat: list(claim.fixed_proof_ids or claim.proof_ids)
             for seat, claim in claims.items()
             if claim.fixed_proof_ids is not None or claim.proof_ids is not None}
    if fixed:
        result['proof_ids_by_seat'] = fixed
    return result


def joint_seal_pending(db: sqlite3.Connection, film_id: str) -> dict | None:
    """组内 /seal 的双席待办检查；非双席片次返回 None 走原结片流程。"""
    group = load_group(db, film_id)
    if group is None:
        return None
    claims = load_claims(db, film_id)
    missing_seats = [seat for seat in SEATS if seat not in claims]
    proofs = load_active_proofs(db, film_id)
    segments = _edition_segments(db, film_id, group.edition)
    fixed = {seat: (claim.fixed_proof_ids or claim.proof_ids)
             for seat, claim in claims.items()
             if claim.fixed_proof_ids is not None or claim.proof_ids is not None}
    missing_evidence = plan_assignment(proofs, segments, fixed) is None
    if not missing_seats and not missing_evidence:
        return None
    raise PendingJointSeal({
        'film_id': film_id,
        'edition': group.edition,
        'missing_seats': missing_seats,
        'missing_evidence': missing_evidence,
    })
