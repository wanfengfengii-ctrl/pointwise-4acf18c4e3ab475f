import sqlite3

from release.manifest import EditionManifest, load_manifest


class UnknownEdition(LookupError):
    pass


def read_edition(db: sqlite3.Connection, film_id: str, edition: int) -> EditionManifest:
    manifest = load_manifest(db, film_id, edition)
    if manifest is None:
        raise UnknownEdition(f'片次 {film_id} 没有发行第 {edition} 版')
    return manifest
