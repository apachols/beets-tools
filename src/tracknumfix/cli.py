"""CLI entrypoint for fix-track-num."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from tracknumfix.beets_integration import (
    item_from_path,
    items_for_album,
    load_library,
    update_track_number,
)
from tracknumfix.mapping import match_tracks
from tracknumfix.musicbrainz_client import (
    fetch_recording_by_id,
    fetch_release_by_id,
    tracklist_from_release_data,
)

log = logging.getLogger(__name__)


def _get_mb_trackid(path: Path, lib=None) -> str | None:
    """Get MusicBrainz recording ID from file metadata, or from beets if in library."""
    try:
        from beets.util import syspath
        from mediafile import MediaFile

        mf = MediaFile(syspath(path))
        rid = getattr(mf, "mb_trackid", None) if mf else None
        if rid:
            return rid
    except Exception as e:
        log.debug("Could not read mb_trackid from file: %s", e)
    if lib is not None:
        item = item_from_path(lib, path)
        if item is not None:
            return getattr(item, "mb_trackid", None) or None
    return None


def _cmd_fix(args: argparse.Namespace) -> None:
    path = args.path.resolve()
    if not path.is_file():
        log.error("File not found: %s", path)
        sys.exit(1)

    lib = load_library(args.library_db)
    item = item_from_path(lib, path)
    if item is None:
        log.error("Path not in beets library: %s", path)
        sys.exit(1)

    # Resolve release via mb_trackid → recording → first release (beets matching is more reliable)
    mb_trackid = _get_mb_trackid(path, lib)
    if not mb_trackid:
        log.error(
            "No mb_trackid (MusicBrainz recording ID) on item or in file metadata: %s. "
            "Import with beets musicbrainz plugin to get recording IDs.",
            path,
        )
        sys.exit(1)

    rec_data = fetch_recording_by_id(mb_trackid)
    if rec_data is None:
        log.error("Could not fetch recording from MusicBrainz for %s", mb_trackid)
        sys.exit(1)

    release_list = (rec_data.get("recording") or {}).get("release-list") or []
    if not release_list:
        log.error("Recording has no releases on MusicBrainz: %s", mb_trackid)
        sys.exit(1)

    first_release_id = release_list[0].get("id")
    if not first_release_id:
        log.error("First release in list has no id")
        sys.exit(1)

    release_data = fetch_release_by_id(first_release_id)
    if release_data is None:
        log.error("Could not fetch release %s from MusicBrainz", first_release_id)
        sys.exit(1)

    remote_tracks = tracklist_from_release_data(release_data)
    if not remote_tracks:
        log.error("Release %s has no tracklist", first_release_id)
        sys.exit(1)

    log.info("Using MusicBrainz release %s (%d tracks)", first_release_id, len(remote_tracks))

    album_items = items_for_album(lib, item)
    if not album_items:
        log.info("No local tracks found for this album.")
        sys.exit(0)

    dry_run = not args.apply
    updates = match_tracks(album_items, remote_tracks)
    if not updates:
        log.info("No items with track=0 to update, or no matches found.")
        sys.exit(0)

    log.info("Planned updates (release %s):", first_release_id)
    for it, new_track in sorted(
        updates.items(),
        key=lambda x: (getattr(x[0], "disc", 1), getattr(x[0], "track", 0), x[0].title or ""),
    ):
        label = it.title or os.fsdecode(it.path)
        log.info("  %s -> track %s", label, new_track)

    if dry_run:
        log.info("Dry-run: no changes written. Use --apply to write.")
        sys.exit(0)

    with lib.transaction():
        for it, new_track in updates.items():
            update_track_number(it, new_track, dry_run=False)
    log.info("Updated %d item(s).", len(updates))


def _cmd_recording(args: argparse.Namespace) -> None:
    path = args.path.resolve()
    if not path.is_file():
        log.error("File not found: %s", path)
        sys.exit(1)

    try:
        lib = load_library(args.library_db)
    except Exception as e:
        log.debug("Could not load beets library (will only read from file): %s", e)
        lib = None
    mb_trackid = _get_mb_trackid(path, lib)
    if not mb_trackid:
        log.error(
            "No mb_trackid (MusicBrainz recording ID) in file metadata or beets library: %s",
            path,
        )
        sys.exit(1)

    log.info("mb_trackid = %s", mb_trackid)
    data = fetch_recording_by_id(mb_trackid)
    if data is None:
        log.error("Could not fetch recording from MusicBrainz.")
        sys.exit(1)

    print(json.dumps(data, indent=2, default=str))

    # Fetch and print the first release from the recording's release-list
    release_list = (data.get("recording") or {}).get("release-list") or []
    if release_list:
        first_release_id = release_list[0].get("id")
        if first_release_id:
            log.info("Fetching release %s (first in recording's release-list)", first_release_id)
            release_data = fetch_release_by_id(first_release_id)
            if release_data is not None:
                print(json.dumps(release_data, indent=2, default=str))

                # Find the track on this release whose recording.id matches our mb_trackid
                release_obj = release_data.get("release") or {}
                for medium in release_obj.get("medium-list") or []:
                    for track in medium.get("track-list") or []:
                        rec = track.get("recording") or {}
                        if rec.get("id") == mb_trackid:
                            log.info(
                                "Track on release: position=%s number=%s (recording id=%s)",
                                track.get("position"),
                                track.get("number"),
                                mb_trackid,
                            )
                            print(json.dumps(track, indent=2, default=str))
                            break
                    else:
                        continue
                    break
            else:
                log.warning("Could not fetch release %s", first_release_id)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fix missing track numbers (track=0) in beets using MusicBrainz, or look up a recording by mb_trackid.",
    )
    parser.add_argument(
        "--library-db",
        metavar="PATH",
        default=None,
        help="Beets library database path (default: from beets config)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Verbose logging",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # fix: fix track numbers for an album
    fix_p = subparsers.add_parser("fix", help="Fix track numbers for the album of the given file")
    fix_p.add_argument(
        "path",
        type=Path,
        help="Path to one audio file that belongs to the target album",
    )
    fix_p.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Only print what would be changed (default: True)",
    )
    fix_p.add_argument(
        "--apply",
        action="store_true",
        help="Apply changes to the library (disables dry-run)",
    )
    fix_p.set_defaults(func=_cmd_fix)

    # recording: look up recording by mb_trackid from file
    rec_p = subparsers.add_parser(
        "recording",
        help="Print MusicBrainz recording for the file's mb_trackid (from file metadata or beets)",
    )
    rec_p.add_argument(
        "path",
        type=Path,
        help="Path to an audio file (metadata must contain mb_trackid / MusicBrainz recording ID)",
    )
    rec_p.set_defaults(func=_cmd_recording)

    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    args.func(args)


if __name__ == "__main__":
    main()
