"""Beets library helpers: load library, resolve items by path, get album items, update track numbers."""

from __future__ import annotations

import logging
import os
from pathlib import Path

import beets
from beets import dbcore
from beets.library import Item, Library, ReadError, WriteError
from beets.util import bytestring_path, normpath

log = logging.getLogger(__name__)


def load_library(library_db_path: str | None) -> Library:
    """Open the beets library. If library_db_path is None, use beets config."""
    if library_db_path is not None:
        path = bytestring_path(normpath(os.path.abspath(os.path.expanduser(library_db_path))))
        directory = os.path.dirname(os.fsdecode(path))
        return Library(path, directory)
    # Use beets config
    beets.config.read()
    from beets.ui import get_path_formats, get_replacements

    dbpath = bytestring_path(beets.config["library"].as_filename())
    directory = beets.config["directory"].as_filename()
    return Library(dbpath, directory, get_path_formats(), get_replacements())


def item_from_path(lib: Library, path: Path | str) -> Item | None:
    """Return the library item for the given file path, or None if not in the library."""
    path_resolved = Path(path).resolve()
    path_bytes = bytestring_path(normpath(str(path_resolved)))
    query = dbcore.MatchQuery("path", path_bytes)
    results = list(lib.items(query))
    return results[0] if results else None


def items_for_album(lib: Library, item: Item) -> list[Item]:
    """Return all items in the library with the same album name and artist as this item.

    Uses the exact album and albumartist strings from the given item (the one you
    looked up by path), so we find the same cohort even when album_id is blank in the DB.
    If albumartist is empty on the item, we match by artist instead so we still find
    siblings that have albumartist="" and artist set.
    """
    album_name = item.album or ""
    album_artist = item.albumartist or item.artist or ""

    if not album_name:
        return []
    # Match album, and for artist: either albumartist matches, or albumartist is
    # empty and artist matches (DB often has "" for albumartist with artist set).
    artist_clause = dbcore.OrQuery(
        [
            dbcore.MatchQuery("albumartist", album_artist),
            dbcore.AndQuery(
                [
                    dbcore.MatchQuery("albumartist", ""),
                    dbcore.MatchQuery("artist", album_artist),
                ]
            ),
        ]
    )
    query = dbcore.AndQuery(
        [
            dbcore.MatchQuery("album", album_name),
            artist_clause,
        ]
    )
    return list(lib.items(query))


def update_track_number(item: Item, track_num: int, dry_run: bool) -> None:
    """Set item.track to track_num, update the DB, and write tags to the file on disk. No-op if dry_run."""
    if dry_run:
        log.debug("dry-run: would set %s track %s -> %s", item.path, item.track, track_num)
        return
    item.track = track_num
    item.store()
    try:
        item.write()
    except (ReadError, WriteError) as e:
        log.warning("Could not write tags to file %s: %s", item.path, e)
