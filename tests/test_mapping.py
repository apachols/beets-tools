"""Tests for mapping logic."""

from __future__ import annotations

from dataclasses import dataclass

from tracknumfix.mapping import (
    LENGTH_TOLERANCE_SEC,
    _length_match,
    _normalize,
    _title_match,
    match_tracks,
)
from tracknumfix.musicbrainz_client import RemoteTrack


@dataclass(frozen=True)
class FakeItem:
    """Minimal Item-like object for testing match_tracks (hashable for dict keys)."""

    title: str
    artist: str
    track: int
    length: float | None


def test_normalize() -> None:
    assert _normalize("  Hello World  ") == "hello world"
    assert _normalize("") == ""
    assert _normalize("A") == "a"


def test_title_match() -> None:
    assert _title_match("Hello", "hello") is True
    assert _title_match("  Track 1  ", "track 1") is True
    assert _title_match("A", "B") is False


def test_length_match() -> None:
    assert _length_match(None, 100.0) is True
    assert _length_match(100.0, None) is True
    assert _length_match(100.0, 100.0) is True
    assert _length_match(100.0, 100.0 + LENGTH_TOLERANCE_SEC) is True
    assert _length_match(100.0, 100.0 + LENGTH_TOLERANCE_SEC + 0.1) is False


def test_match_tracks_exact() -> None:
    item0 = FakeItem("Song One", "Artist", 0, 180.0)
    item1 = FakeItem("Song Two", "Artist", 0, 200.0)
    items = [item0, item1]
    remote = [
        RemoteTrack(1, "Song One", "Artist", 180.0),
        RemoteTrack(2, "Song Two", "Artist", 200.0),
    ]
    updates = match_tracks(items, remote)
    assert len(updates) == 2
    assert updates[item0] == 1
    assert updates[item1] == 2


def test_match_tracks_skips_non_zero() -> None:
    item0 = FakeItem("Song One", "Artist", 1, 180.0)  # already has track
    item1 = FakeItem("Song Two", "Artist", 0, 200.0)
    items = [item0, item1]
    remote = [
        RemoteTrack(1, "Song One", "Artist", 180.0),
        RemoteTrack(2, "Song Two", "Artist", 200.0),
    ]
    updates = match_tracks(items, remote)
    assert item0 not in updates
    assert updates[item1] == 2


def test_match_tracks_case_insensitive() -> None:
    item = FakeItem("hello world", "Some Artist", 0, None)
    remote = [RemoteTrack(1, "Hello World", "Some Artist", None)]
    updates = match_tracks([item], remote)
    assert updates[item] == 1


def test_match_tracks_empty_remote() -> None:
    item = FakeItem("Song", "Artist", 0, None)
    updates = match_tracks([item], [])
    assert len(updates) == 0


def test_match_tracks_empty_local() -> None:
    remote = [RemoteTrack(1, "Song", "Artist", None)]
    updates = match_tracks([], remote)
    assert len(updates) == 0
