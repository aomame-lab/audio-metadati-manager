#!/usr/bin/env python3
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import signal
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python"))

try:
    from convert import (
        probe_audio,
        convert_audio,
        OUTPUT_FORMATS,
        ENCODER_MAP,
    )
except ModuleNotFoundError as exc:
    print("convert module required: {}".format(exc))
    sys.exit(2)

try:
    from core import (
        save_tags, set_embedded_cover, read_embedded_cover_b64,
        has_embedded_cover, remove_embedded_cover,
    )
    from mutagen.mp3 import MP3
    from mutagen.flac import FLAC
    from mutagen.oggopus import OggOpus
    from mutagen.mp4 import MP4
except ModuleNotFoundError as exc:
    print("mutagen is required: {}".format(exc))
    sys.exit(2)


def ffmpeg_available():
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True, timeout=5)
        subprocess.run(["ffprobe", "-version"], capture_output=True, check=True, timeout=5)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


JPEG_COVER = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


def make_audio(path, fmt, duration=1, metadata=None, embed_cover=False):
    codec_map = {
        ".mp3": "libmp3lame",
        ".flac": "flac",
        ".m4a": "aac",
        ".opus": "libopus",
        ".wav": "pcm_s16le",
    }
    codec = codec_map[fmt]
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", "sine=frequency=440:duration={}".format(duration),
        "-c:a", codec,
    ]
    if metadata:
        for key, value in metadata.items():
            cmd.extend(["-metadata", "{}={}".format(key, value)])
    cmd.append(path)
    subprocess.run(cmd, capture_output=True, check=True, timeout=30)

    if metadata:
        track = metadata.get("track", 1)
        total = metadata.get("total", 1)
        save_tags(
            path,
            metadata.get("title", ""),
            metadata.get("artist", ""),
            metadata.get("album", ""),
            metadata.get("album_artist", ""),
            metadata.get("year", ""),
            track,
            total,
            metadata.get("genre", ""),
        )

    if embed_cover:
        cover_path = path + ".cover.jpg"
        write_bytes(cover_path, JPEG_COVER)
        set_embedded_cover(path, cover_path)
        os.unlink(cover_path)

    return path


class ConvertTest(unittest.TestCase):

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="amm-convert-test-")

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.tmp, name)

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_probe_valid_file(self):
        path = self.make_test(".mp3", "source.mp3")
        info = probe_audio(path)
        self.assertIn("format", info)
        self.assertIn("codec", info)
        self.assertIn("duration", info)
        self.assertIn("bitrate", info)
        self.assertIn("sample_rate", info)
        self.assertIn("channels", info)
        self.assertGreater(info["duration"], 0)
        self.assertEqual("mp3", info["codec"])

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_probe_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            probe_audio(self.path("nonexistent.mp3"))

    def make_test(self, fmt, name, metadata=None, embed_cover=False):
        return make_audio(self.path(name), fmt, metadata=metadata, embed_cover=embed_cover)

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_convert_mp3(self):
        src = self.make_test(".mp3", "source.mp3", metadata={
            "title": "Test Title", "artist": "Test Artist",
            "album": "Test Album", "year": "2024", "track": 1, "total": 10,
            "genre": "Rock",
        })
        dst = self.path("output.mp3")
        result = convert_audio(src, dst, {"bitrate": "128k"})
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(os.path.isfile(dst))
        self.assertFalse(os.path.isfile(src) and os.path.samefile(src, dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_convert_flac(self):
        src = self.make_test(".flac", "source.flac", metadata={
            "title": "Flac Title", "artist": "Flac Artist",
            "album": "Flac Album", "year": "2023", "track": 2, "total": 8,
        })
        dst = self.path("output.flac")
        result = convert_audio(src, dst)
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(os.path.isfile(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_convert_m4a(self):
        src = self.make_test(".m4a", "source.m4a", metadata={
            "title": "M4A Title", "artist": "M4A Artist",
            "album": "M4A Album", "year": "2022", "track": 3, "total": 12,
            "genre": "Pop",
        })
        dst = self.path("output.m4a")
        result = convert_audio(src, dst, {"bitrate": "192k"})
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(os.path.isfile(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_convert_opus(self):
        src = self.make_test(".opus", "source.opus", metadata={
            "title": "Opus Title", "artist": "Opus Artist",
            "album": "Opus Album", "year": "2021", "track": 4, "total": 5,
        })
        dst = self.path("output.opus")
        result = convert_audio(src, dst)
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(os.path.isfile(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_convert_wav(self):
        src = self.make_test(".mp3", "source.mp3", metadata={
            "title": "WAV Title", "artist": "WAV Artist",
            "album": "WAV Album", "year": "2020", "track": 1, "total": 1,
        })
        dst = self.path("output.wav")
        result = convert_audio(src, dst)
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(os.path.isfile(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_original_not_modified(self):
        src = self.make_test(".mp3", "source.mp3", metadata={
            "title": "Original", "artist": "Artist",
        })
        src_before = read_bytes(src)
        dst = self.path("output.mp3")
        convert_audio(src, dst)
        self.assertEqual(src_before, read_bytes(src))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_no_overwrite_existing_output(self):
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")
        write_bytes(dst, b"pre-existing")
        result = convert_audio(src, dst)
        self.assertFalse(result["success"])
        self.assertTrue(any("already exists" in e for e in result["errors"]))
        self.assertEqual(b"pre-existing", read_bytes(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_missing_input(self):
        result = convert_audio(self.path("missing.mp3"), self.path("out.mp3"))
        self.assertFalse(result["success"])
        self.assertTrue(any("not found" in e for e in result["errors"]))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_unsupported_output_format(self):
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.wma")
        result = convert_audio(src, dst)
        self.assertFalse(result["success"])
        self.assertTrue(any("Unsupported output format" in e for e in result["errors"]))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_metadata_preserved_mp3(self):
        src = self.make_test(".mp3", "source.mp3", metadata={
            "title": "Meta Title", "artist": "Meta Artist",
            "album": "Meta Album", "year": "2024", "track": 3, "total": 7,
            "genre": "Jazz",
        })
        dst = self.path("output.mp3")
        result = convert_audio(src, dst)
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(result["metadata_transferred"])
        from core import read_title, read_artist, read_album, read_year, read_genre, read_tracknumber, read_total_tracks
        self.assertEqual("Meta Title", read_title(dst))
        self.assertEqual("Meta Artist", read_artist(dst))
        self.assertEqual("Meta Album", read_album(dst))
        self.assertEqual("2024", read_year(dst))
        self.assertEqual("Jazz", read_genre(dst))
        self.assertTrue(read_tracknumber(dst).startswith("3/"))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_metadata_preserved_flac(self):
        src = self.make_test(".flac", "source.flac", metadata={
            "title": "FLAC Meta", "artist": "FLAC Artist",
            "album": "FLAC Album", "year": "2023", "track": 1, "total": 1,
        })
        dst = self.path("output.flac")
        result = convert_audio(src, dst)
        self.assertTrue(result["success"], result["errors"])
        from core import read_title, read_artist
        self.assertEqual("FLAC Meta", read_title(dst))
        self.assertEqual("FLAC Artist", read_artist(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_cover_transferred_mp3(self):
        src = self.make_test(".mp3", "source.mp3", metadata={"title": "Covered"}, embed_cover=True)
        dst = self.path("output.mp3")
        result = convert_audio(src, dst, {"embed_cover": True})
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(result["cover_transferred"])
        self.assertTrue(has_embedded_cover(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_cover_transferred_flac(self):
        src = self.make_test(".flac", "source.flac", metadata={"title": "Covered"}, embed_cover=True)
        dst = self.path("output.flac")
        result = convert_audio(src, dst, {"embed_cover": True})
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(result["cover_transferred"])
        self.assertTrue(has_embedded_cover(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_cover_transferred_opus(self):
        src = self.make_test(".opus", "source.opus", metadata={"title": "Covered"}, embed_cover=True)
        dst = self.path("output.opus")
        result = convert_audio(src, dst, {"embed_cover": True})
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(result["cover_transferred"])
        self.assertTrue(has_embedded_cover(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_cover_not_transferred_wav(self):
        src = self.make_test(".mp3", "source.mp3", metadata={"title": "Covered"}, embed_cover=True)
        dst = self.path("output.wav")
        result = convert_audio(src, dst, {"embed_cover": True})
        self.assertTrue(result["success"], result["errors"])
        self.assertFalse(result["cover_transferred"])

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_lossy_to_lossy_warning(self):
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.opus")
        result = convert_audio(src, dst)
        self.assertTrue(result["success"], result["errors"])
        self.assertTrue(any("Lossy-to-lossy" in w for w in result["warnings"]))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_lossless_to_lossy_no_warning(self):
        src = self.make_test(".flac", "source.flac")
        dst = self.path("output.mp3")
        result = convert_audio(src, dst)
        self.assertTrue(result["success"], result["errors"])
        self.assertFalse(any("Lossy-to-lossy" in w for w in result["warnings"]))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_temp_cleanup_on_ffmpeg_failure(self):
        src = self.path("nonexistent.mp3")
        dst = self.path("output.mp3")
        result = convert_audio(src, dst)
        self.assertFalse(result["success"])
        remaining = [f for f in os.listdir(self.tmp) if f.startswith(".tmp") or f.endswith(".tmp")]
        self.assertEqual([], remaining)

    # ------------------------------------------------------------------
    # Hardening tests (collision, concurrency, timeout, cleanup)
    # ------------------------------------------------------------------

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_destination_already_exists(self):
        """Output file already exists: conversion must not overwrite."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")
        # Pre-create the destination file with sentinel content.
        write_bytes(dst, b"SENTINEL-PREEXISTING")

        result = convert_audio(src, dst)

        self.assertFalse(result["success"])
        self.assertTrue(any("already exists" in e for e in result["errors"]))
        # The pre-existing file must be untouched.
        self.assertEqual(b"SENTINEL-PREEXISTING", read_bytes(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_no_overwrite_after_successful_conversion(self):
        """First conversion succeeds; second to same output must not overwrite."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        result1 = convert_audio(src, dst)
        self.assertTrue(result1["success"], result1["errors"])
        self.assertTrue(os.path.isfile(dst))

        result2 = convert_audio(src, dst)
        self.assertFalse(result2["success"])
        self.assertTrue(any("already exists" in e for e in result2["errors"]))
        # Original output must be intact.
        self.assertTrue(os.path.isfile(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_concurrent_conversion_no_overwrite(self):
        """Two sequential conversions to the same output: only one succeeds.
        Note: In production, each PHP request runs in a separate process, so
        there is no shared global state between concurrent conversions. This
        test verifies the os.link collision avoidance works sequentially.
        """
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        result1 = convert_audio(src, dst)
        self.assertTrue(result1["success"], result1["errors"])

        result2 = convert_audio(src, dst)
        self.assertFalse(result2["success"])
        self.assertTrue(any("already exists" in e for e in result2["errors"]))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_link_error_no_overwrite(self):
        """os.link failure must return structured error without overwriting."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        def failing_link(src_path, dst_path):
            raise OSError("simulated link failure")

        with mock.patch("convert._encoder_available", return_value=True), \
             mock.patch("convert.os.link", side_effect=failing_link):
            result = convert_audio(src, dst)

        self.assertFalse(result["success"])
        self.assertTrue(any("Unable to publish" in e for e in result["errors"]))
        # Output must not exist (no fallback to os.replace).
        self.assertFalse(os.path.exists(dst))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_temp_cleanup_on_link_error(self):
        """Temporary file must be cleaned up after link error."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")
        write_bytes(dst, b"SENTINEL-EXISTING")

        before = set(os.listdir(self.tmp))

        def failing_link(src_path, dst_path):
            raise OSError("simulated link failure")

        with mock.patch("convert._encoder_available", return_value=True), \
             mock.patch("convert.os.link", side_effect=failing_link):
            convert_audio(src, dst)

        after = set(os.listdir(self.tmp))
        # No new temp files should remain.
        new_files = after - before
        tmp_files = [f for f in new_files if f.startswith(".tmp") or f.endswith(".tmp")]
        self.assertEqual([], tmp_files, "leftover temp files: " + str(tmp_files))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_timeout_expired_structured_error(self):
        """subprocess.TimeoutExpired must return structured JSON error, no traceback."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        def timeout_run(cmd, timeout):
            raise subprocess.TimeoutExpired(cmd, timeout)

        with mock.patch("convert._encoder_available", return_value=True), \
             mock.patch("convert._run_ffmpeg", side_effect=timeout_run):
            result = convert_audio(src, dst)

        self.assertFalse(result["success"])
        self.assertTrue(any("timed out" in e.lower() for e in result["errors"]))
        # No traceback: all errors are strings in the errors list.
        for err in result["errors"]:
            self.assertNotIn("Traceback", err)
            self.assertNotIn("File \"", err)

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_nonzero_exit_code_structured_error(self):
        """FFmpeg non-zero exit code must return structured error."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        class FakeResult:
            pass

        with mock.patch("convert._encoder_available", return_value=True), \
             mock.patch("convert._run_ffmpeg", return_value=(1, "", "ffmpeg: simulated error")):
            result = convert_audio(src, dst)

        self.assertFalse(result["success"])
        self.assertTrue(any("FFmpeg failed" in e for e in result["errors"]))
        self.assertTrue(any("simulated error" in e for e in result["errors"]))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_temp_cleanup_on_timeout(self):
        """Temporary file must be cleaned up after timeout."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        before = set(os.listdir(self.tmp))

        def timeout_run(cmd, timeout):
            raise subprocess.TimeoutExpired(cmd, timeout)

        with mock.patch("convert._encoder_available", return_value=True), \
             mock.patch("convert._run_ffmpeg", side_effect=timeout_run):
            convert_audio(src, dst)

        after = set(os.listdir(self.tmp))
        new_files = after - before
        tmp_files = [f for f in new_files if f.startswith(".tmp") or f.endswith(".tmp")]
        self.assertEqual([], tmp_files, "leftover temp files: " + str(tmp_files))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_os_link_filesystem_error_no_fallback_to_replace(self):
        """Cross-filesystem link error must not fall back to os.replace."""
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        def cross_filesystem_link(src_path, dst_path):
            import errno
            raise OSError(errno.EXDEV, "Invalid cross-device link")

        with mock.patch("os.link", side_effect=cross_filesystem_link):
            result = convert_audio(src, dst)

        self.assertFalse(result["success"])
        self.assertTrue(any("Unable to publish" in e for e in result["errors"]))
        # Output must not exist (no fallback to os.replace).
        self.assertFalse(os.path.exists(dst))

    # ------------------------------------------------------------------
    # Process group and signal handling tests
    # ------------------------------------------------------------------

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_setsid_creates_new_session(self):
        """os.setsid() creates a new session where pid == pgid == sid."""
        # Create a subprocess that calls setsid and reports ids.
        code = (
            "import os; "
            "os.setsid(); "
            "print(os.getpid(), os.getpgid(0), os.getsid(0))"
        )
        proc = subprocess.run(
            ["python3", "-c", code],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        pid, pgid, sid = map(int, proc.stdout.split())
        self.assertEqual(pid, pgid)
        self.assertEqual(pid, sid)

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_ffmpeg_inherits_process_group(self):
        """FFmpeg started by Python inherits the parent's process group."""
        # Start a long-running ffmpeg process and check its pgid.
        code = (
            "import os, subprocess, time, signal; "
            "os.setsid(); "
            "my_pgid = os.getpgid(0); "
            "p = subprocess.Popen(['ffmpeg', '-y', '-f', 'lavfi', '-i', "
            "'sine=frequency=440:duration=10', '-c:a', 'pcm_s16le', "
            "'/tmp/ffmpeg_inherit_test.wav']); "
            "ff_pgid = os.getpgid(p.pid); "
            "p.terminate(); p.wait(); "
            "print(my_pgid, ff_pgid)"
        )
        proc = subprocess.run(
            ["python3", "-c", code],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        my_pgid, ff_pgid = map(int, proc.stdout.split())
        self.assertEqual(my_pgid, ff_pgid)

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_sigterm_handler_terminates_ffmpeg(self):
        """SIGTERM handler terminates FFmpeg child process."""
        import convert

        # Start FFmpeg via Popen and capture the process object.
        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        cmd = convert._build_ffmpeg_cmd(src, dst, ".mp3", {})
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        # Simulate the SIGTERM handler behavior.
        convert._ffmpeg_proc = proc
        convert._handle_sigterm(signal.SIGTERM, None)

        # FFmpeg should have been terminated.
        proc.wait(timeout=5)
        proc.communicate()
        self.assertIsNotNone(proc.returncode)
        self.assertTrue(proc.returncode < 0, "FFmpeg should be terminated by signal")

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_sigterm_flag_set(self):
        """SIGTERM handler sets _sigterm_received flag."""
        import convert

        convert._sigterm_received = False
        convert._handle_sigterm(signal.SIGTERM, None)
        self.assertTrue(convert._sigterm_received)

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_temp_cleanup_after_signal_termination(self):
        """Temporary file is cleaned up after signal termination path."""
        import convert

        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        # Simulate a signal-received state by mocking _run_ffmpeg.
        def mocked_run(cmd, timeout):
            convert._sigterm_received = True
            return (-1, b"", b"")

        before = set(os.listdir(self.tmp))

        with mock.patch("convert._run_ffmpeg", side_effect=mocked_run):
            result = convert_audio(src, dst)

        self.assertFalse(result["success"])
        self.assertTrue(any("terminated by signal" in e for e in result["errors"]))

        after = set(os.listdir(self.tmp))
        new_files = after - before
        tmp_files = [f for f in new_files if f.startswith(".tmp") or f.endswith(".tmp")]
        self.assertEqual([], tmp_files, "leftover temp files: " + str(tmp_files))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_no_orphan_ffmpeg_after_termination(self):
        """No FFmpeg process remains after Python terminates it."""
        import convert

        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        cmd = convert._build_ffmpeg_cmd(src, dst, ".mp3", {})
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        # Simulate SIGTERM handler.
        convert._ffmpeg_proc = proc
        convert._sigterm_received = False
        convert._handle_sigterm(signal.SIGTERM, None)

        proc.wait(timeout=5)
        proc.communicate()

        # Verify no ffmpeg processes remain by scanning /proc.
        orphans = []
        for pid_dir in os.listdir("/proc"):
            if not pid_dir.isdigit():
                continue
            try:
                with open(f"/proc/{pid_dir}/cmdline", "rb") as f:
                    cmdline = f.read()
                if b"ffmpeg" in cmdline:
                    orphans.append(pid_dir)
            except (OSError, IOError):
                pass
        self.assertEqual([], orphans, "FFmpeg orphans found: " + str(orphans))

    @unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not available")
    def test_popen_terminate_error_handled(self):
        """Errors during FFmpeg termination are handled gracefully."""
        import convert

        src = self.make_test(".mp3", "source.mp3")
        dst = self.path("output.mp3")

        class FailingProc:
            def poll(self):
                return None

            def terminate(self):
                raise OSError("simulated terminate failure")

        convert._ffmpeg_proc = FailingProc()
        convert._sigterm_received = False

        # Should not raise an exception.
        try:
            convert._handle_sigterm(signal.SIGTERM, None)
        except Exception as exc:
            self.fail("_handle_sigterm raised an exception: " + str(exc))

        self.assertTrue(convert._sigterm_received)


if __name__ == "__main__":
    unittest.main(verbosity=2)
