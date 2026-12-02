"""双席用据配给：为两席寻找互不共用且覆盖全版原段的有效原据组合。"""

from joint.storage import JointProof, SEATS


def _covers(segments: frozenset[str], proofs: list[JointProof]) -> list[tuple[str, ...]]:
    """列出能够完整覆盖全部原段的非冗余原据组合，按原据号字典序枚举。"""
    usable = [proof for proof in sorted(proofs, key=lambda item: item.proof_id)
              if proof.segment_set <= segments]
    solutions: set[tuple[str, ...]] = set()

    def search(remaining: frozenset[str], chosen: tuple[str, ...]) -> None:
        if not remaining:
            solutions.add(chosen)
            return
        candidate = next(iter(remaining))
        for proof in usable:
            if proof.proof_id in chosen or candidate not in proof.segment_set:
                continue
            search(remaining - proof.segment_set, chosen + (proof.proof_id,))

    search(segments, ())
    return sorted(solutions, key=lambda ids: (len(ids), ids))


def plan_assignment(proofs: tuple[JointProof, ...], segments: tuple[str, ...],
                    fixed_by_seat: dict[str, tuple[str, ...]]
                    ) -> dict[str, tuple[str, ...]] | None:
    """返回按席列的原据号配给；已固定席照其原据核验，其余席寻找可行组合。

    每张原据整张只能供一席，同一原据不得在两席间共用。无法配齐时返回 None。
    """
    target = frozenset(segments)
    by_id = {proof.proof_id: proof for proof in proofs}
    assigned: dict[str, tuple[str, ...]] = {}
    used: set[str] = set()
    for seat, proof_ids in fixed_by_seat.items():
        if not proof_ids or len(set(proof_ids)) != len(proof_ids):
            return None
        covered: set[str] = set()
        for proof_id in proof_ids:
            proof = by_id.get(proof_id)
            if proof is None or seat not in proof.seats or proof_id in used:
                return None
            covered.update(proof.segment_ids)
            used.add(proof_id)
        if not target <= covered:
            return None
        assigned[seat] = tuple(proof_ids)

    open_seats = [seat for seat in SEATS if seat not in assigned]
    options: dict[str, list[tuple[str, ...]]] = {}
    for seat in open_seats:
        seat_proofs = [proof for proof in proofs
                       if seat in proof.seats and proof.proof_id not in used]
        options[seat] = _covers(target, seat_proofs)
        if not options[seat]:
            return None

    def fill(position: int, taken: frozenset[str]) -> dict[str, tuple[str, ...]] | None:
        if position == len(open_seats):
            return {}
        seat = open_seats[position]
        for cover in options[seat]:
            cover_set = frozenset(cover)
            if cover_set & taken:
                continue
            rest = fill(position + 1, taken | cover_set)
            if rest is not None:
                return {seat: cover, **rest}
        return None

    rest = fill(0, frozenset(used))
    if rest is None:
        return None
    return {**assigned, **rest}
