from __future__ import annotations

import csv
import json
import shutil
import uuid
import wave
from pathlib import Path

import pytest

from tan_audio_vdb.pipeline.index_build import load_manifest
from tan_audio_vdb.pipeline.local_manifest import (
    CSV_FIELDS,
    generate_manifest,
    initialize_mapping,
    normalize_track_id,
    read_mapping,
    write_catalog_csv,
    write_manifest_atomic,
)
from tan_audio_vdb.store.main_catalog import CatalogTrack

TRACK_A = "A" * 22
TRACK_B = "B" * 22
TRACK_C = "C" * 22
UNKNOWN = "Z" * 22


def track(track_id: str, title: str = "", lyrics: tuple[str, ...] = ()) -> CatalogTrack:
    return CatalogTrack(
        spotify_track_id=track_id,
        title=title or f"Title {track_id[0]}",
        artists=("Artist A", "Artist B"),
        album="Album",
        playlists=("元気を出す", "Morning"),
        lyrics_track_ids=lyrics,
    )


CATALOG = {item.spotify_track_id: item for item in map(track, (TRACK_A, TRACK_B, TRACK_C))}


@pytest.fixture
def audio_root():
    parent = Path.cwd() / ".test-tmp"
    root = parent / f"local-manifest-{uuid.uuid4().hex}"
    root.mkdir(parents=True)
    try:
        yield root
    finally:
        assert root.resolve().is_relative_to(parent.resolve())
        shutil.rmtree(root)


def wav(path: Path, seconds: float = 30.0) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8_000)
        handle.writeframes(b"\x00\x00" * int(8_000 * seconds))


def mapping(path: Path, rows: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.mark.parametrize(
    "value",
    [
        TRACK_A,
        f" spotify:track:{TRACK_A} ",
        f"https://open.spotify.com/track/{TRACK_A}?si=example",
        f"https://open.spotify.com/intl-ja/track/{TRACK_A}",
    ],
)
def test_track_id_normalizes_supported_forms(value: str) -> None:
    assert normalize_track_id(value) == TRACK_A


@pytest.mark.parametrize(
    "value",
    [
        "",
        "Song title",
        "../file",
        f"spotify:album:{TRACK_A}",
        f"https://open.spotify.com/playlist/{TRACK_A}",
        f"https://example.com/track/{TRACK_A}",
    ],
)
def test_track_id_rejects_missing_or_wrong_identity(value: str) -> None:
    with pytest.raises(ValueError):
        normalize_track_id(value)


def test_csv_update_keeps_rows_and_skips_files_named_by_catalog_id(audio_root: Path) -> None:
    wav(audio_root / "歌曲一.wav")
    csv_path = mapping(
        audio_root / "tracks.csv", [{"audio_file": "歌曲一.wav", "spotify_track_id": TRACK_A}]
    )
    wav(audio_root / "new.WAV")
    wav(audio_root / f"{TRACK_B}.wav")
    wav(audio_root / f"{UNKNOWN}.wav")  # ID-shaped but not in the catalog: needs a row
    (audio_root / "nested").mkdir()
    wav(audio_root / "nested" / "ignored.wav")
    assert initialize_mapping(audio_root, csv_path, CATALOG) == (3, 2, 1)
    rows = read_mapping(csv_path)
    assert rows[0] == {"audio_file": "歌曲一.wav", "spotify_track_id": TRACK_A}
    assert [row["audio_file"] for row in rows[1:]] == ["new.WAV", f"{UNKNOWN}.wav"]
    assert initialize_mapping(audio_root, csv_path, CATALOG) == (3, 0, 1)


def test_catalog_csv_lists_tracks_for_lookup(audio_root: Path) -> None:
    path = audio_root / "catalog.csv"
    write_catalog_csv(path, CATALOG)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["spotify_track_id"] for row in rows] == [TRACK_A, TRACK_B, TRACK_C]
    assert rows[0]["artists"] == "Artist A | Artist B"
    assert rows[0]["playlists"] == "元気を出す | Morning"
    assert rows[0]["lyrics_vectors"] == ""


def test_catalog_csv_marks_the_release_used_by_lyrics(audio_root: Path) -> None:
    path = audio_root / "catalog.csv"
    write_catalog_csv(path, {TRACK_A: track(TRACK_A, lyrics=(TRACK_A,))})
    with path.open(encoding="utf-8-sig", newline="") as handle:
        assert next(csv.DictReader(handle))["lyrics_vectors"] == "yes"


def test_metadata_comes_from_catalog_and_manifest_feeds_builder(audio_root: Path) -> None:
    wav(audio_root / "clip.wav")
    wav(audio_root / f"{TRACK_B}.wav")
    csv_path = mapping(
        audio_root / "tracks.csv",
        [{"audio_file": "clip.wav", "spotify_track_id": f"spotify:track:{TRACK_A}"}],
    )
    result = generate_manifest(audio_root, csv_path, CATALOG)
    assert not result.errors
    assert result.warnings  # 8 kHz input is valid; the builder will resample it.
    manifest = audio_root / "manifest.jsonl"
    write_manifest_atomic(manifest, result)
    tracks = {item.spotify_track_id: item for item in load_manifest(manifest)}
    assert set(tracks) == {TRACK_A, TRACK_B}
    assert tracks[TRACK_A].title == "Title A"
    assert tracks[TRACK_A].artists == ("Artist A", "Artist B")
    assert tracks[TRACK_A].playlist == "元気を出す | Morning"
    assert tracks[TRACK_B].audio_file == f"{TRACK_B}.wav"
    report = result.report()
    assert report["tracks_without_audio_count"] == 1
    assert report["tracks_without_audio"][0]["spotify_track_id"] == TRACK_C
    assert {row["audio_file"] for row in report["tracks"]} == {"clip.wav", f"{TRACK_B}.wav"}


def test_files_named_by_track_id_need_no_csv(audio_root: Path) -> None:
    wav(audio_root / f"{TRACK_A}.wav")
    result = generate_manifest(audio_root, audio_root / "tracks.csv", CATALOG)
    assert not result.errors
    assert [entry["spotify_track_id"] for entry in result.entries] == [TRACK_A]


def test_track_missing_from_main_database_is_an_error(audio_root: Path) -> None:
    wav(audio_root / "a.wav")
    wav(audio_root / f"{UNKNOWN}.wav")
    csv_path = mapping(
        audio_root / "tracks.csv", [{"audio_file": "a.wav", "spotify_track_id": "Y" * 22}]
    )
    result = generate_manifest(audio_root, csv_path, CATALOG)
    assert sum("not a track in the main music database" in error for error in result.errors) == 2
    assert not result.entries


def test_other_release_than_lyrics_side_warns_but_builds(audio_root: Path) -> None:
    catalog = {
        TRACK_A: track(TRACK_A, lyrics=(TRACK_B,)),
        TRACK_B: track(TRACK_B, lyrics=(TRACK_B,)),
    }
    wav(audio_root / f"{TRACK_A}.wav")
    wav(audio_root / f"{TRACK_B}.wav")
    result = generate_manifest(audio_root, audio_root / "tracks.csv", catalog)
    assert not result.errors
    release = [warning for warning in result.warnings if "lyrics vectors" in warning]
    assert len(release) == 1
    assert release[0].startswith(f"{TRACK_A}.wav") and TRACK_B in release[0]
    assert len(result.entries) == 2


def test_old_metadata_columns_are_rejected(audio_root: Path) -> None:
    wav(audio_root / "a.wav")
    csv_path = audio_root / "tracks.csv"
    csv_path.write_text(f"audio_file,spotify_track_id,title\na.wav,{TRACK_A},Title\n")
    with pytest.raises(ValueError, match="unknown CSV columns: title"):
        generate_manifest(audio_root, csv_path, CATALOG)


def test_duplicate_id_blocks_the_whole_manifest_and_keeps_previous_file(audio_root: Path) -> None:
    wav(audio_root / "a.wav")
    wav(audio_root / "b.wav")
    csv_path = mapping(
        audio_root / "tracks.csv",
        [
            {"audio_file": "a.wav", "spotify_track_id": TRACK_A},
            {"audio_file": "b.wav", "spotify_track_id": f"spotify:track:{TRACK_A}"},
        ],
    )
    result = generate_manifest(audio_root, csv_path, CATALOG)
    assert any("duplicate spotify_track_id" in error for error in result.errors)
    manifest = audio_root / "manifest.jsonl"
    manifest.write_text("previous manifest", encoding="utf-8")
    with pytest.raises(ValueError):
        write_manifest_atomic(manifest, result)
    assert manifest.read_text(encoding="utf-8") == "previous manifest"


def test_invalid_duration_and_corrupt_audio_are_reported(audio_root: Path) -> None:
    wav(audio_root / "short.wav", seconds=10)
    (audio_root / "broken.mp3").write_bytes(b"not an audio file")
    csv_path = mapping(
        audio_root / "tracks.csv",
        [
            {"audio_file": "short.wav", "spotify_track_id": TRACK_A},
            {"audio_file": "broken.mp3", "spotify_track_id": TRACK_B},
        ],
    )
    result = generate_manifest(audio_root, csv_path, CATALOG)
    assert any("duration" in error for error in result.errors)
    assert any("cannot decode" in error for error in result.errors)
    assert not result.entries


def test_unmapped_audio_and_missing_files_are_errors(audio_root: Path) -> None:
    wav(audio_root / "unmapped.wav")
    csv_path = mapping(
        audio_root / "tracks.csv",
        [{"audio_file": "missing.wav", "spotify_track_id": TRACK_A}],
    )
    result = generate_manifest(audio_root, csv_path, CATALOG)
    assert any("file is missing" in error for error in result.errors)
    assert any("no CSV row and is not named by a track ID" in error for error in result.errors)


@pytest.mark.parametrize("name", ["../outside.wav", "C:\\outside.wav", "nested/file.wav"])
def test_mapping_cannot_reference_files_outside_audio_root(audio_root: Path, name: str) -> None:
    wav(audio_root / "a.wav")
    csv_path = mapping(
        audio_root / "tracks.csv", [{"audio_file": name, "spotify_track_id": TRACK_A}]
    )
    result = generate_manifest(audio_root, csv_path, CATALOG)
    assert any("must be a filename" in error for error in result.errors)


def test_cli_failure_preserves_manifest_and_writes_error_report(audio_root: Path, monkeypatch):
    from scripts.generate_manifest import main

    wav(audio_root / "a.wav")
    mapping(audio_root / "tracks.csv", [{"audio_file": "a.wav", "spotify_track_id": ""}])
    manifest = audio_root / "manifest.jsonl"
    manifest.write_text("previous manifest", encoding="utf-8")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://unused")
    monkeypatch.setattr("scripts.generate_manifest.read_catalog", lambda url: CATALOG)
    monkeypatch.setattr("sys.argv", ["generate_manifest.py", "--audio-root", str(audio_root)])
    assert main() == 2
    assert manifest.read_text(encoding="utf-8") == "previous manifest"
    report = json.loads((audio_root / "manifest-report.json").read_text(encoding="utf-8"))
    assert report["status"] == "fail"


def test_cli_init_writes_catalog_and_mapping(audio_root: Path, monkeypatch, capsys):
    from scripts.generate_manifest import main

    wav(audio_root / f"{TRACK_A}.wav")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://unused")
    monkeypatch.setattr("scripts.generate_manifest.read_catalog", lambda url: CATALOG)
    monkeypatch.setattr(
        "sys.argv", ["generate_manifest.py", "--audio-root", str(audio_root), "--init-mapping"]
    )
    assert main() == 0
    assert (audio_root / "catalog.csv").is_file()
    assert read_mapping(audio_root / "tracks.csv") == []
    assert "All files are named by track ID" in capsys.readouterr().out


def test_cli_requires_database_url(audio_root: Path, monkeypatch):
    from scripts.generate_manifest import main

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(
        "sys.argv",
        [
            "generate_manifest.py",
            "--audio-root",
            str(audio_root),
            "--env-file",
            str(audio_root / "missing.env"),
        ],
    )
    assert main() == 2


def test_malformed_csv_is_rejected_without_overwriting_it(audio_root: Path) -> None:
    wav(audio_root / "a.wav")
    csv_path = audio_root / "tracks.csv"
    bad = "audio_file,spotify_track_id\na.wav,id,unexpected-column\n"
    csv_path.write_text(bad, encoding="utf-8")
    with pytest.raises(ValueError, match="wrong number of columns"):
        initialize_mapping(audio_root, csv_path, CATALOG)
    assert csv_path.read_text(encoding="utf-8") == bad
