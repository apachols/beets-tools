# tracknumfix

Fix missing track numbers in a beets music library using MusicBrainz lookups. Given one song file from an album, it finds that album in your beets library, fetches the tracklist from MusicBrainz, and updates every item with `track == 0` to the correct track number.

## Setup

Requires [uv](https://docs.astral.sh/uv/). From the project root:

```bash
uv sync
```

## Usage

There are two commands: **fix** (fix track numbers) and **recording** (look up a recording by `mb_trackid`).

### fix — fix track numbers

Pass the path to **one** audio file that belongs to the album you want to fix:

```bash
uv run fix-track-num fix /path/to/any/song-on-album.flac
```

- **Dry-run (default)**: Only prints what would be changed. No writes.
- **Apply changes**: Use `--apply` to write updates to the library and tags.

```bash
uv run fix-track-num fix /path/to/song.flac           # dry-run
uv run fix-track-num fix /path/to/song.flac --apply   # apply changes
```

| Option | Description |
|--------|-------------|
| `path` | Path to one audio file in the target album (required). |
| `--library-db PATH` | Beets library database path. Default: from beets config. |
| `--dry-run` | Only show planned changes (default). |
| `--apply` | Apply changes to the library. |
| `--verbose`, `-v` | Verbose logging. |

### recording — look up MusicBrainz recording by mb_trackid

Reads `mb_trackid` (MusicBrainz recording ID) from the file’s metadata (or from the beets library if the file is in it), calls the MusicBrainz API, and prints the full recording response as JSON:

```bash
uv run fix-track-num recording /path/to/song.flac
```

Useful to inspect what MusicBrainz returns for a given track. Optional: `--library-db PATH`, `-v`.

### Beets config

By default the script uses your normal beets configuration (e.g. `~/.config/beets/config.yaml`) to find the library path and directory. To use a specific database:

```bash
uv run fix-track-num --library-db ~/mp3-data/musiclibrary.db fix /path/to/song.flac
```

## Example output

**Dry-run:**

```
INFO: Using MusicBrainz release abc123-def456 (10 tracks)
INFO: Planned updates (release abc123-def456):
INFO:   Song One -> track 1
INFO:   Song Two -> track 2
INFO: Dry-run: no changes written. Use --apply to write.
```

**With `--apply`:**

```
INFO: Using MusicBrainz release abc123-def456 (10 tracks)
INFO: Planned updates (release abc123-def456):
INFO:   Song One -> track 1
INFO:   Song Two -> track 2
INFO: Updated 2 item(s).
```

## Development

```bash
uv run ruff check src/ && uv run ruff format src/
uv run pytest
```

## License

BSD-2-Clause (or your choice).
