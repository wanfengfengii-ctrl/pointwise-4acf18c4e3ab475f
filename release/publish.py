import sqlite3

from layout.drafts import make_draft
from layout.preview import preview_draft
from release.manifest import EditionManifest, insert_manifest
from release.revisions import next_edition_number
from release.units import freeze_units


def publish_edition(db: sqlite3.Connection, film_id: str, groups: object) -> dict:
    draft = make_draft(film_id, groups)
    preview = preview_draft(db, draft)
    manifest = EditionManifest(film_id, next_edition_number(db, film_id), freeze_units(preview))
    insert_manifest(db, manifest)
    return manifest.as_dict()
