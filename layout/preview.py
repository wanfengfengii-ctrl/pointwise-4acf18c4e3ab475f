import sqlite3

from layout.checks import validate_partition
from layout.drafts import Draft
from layout.grouping import GroupPreview, compose_group
from source.films import read_track
from source.segments import read_segments


def preview_draft(db: sqlite3.Connection, draft: Draft) -> tuple[GroupPreview, ...]:
    track = read_track(db, draft.film_id)
    segments = read_segments(db, track.film_id)
    validate_partition(draft, segments)
    return tuple(
        compose_group(tuple(segments[segment_id] for segment_id in group))
        for group in draft.groups
    )
