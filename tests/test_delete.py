#!/usr/bin/env python3
"""
Audio Metadati Manager — Tests for web/api/delete.php.

Starts the PHP built-in server on a random port, creates synthetic audio
files in a temporary directory, and issues HTTP requests to the delete
endpoint. Every fixture is built on the fly, so the real music library
of the user is never needed.

    docker run --rm -v "$(pwd)/python:/app/python:ro" \
        -v "$(pwd)/tests:/app/tests:ro" \
        audio-metadati-manager:ffmpeg-test \
        /app/.venv/bin/python /app/tests/test_delete.py
"""

import base64
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python"))

try:
    from mutagen.mp3 import MP3
    from mutagen.flac import FLAC
    from mutagen.id3 import ID3, APIC
except ModuleNotFoundError as exc:
    print("mutagen is required: {}".format(exc))
    sys.exit(2)


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_php_server(docroot, port, env=None):
    proc = subprocess.Popen(
        ["php", "-S", "127.0.0.1:{}".format(port), "-t", docroot],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=docroot,
        env=env or os.environ.copy(),
    )
    # Wait for server to be ready.
    for _ in range(50):
        try:
            urllib.request.urlopen("http://127.0.0.1:{}/api/config.php".format(port), timeout=1)
            return proc
        except (urllib.error.URLError, ConnectionRefusedError, OSError):
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError("PHP server did not start on port {}".format(port))


def http_post(port, path, data, timeout=10):
    url = "http://127.0.0.1:{}/{}".format(port, path.lstrip("/"))
    body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {"success": False, "error": "HTTP {}".format(e.code)}


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


JPEG_COVER = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


def make_mp3(path, title="Test", artist="Artist", album="Album", year="2024", track=1, total=1, embed_cover=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "sine=frequency=440:duration=2",
            "-c:a", "libmp3lame",
            "-metadata", "title={}".format(title),
            "-metadata", "artist={}".format(artist),
            "-metadata", "album={}".format(album),
            "-metadata", "date={}".format(year),
            "-metadata", "track={}".format(track),
            "-metadata", "genre=Rock",
            path,
        ],
        capture_output=True, check=True, timeout=30,
    )
    if embed_cover:
        cover_path = path + ".cover.jpg"
        write_bytes(cover_path, JPEG_COVER)
        audio = MP3(path)
        if audio.tags is None:
            audio.add_tags()
        audio.tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=JPEG_COVER))
        audio.save()
        os.unlink(cover_path)
    return path


def make_flac(path, title="Test", artist="Artist", album="Album", year="2024", track=1, total=1):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "sine=frequency=440:duration=2",
            "-c:a", "flac",
            "-metadata", "title={}".format(title),
            "-metadata", "artist={}".format(artist),
            "-metadata", "album={}".format(album),
            "-metadata", "date={}".format(year),
            path,
        ],
        capture_output=True, check=True, timeout=30,
    )
    return path


def make_wav(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "sine=frequency=440:duration=2",
            "-c:a", "pcm_s16le",
            path,
        ],
        capture_output=True, check=True, timeout=30,
    )
    return path


class DeleteEndpointTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = find_free_port()
        cls.tmp = tempfile.mkdtemp(prefix="amm-delete-test-")
        cls.music_dir = os.path.join(cls.tmp, "music")
        os.makedirs(cls.music_dir, exist_ok=True)
        cls.server_env = dict(os.environ)
        cls.server_env["MUSIC_PATH"] = cls.music_dir
        cls.server_env["AUDIO_LIBRARY_OVERRIDE"] = cls.music_dir
        cls.server_proc = start_php_server("/app/web", cls.port, cls.server_env)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "server_proc"):
            cls.server_proc.terminate()
            cls.server_proc.wait(timeout=5)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def delete(self, paths):
        return http_post(self.port, "api/delete.php", {"paths": paths})

    # ------------------------------------------------------------------
    # 1. Single valid file deletion
    # ------------------------------------------------------------------
    def test_delete_single_mp3(self):
        path = os.path.join(self.music_dir, "song.mp3")
        make_mp3(path, "Delete Me", "Artist", "Album", "2024", 1, 1)
        self.assertTrue(os.path.isfile(path))

        res = self.delete([path])
        self.assertTrue(res["success"], res)
        self.assertEqual(res["summary"]["deleted"], 1)
        self.assertEqual(res["summary"]["failed"], 0)
        self.assertEqual(len(res["deleted"]), 1)
        self.assertFalse(os.path.isfile(path), "Original file must be deleted")

    # ------------------------------------------------------------------
    # 2. Multiple file deletion
    # ------------------------------------------------------------------
    def test_delete_multiple(self):
        p1 = os.path.join(self.music_dir, "a.mp3")
        p2 = os.path.join(self.music_dir, "b.flac")
        p3 = os.path.join(self.music_dir, "c.mp3")
        make_mp3(p1, "A", "Ar", "Al", "2024", 1, 3)
        make_flac(p2, "B", "Ar", "Al", "2024", 2, 3)
        make_mp3(p3, "C", "Ar", "Al", "2024", 3, 3)

        res = self.delete([p1, p2, p3])
        self.assertTrue(res["success"], res)
        self.assertEqual(res["summary"]["deleted"], 3)
        self.assertEqual(res["summary"]["failed"], 0)
        self.assertFalse(os.path.isfile(p1))
        self.assertFalse(os.path.isfile(p2))
        self.assertFalse(os.path.isfile(p3))

    # ------------------------------------------------------------------
    # 3. Non-existent file
    # ------------------------------------------------------------------
    def test_delete_nonexistent(self):
        path = os.path.join(self.music_dir, "does_not_exist.mp3")
        res = self.delete([path])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertEqual(res["summary"]["failed"], 1)
        self.assertEqual(len(res["errors"]), 1)
        self.assertIn("error", res["errors"][0])

    # ------------------------------------------------------------------
    # 4. Path outside library
    # ------------------------------------------------------------------
    def test_delete_outside_library(self):
        outside = os.path.join(self.tmp, "outside.mp3")
        write_bytes(outside, b"not-a-real-audio-file")
        res = self.delete([outside])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertEqual(res["summary"]["failed"], 1)
        self.assertTrue(os.path.isfile(outside), "Outside file must not be deleted")

    # ------------------------------------------------------------------
    # 5. Path traversal
    # ------------------------------------------------------------------
    def test_delete_path_traversal(self):
        # Create a file inside the music dir, then try to reach outside via ..
        inner = os.path.join(self.music_dir, "safe.mp3")
        make_mp3(inner, "Safe", "Ar", "Al", "2024", 1, 1)
        # Try to access parent directory through traversal
        traversal = os.path.join(self.music_dir, "sub", "..", "..", "outside.txt")
        os.makedirs(os.path.join(self.music_dir, "sub"), exist_ok=True)
        write_bytes(os.path.join(self.tmp, "outside.txt"), b"secret")
        res = self.delete([traversal])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertTrue(os.path.isfile(inner), "Inner file must not be deleted")
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "outside.txt")), "Outside file must not be deleted")

    # ------------------------------------------------------------------
    # 6. Symlink pointing outside
    # ------------------------------------------------------------------
    def test_delete_symlink_outside(self):
        real_outside = os.path.join(self.tmp, "real_outside.mp3")
        write_bytes(real_outside, b"fake audio")
        symlink_path = os.path.join(self.music_dir, "link_outside.mp3")
        os.symlink(real_outside, symlink_path)
        res = self.delete([symlink_path])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertTrue(os.path.islink(symlink_path), "Symlink must not be deleted")
        self.assertTrue(os.path.isfile(real_outside), "Target must not be deleted")

    # ------------------------------------------------------------------
    # 7. Symlink pointing inside
    # ------------------------------------------------------------------
    def test_delete_symlink_inside(self):
        real_inside = os.path.join(self.music_dir, "real_inside.mp3")
        make_mp3(real_inside, "Real", "Ar", "Al", "2024", 1, 1)
        symlink_path = os.path.join(self.music_dir, "link_inside.mp3")
        os.symlink(real_inside, symlink_path)
        res = self.delete([symlink_path])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertTrue(os.path.islink(symlink_path), "Symlink must not be deleted")
        self.assertTrue(os.path.isfile(real_inside), "Real file must not be deleted")

    # ------------------------------------------------------------------
    # 8. Directory instead of file
    # ------------------------------------------------------------------
    def test_delete_directory(self):
        dir_path = os.path.join(self.music_dir, "not_a_file")
        os.makedirs(dir_path, exist_ok=True)
        res = self.delete([dir_path])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertTrue(os.path.isdir(dir_path), "Directory must not be deleted")

    # ------------------------------------------------------------------
    # 9. Unsupported extension
    # ------------------------------------------------------------------
    def test_delete_unsupported_extension(self):
        txt_path = os.path.join(self.music_dir, "notes.txt")
        write_bytes(txt_path, b"not audio")
        res = self.delete([txt_path])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertTrue(os.path.isfile(txt_path), "Unsupported file must not be deleted")

    # ------------------------------------------------------------------
    # 10. Duplicate paths
    # ------------------------------------------------------------------
    def test_delete_duplicate_paths(self):
        path = os.path.join(self.music_dir, "dup.mp3")
        make_mp3(path, "Dup", "Ar", "Al", "2024", 1, 1)
        res = self.delete([path, path])
        self.assertFalse(res["success"])
        # First should succeed, second should be rejected as duplicate
        self.assertEqual(res["summary"]["deleted"], 1)
        self.assertEqual(res["summary"]["failed"], 1)
        self.assertFalse(os.path.isfile(path))

    # ------------------------------------------------------------------
    # 11. Individual error doesn't block others
    # ------------------------------------------------------------------
    def test_delete_partial_failure(self):
        good = os.path.join(self.music_dir, "good.mp3")
        bad = os.path.join(self.music_dir, "nonexistent.mp3")
        make_mp3(good, "Good", "Ar", "Al", "2024", 1, 1)

        res = self.delete([good, bad])
        self.assertFalse(res["success"])  # overall false because one failed
        self.assertEqual(res["summary"]["deleted"], 1)
        self.assertEqual(res["summary"]["failed"], 1)
        self.assertFalse(os.path.isfile(good), "Good file must be deleted")
        # Bad file doesn't exist, so nothing to check

    # ------------------------------------------------------------------
    # 12. WAV unsupported (not in allowed extensions)
    # ------------------------------------------------------------------
    def test_delete_wav_unsupported(self):
        wav_path = os.path.join(self.music_dir, "audio.wav")
        make_wav(wav_path)
        res = self.delete([wav_path])
        self.assertFalse(res["success"])
        self.assertEqual(res["summary"]["deleted"], 0)
        self.assertTrue(os.path.isfile(wav_path), "WAV must not be deleted (unsupported extension)")

    # ------------------------------------------------------------------
    # 13. Empty paths array
    # ------------------------------------------------------------------
    def test_delete_empty_paths(self):
        res = self.delete([])
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "No paths specified")

    # ------------------------------------------------------------------
    # 14. Valid JSON response structure
    # ------------------------------------------------------------------
    def test_delete_json_structure(self):
        path = os.path.join(self.music_dir, "struct.mp3")
        make_mp3(path, "Struct", "Ar", "Al", "2024", 1, 1)
        res = self.delete([path])
        self.assertIn("success", res)
        self.assertIn("deleted", res)
        self.assertIn("errors", res)
        self.assertIn("summary", res)
        self.assertIn("total", res["summary"])
        self.assertIn("deleted", res["summary"])
        self.assertIn("failed", res["summary"])
        if res["deleted"]:
            self.assertIn("path", res["deleted"][0])
            self.assertIn("name", res["deleted"][0])
        if res["errors"]:
            self.assertIn("path", res["errors"][0])
            self.assertIn("name", res["errors"][0])
            self.assertIn("error", res["errors"][0])

    # ------------------------------------------------------------------
    # 15. No absolute server paths exposed
    # ------------------------------------------------------------------
    def test_delete_no_absolute_paths(self):
        path = os.path.join(self.music_dir, "nopath.mp3")
        make_mp3(path, "NoPath", "Ar", "Al", "2024", 1, 1)
        res = self.delete([path])
        response_str = json.dumps(res)
        # The music_dir should not appear in error messages or paths
        self.assertNotIn(self.music_dir, response_str,
                         "Absolute server path must not be exposed in response")
        # deleted items should use the original path from request, not realpath
        for d in res["deleted"]:
            self.assertEqual(d["path"], os.path.basename(path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
