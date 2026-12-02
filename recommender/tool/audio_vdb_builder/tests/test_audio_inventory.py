from __future__ import annotations

import json
import shutil
import unittest
import uuid
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tan_audio_vdb.pipeline.audio_inventory import inventory_audio

RATE = 8_000


class AudioInventoryTests(unittest.TestCase):
    @contextmanager
    def _temporary_directory(self) -> Iterator[Path]:
        # tempfile applies POSIX-style modes that produce unusable ACLs in the
        # managed Windows sandbox, so create an ordinary workspace directory.
        root = Path.cwd() / ".test-tmp" / f"audio-inventory-{uuid.uuid4().hex}"
        root.mkdir(parents=True)
        try:
            yield root
        finally:
            shutil.rmtree(root)

    def _write_wav(self, path: Path, *, seconds: float = 1.0, rate: int = RATE) -> None:
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(b"\x00\x00" * int(seconds * rate))

    def _write_log(self, path: Path, records: list[dict]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")

    def _session(
        self,
        root: Path,
        *,
        log_stamp: str,
        track_ids: list[str],
        first_index: int = 0,
    ) -> Path:
        """Write a previewer-style log: session_start then one track_start per id."""

        log = root / "logs" / f"play-{log_stamp}.jsonl"
        records: list[dict] = [{"event": "session_start"}]
        for offset, track_id in enumerate(track_ids):
            records.append(
                {
                    "event": "track_start",
                    "index": first_index + offset,
                    "track_id": track_id,
                    "name": f"Song {track_id}",
                    "artists": ["Artist"],
                }
            )
            records.append({"event": "track_end", "index": first_index + offset})
        self._write_log(log, records)
        return log

    def _recording(self, root: Path, stamp: str, count: int, *, skip: int | None = None) -> None:
        for number in range(1, count + 1):
            if number != skip:
                self._write_wav(root / f"rec_{stamp}_{number:02d}.wav")

    def _inventory(self, root: Path, logs, **kwargs):
        return inventory_audio(
            root,
            logs,
            expected_seconds=1,
            duration_tolerance=0.1,
            expected_sample_rate=RATE,
            minimum_tracks=1,
            **kwargs,
        )

    def _ids(self, result) -> dict[str, str]:
        return {entry.audio_file: entry.spotify_track_id for entry in result.entries}

    # --- single-session workflow (the original M0 contract) -----------------

    def test_maps_one_based_filename_to_zero_based_log_index(self) -> None:
        with self._temporary_directory() as root:
            self._write_wav(root / "rec_session_01.wav")
            log = root / "logs" / "play.jsonl"
            self._write_log(
                log,
                [
                    {
                        "event": "track_start",
                        "index": 0,
                        "track_id": "spotify-id",
                        "name": "Song",
                        "artists": ["Artist"],
                    }
                ],
            )
            result = self._inventory(root, log)
            self.assertEqual(result.status, "pass")
            self.assertEqual(result.entries[0].spotify_track_id, "spotify-id")
            self.assertEqual(result.entries[0].recording_session, "rec_session")
            self.assertEqual(result.summary["mapping_rate"], 1.0)

    def test_missing_log_mapping_is_a_failure(self) -> None:
        with self._temporary_directory() as root:
            self._write_wav(root / "rec_session_02.wav")
            log = root / "logs" / "play.jsonl"
            self._write_log(
                log,
                [{"event": "track_start", "index": 0, "track_id": "spotify-id"}],
            )
            result = self._inventory(root, log)
            self.assertEqual(result.status, "fail")
            self.assertTrue(any("no track_start event" in item for item in result.errors))
            self.assertEqual(result.entries, [])

    # --- multi-session pairing ----------------------------------------------

    def test_pairs_each_log_with_latest_earlier_recording(self) -> None:
        with self._temporary_directory() as root:
            first = self._session(root, log_stamp="20260930-100010", track_ids=["a", "b"])
            self._recording(root, "20260930_100000", 2)
            second = self._session(root, log_stamp="20260930-120010", track_ids=["c"])
            self._recording(root, "20260930_120000", 1)

            result = self._inventory(root, [second, first])

            self.assertEqual(result.status, "pass", result.errors)
            self.assertEqual(
                self._ids(result),
                {
                    "rec_20260930_100000_01.wav": "a",
                    "rec_20260930_100000_02.wav": "b",
                    "rec_20260930_120000_01.wav": "c",
                },
            )
            self.assertEqual(
                [s["recording_session"] for s in result.summary["sessions"]],
                ["rec_20260930_100000", "rec_20260930_120000"],
            )

    def test_resumed_session_maps_by_order_not_index(self) -> None:
        with self._temporary_directory() as root:
            log = self._session(
                root, log_stamp="20260930-100010", track_ids=["f", "g"], first_index=5
            )
            self._recording(root, "20260930_100000", 2)

            result = self._inventory(root, [log])

            self.assertEqual(result.status, "pass", result.errors)
            self.assertEqual(self._ids(result)["rec_20260930_100000_01.wav"], "f")
            self.assertEqual([e.source_index for e in result.entries], [5, 6])

    def test_recording_left_running_spans_consecutive_logs(self) -> None:
        with self._temporary_directory() as root:
            self._recording(root, "20260930_100000", 3)
            first = self._session(root, log_stamp="20260930-100010", track_ids=["a", "b"])
            second = self._session(root, log_stamp="20260930-100500", track_ids=["c"])

            result = self._inventory(root, [first, second])

            self.assertEqual(result.status, "pass", result.errors)
            self.assertEqual(self._ids(result)["rec_20260930_100000_03.wav"], "c")
            self.assertEqual(result.entries[2].source_log, "logs/play-20260930-100500.jsonl")

    def test_explicit_pair_overrides_time_rule(self) -> None:
        with self._temporary_directory() as root:
            # Recording stamped after the log would otherwise be rejected.
            log = self._session(root, log_stamp="20260930-100000", track_ids=["a"])
            self._recording(root, "20260930_100030", 1)

            unpaired = self._inventory(root, [log])
            self.assertEqual(unpaired.status, "fail")
            self.assertTrue(any("started after play-20260930-100000" in e for e in unpaired.errors))

            paired = self._inventory(
                root, [log], pairs={"play-20260930-100000.jsonl": "rec_20260930_100030"}
            )
            self.assertEqual(paired.status, "pass", paired.errors)
            self.assertEqual(self._ids(paired), {"rec_20260930_100030_01.wav": "a"})

    def test_late_recorder_does_not_splice_log_onto_earlier_session(self) -> None:
        with self._temporary_directory() as root:
            good = self._session(root, log_stamp="20260930-100010", track_ids=["a"])
            self._recording(root, "20260930_100000", 1)
            # Recorder for the second run was started 10s after playback began.
            late = self._session(root, log_stamp="20260930-120000", track_ids=["b"])
            self._recording(root, "20260930_120010", 1)

            result = self._inventory(root, [good, late])

            self.assertEqual(result.status, "fail")
            self.assertTrue(any("started after play-20260930-120000" in e for e in result.errors))
            # The earlier, correctly recorded session is unaffected.
            self.assertEqual(self._ids(result), {"rec_20260930_100000_01.wav": "a"})
            self.assertTrue(result.summary["sessions"][0]["accepted"])

    # --- rejection of untrustworthy sessions --------------------------------

    def test_missing_file_rejects_whole_session_instead_of_shifting(self) -> None:
        with self._temporary_directory() as root:
            log = self._session(root, log_stamp="20260930-100010", track_ids=["a", "b", "c"])
            # Track "b" produced no file; _03 must not be attached to "b" or "c".
            self._recording(root, "20260930_100000", 3, skip=2)

            result = self._inventory(root, [log])

            self.assertEqual(result.status, "fail")
            self.assertEqual(result.entries, [])
            self.assertTrue(any("no audio file #02" in e for e in result.errors))
            self.assertFalse(result.summary["sessions"][0]["accepted"])

    def test_fewer_files_than_tracks_rejects_session(self) -> None:
        with self._temporary_directory() as root:
            log = self._session(root, log_stamp="20260930-100010", track_ids=["a", "b", "c"])
            self._recording(root, "20260930_100000", 2)

            result = self._inventory(root, [log])

            self.assertEqual(result.status, "fail")
            self.assertEqual(result.entries, [])

    def test_bad_session_does_not_block_good_session(self) -> None:
        with self._temporary_directory() as root:
            bad = self._session(root, log_stamp="20260930-100010", track_ids=["a", "b"])
            self._recording(root, "20260930_100000", 1)
            good = self._session(root, log_stamp="20260930-120010", track_ids=["c"])
            self._recording(root, "20260930_120000", 1)

            result = self._inventory(root, [bad, good])

            self.assertEqual(result.status, "fail")
            self.assertEqual(self._ids(result), {"rec_20260930_120000_01.wav": "c"})

    def test_duration_error_drops_only_that_file(self) -> None:
        with self._temporary_directory() as root:
            log = self._session(root, log_stamp="20260930-100010", track_ids=["a", "b"])
            self._write_wav(root / "rec_20260930_100000_01.wav")
            self._write_wav(root / "rec_20260930_100000_02.wav", seconds=0.5)

            result = self._inventory(root, [log])

            self.assertEqual(result.status, "fail")
            self.assertEqual(self._ids(result), {"rec_20260930_100000_01.wav": "a"})
            self.assertTrue(result.summary["sessions"][0]["accepted"])

    def test_unpaired_recording_is_an_error(self) -> None:
        with self._temporary_directory() as root:
            log = self._session(root, log_stamp="20260930-100010", track_ids=["a"])
            self._recording(root, "20260930_100000", 1)
            self._recording(root, "20260930_110000", 1)  # nothing was played into it

            result = self._inventory(root, [log])

            self.assertEqual(result.status, "fail")
            self.assertTrue(any("rec_20260930_110000 has no play log" in e for e in result.errors))
            self.assertEqual(self._ids(result), {"rec_20260930_100000_01.wav": "a"})

    # --- merging across sessions --------------------------------------------

    def test_rerecorded_track_uses_latest_session(self) -> None:
        with self._temporary_directory() as root:
            old = self._session(root, log_stamp="20260930-100010", track_ids=["a", "b"])
            self._recording(root, "20260930_100000", 2)
            new = self._session(root, log_stamp="20260930-120010", track_ids=["b"])
            self._recording(root, "20260930_120000", 1)

            result = self._inventory(root, [old, new])

            self.assertEqual(result.status, "warn")
            self.assertEqual(
                self._ids(result),
                {"rec_20260930_100000_01.wav": "a", "rec_20260930_120000_01.wav": "b"},
            )
            self.assertTrue(any("recorded in" in w for w in result.warnings))

    def test_prefers_wav_when_recorder_kept_both_formats(self) -> None:
        with self._temporary_directory() as root:
            log = self._session(root, log_stamp="20260930-100010", track_ids=["a"])
            self._write_wav(root / "rec_20260930_100000_01.wav")
            (root / "rec_20260930_100000_01.mp3").write_bytes(b"not decoded")

            result = self._inventory(root, [log])

            self.assertEqual(result.status, "warn", result.errors)
            self.assertEqual(self._ids(result), {"rec_20260930_100000_01.wav": "a"})

    def test_log_without_tracks_is_ignored(self) -> None:
        with self._temporary_directory() as root:
            log = self._session(root, log_stamp="20260930-100010", track_ids=["a"])
            self._recording(root, "20260930_100000", 1)
            empty = root / "logs" / "play-20260930-110000.jsonl"
            self._write_log(empty, [{"event": "session_start", "note": "auto-started"}])

            result = self._inventory(root, [log, empty])

            self.assertEqual(result.status, "warn", result.errors)
            self.assertEqual(self._ids(result), {"rec_20260930_100000_01.wav": "a"})


if __name__ == "__main__":
    unittest.main()
