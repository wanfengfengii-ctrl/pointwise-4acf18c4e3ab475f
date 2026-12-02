from dataclasses import dataclass


class InvalidDraft(ValueError):
    pass


@dataclass(frozen=True)
class Draft:
    film_id: str
    groups: tuple[tuple[str, ...], ...]


def make_draft(film_id: str, groups: object) -> Draft:
    if not isinstance(groups, list):
        raise InvalidDraft('groups 须为有序数组')
    ordered = []
    for position, group in enumerate(groups, 1):
        if not isinstance(group, list):
            raise InvalidDraft(f'第 {position} 组须为数组')
        if any(not isinstance(segment_id, str) or not segment_id for segment_id in group):
            raise InvalidDraft(f'第 {position} 组含无效原段号')
        ordered.append(tuple(group))
    return Draft(film_id, tuple(ordered))
