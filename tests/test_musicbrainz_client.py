"""Tests for MusicBrainz client."""

from __future__ import annotations

from tracknumfix.musicbrainz_client import (
    RemoteTrack,
    _parse_length_ms,
    _track_list_from_release,
)


def test_parse_length_ms() -> None:
    assert _parse_length_ms(60000) == 60.0
    assert _parse_length_ms(0) == 0.0
    assert _parse_length_ms(None) is None


def test_track_list_from_release_empty() -> None:
    assert _track_list_from_release({}) == []
    assert _track_list_from_release({"medium-list": []}) == []


def test_track_list_from_release_single_medium() -> None:
    release = {
        "medium-list": [
            {
                "track-list": [
                    {
                        "number": "1",
                        "position": "1",
                        "title": "First Track",
                        "recording": {
                            "title": "First Track",
                            "artist-credit-phrase": "Artist",
                            "length": 180000,
                        },
                    },
                    {
                        "number": "2",
                        "position": "2",
                        "recording": {
                            "title": "Second Track",
                            "artist-credit-phrase": "Artist",
                            "length": "200000",
                        },
                    },
                ],
            },
        ],
    }
    tracks = _track_list_from_release(release)
    assert len(tracks) == 2
    assert tracks[0] == RemoteTrack(1, "First Track", "Artist", 180.0)
    assert tracks[1] == RemoteTrack(2, "Second Track", "Artist", 200.0)


def test_track_list_from_release_fallback_title_on_track() -> None:
    release = {
        "medium-list": [
            {
                "track-list": [
                    {
                        "number": "1",
                        "title": "Track Title",
                        "recording": {},
                    },
                ],
            },
        ],
    }
    tracks = _track_list_from_release(release)
    assert len(tracks) == 1
    assert tracks[0].title == "Track Title"
    assert tracks[0].track_number == 1
