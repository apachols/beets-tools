"""Map local beets items to MusicBrainz track numbers."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from beets.library import Item

from tracknumfix.musicbrainz_client import RemoteTrack

log = logging.getLogger(__name__)

# Length tolerance in seconds for fuzzy match
LENGTH_TOLERANCE_SEC = 3.0


@dataclass
class LocalTrack:
    """Fields from a beets Item used for matching."""

    item: Item
    title: str
    artist: str
    length_seconds: float | None
    current_track: int


def _normalize(s: str) -> str:
    """Case-insensitive strip for comparison."""
    return (s or "").strip().lower()


def _title_match(a: str, b: str) -> bool:
    """Case-insensitive title equality (normalized)."""
    return _normalize(a) == _normalize(b)


def _length_match(local_sec: float | None, remote_sec: float | None) -> bool:
    """True if lengths within tolerance or either missing."""
    if local_sec is None or remote_sec is None:
        return True
    return abs(local_sec - remote_sec) <= LENGTH_TOLERANCE_SEC


def match_tracks(
    local_items: list[Item],
    remote_tracks: list[RemoteTrack],
) -> dict[Item, int]:
    """
    Map each local item with track==0 to a remote track number.

    Uses exact title+artist first, then fuzzy title + length.
    Each remote track is assigned at most once.
    Returns mapping item -> new_track_number.
    """
    updates: dict[Item, int] = {}
    used_remote: set[int] = set()  # indices into remote_tracks

    # Build LocalTrack list only for items with track == 0
    local_zero: list[LocalTrack] = []
    for item in local_items:
        track = getattr(item, "track", 0) or 0
        if track == 0:
            length = getattr(item, "length", None)
            local_zero.append(
                LocalTrack(
                    item=item,
                    title=(item.title or "").strip(),
                    artist=(item.artist or "").strip(),
                    length_seconds=float(length) if length is not None else None,
                    current_track=0,
                )
            )

    if not local_zero or not remote_tracks:
        log.debug(
            "match_tracks: nothing to do (local_zero=%d, remote_tracks=%d)",
            len(local_zero),
            len(remote_tracks),
        )
        return updates

    if log.isEnabledFor(logging.DEBUG):
        log.debug("match_tracks: local items with track==0:")
        for lt in local_zero:
            log.debug(
                "  local: title=%r artist=%r length=%.3f",
                lt.title,
                lt.artist,
                lt.length_seconds if lt.length_seconds is not None else -1.0,
            )
        log.debug("match_tracks: remote tracks from MusicBrainz:")
        for idx, rt in enumerate(remote_tracks, start=1):
            log.debug(
                "  remote #%d: number=%s title=%r artist=%r length=%.3f",
                idx,
                rt.track_number,
                rt.title,
                rt.artist,
                rt.length_seconds if rt.length_seconds is not None else -1.0,
            )

    # Phase 1: exact title + artist match
    for lt in local_zero:
        for ii, rt in enumerate(remote_tracks):
            if ii in used_remote:
                continue
            if _title_match(lt.title, rt.title) and _normalize(lt.artist) == _normalize(rt.artist):
                updates[lt.item] = rt.track_number
                used_remote.add(ii)
                break

    # Phase 2: title match + length tolerance for remaining
    remaining = [lt for lt in local_zero if lt.item not in updates]
    for lt in remaining:
        for ii, rt in enumerate(remote_tracks):
            if ii in used_remote:
                continue
            if _title_match(lt.title, rt.title) and _length_match(
                lt.length_seconds, rt.length_seconds
            ):
                updates[lt.item] = rt.track_number
                used_remote.add(ii)
                log.debug("Matched '%s' to track %s by title+length", lt.title, rt.track_number)
                break

    # Log unmatched
    still_remaining = [lt for lt in local_zero if lt.item not in updates]
    for lt in still_remaining:
        log.warning("Could not match local track: '%s' / %s", lt.title, lt.artist)

    return updates
