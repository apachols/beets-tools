"""MusicBrainz client: fetch album tracklist by release or search."""

from __future__ import annotations

import logging
import time
import traceback
from dataclasses import dataclass

import musicbrainzngs

log = logging.getLogger(__name__)

# MusicBrainz requires a user agent; rate limit is 1 req/s without auth
USER_AGENT_APP = "tracknumfix"
USER_AGENT_VERSION = "0.1.0"
USER_AGENT_CONTACT = "https://github.com/yourusername/tracknumfix"

# Retries for transient network errors (e.g. connection reset by peer)
MB_NETWORK_RETRIES = 3
MB_RETRY_DELAY_SEC = 2.0


@dataclass
class RemoteTrack:
    """One track from a MusicBrainz release."""

    track_number: int
    title: str
    artist: str
    length_seconds: float | None


def _init_mb() -> None:
    """Set MusicBrainz user agent and rate limit. Idempotent."""
    musicbrainzngs.set_useragent(USER_AGENT_APP, USER_AGENT_VERSION, USER_AGENT_CONTACT)
    musicbrainzngs.set_rate_limit(limit_or_interval=1.0, new_requests=1)


def _call_with_retries(callable, *args, **kwargs):
    """Run callable(*args, **kwargs) with retries on NetworkError. Returns result or raises."""
    last_err = None
    for attempt in range(1, MB_NETWORK_RETRIES + 1):
        try:
            return callable(*args, **kwargs)
        except musicbrainzngs.NetworkError as e:
            last_err = e
            if attempt < MB_NETWORK_RETRIES:
                log.debug(
                    "MusicBrainz network error (attempt %s/%s), retrying in %s s: %s",
                    attempt,
                    MB_NETWORK_RETRIES,
                    MB_RETRY_DELAY_SEC,
                    e,
                )
                log.debug("%s", traceback.format_exc())
                time.sleep(MB_RETRY_DELAY_SEC)
    raise last_err


def _parse_length_ms(length_ms: int | None) -> float | None:
    """Convert MB length (ms) to seconds."""
    if length_ms is None:
        return None
    return length_ms / 1000.0


def _track_list_from_release(release: dict) -> list[RemoteTrack]:
    """Build list of RemoteTrack from a release dict (with recordings included)."""
    tracks: list[RemoteTrack] = []
    medium_list = release.get("medium-list", [])
    for medium in medium_list:
        for t in medium.get("track-list", []):
            num_str = t.get("number") or t.get("position") or "0"
            try:
                track_num = int(num_str)
            except (TypeError, ValueError):
                track_num = 0
            title = (t.get("recording") or {}).get("title") or t.get("title") or ""
            artist = (t.get("recording") or {}).get("artist-credit-phrase") or ""
            length_ms = t.get("length") or (t.get("recording") or {}).get("length")
            if isinstance(length_ms, str):
                try:
                    length_ms = int(length_ms)
                except ValueError:
                    length_ms = None
            length_sec = _parse_length_ms(length_ms) if length_ms else None
            tracks.append(
                RemoteTrack(
                    track_number=track_num,
                    title=title,
                    artist=artist or "",
                    length_seconds=length_sec,
                )
            )
    return tracks


def fetch_recording_by_id(recording_id: str) -> dict | None:
    """Fetch a recording by MusicBrainz recording ID. Returns raw API response dict or None."""
    _init_mb()
    try:
        time.sleep(1.0)
        data = _call_with_retries(
            lambda: musicbrainzngs.get_recording_by_id(
                recording_id,
                includes=["artist-credits", "releases", "isrcs"],
            )
        )
        return data
    except (musicbrainzngs.ResponseError, musicbrainzngs.NetworkError) as e:
        log.warning("MusicBrainz recording %s failed: %s", recording_id, e)
        return None


def fetch_release_by_id(release_id: str) -> dict | None:
    """Fetch a release by MusicBrainz release ID. Returns raw API response dict or None."""
    _init_mb()
    try:
        time.sleep(1.0)
        data = _call_with_retries(
            lambda: musicbrainzngs.get_release_by_id(
                release_id,
                includes=["recordings", "artist-credits", "release-groups"],
            )
        )
        return data
    except (musicbrainzngs.ResponseError, musicbrainzngs.NetworkError) as e:
        log.warning("MusicBrainz release %s failed: %s", release_id, e)
        return None


def tracklist_from_release_data(release_data: dict) -> list[RemoteTrack]:
    """Build list of RemoteTrack from a get_release_by_id response dict."""
    release = release_data.get("release") or {}
    return _track_list_from_release(release)
