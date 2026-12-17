#!/usr/bin/env python3
import os
import sys
import json
import base64
import tempfile
import subprocess
import signal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import (
    read_title,
    read_artist,
    read_album,
    read_album_artist,
    read_tracknumber,
    read_total_tracks,
    read_year,
    read_genre,
    read_duration,
    save_tags,
    set_embedded_cover,
    has_embedded_cover,
    read_embedded_cover_b64,
    COVER_EXTS,
    SUPPORTED,
)

OUTPUT_FORMATS = (".mp3", ".flac", ".m4a", ".opus", ".wav")

ENCODER_MAP = {
    ".mp3": "libmp3lame",
    ".flac": "flac",
    ".m4a": "aac",
    ".opus": "libopus",
    ".wav": "pcm_s16le",
}

LOSSY_EXTENSIONS = (".mp3", ".m4a", ".opus", ".aac", ".ogg")

# Global state for signal-safe cleanup.
_ffmpeg_proc = None
_temp_output_path = None
_sigterm_received = False


def _handle_sigterm(signum, frame):
    global _sigterm_received
    _sigterm_received = True
    if _ffmpeg_proc is not None:
        try:
            if _ffmpeg_proc.poll() is None:
                _ffmpeg_proc.terminate()
        except Exception:
            pass


signal.signal(signal.SIGTERM, _handle_sigterm)


def _run_ffmpeg(cmd, timeout):
    """Run FFmpeg via Popen with explicit process control.

    Returns (returncode, stdout, stderr) or raises on signal termination.
    Uses a local variable for the Popen object to avoid race conditions
    with the global _ffmpeg_proc used by the signal handler.
    Explicitly closes pipe file descriptors after communicate() to avoid
    ResourceWarning on garbage collection.
    """
    global _ffmpeg_proc
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    _ffmpeg_proc = proc
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        returncode = proc.returncode
        return returncode, stdout, stderr
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        returncode = proc.returncode
        return returncode, stdout, stderr
    finally:
        _ffmpeg_proc = None
        # Explicitly close any remaining open pipe file descriptors.
        # communicate() normally closes them, but this guards against
        # edge cases where they remain open (e.g. early process exit).
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass


def _encoder_available(name):
    result = subprocess.run(
        ["ffmpeg", "-encoders"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if result.returncode != 0:
        return False
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == name and parts[0].startswith("A"):
            return True
    return False


def _is_lossy(ext):
    return ext.lower() in LOSSY_EXTENSIONS


def probe_audio(path):
    if not os.path.isfile(path):
        raise FileNotFoundError("File not found: " + path)
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-print_format", "json",
            "-show_format", "-show_streams",
            path,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError("ffprobe failed: " + result.stderr.strip())
    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    duration = 0
    v = fmt.get("duration") or audio_stream.get("duration")
    if v is not None:
        try:
            duration = float(v)
        except (TypeError, ValueError):
            duration = 0
    bitrate = 0
    v = fmt.get("bit_rate")
    if v is not None:
        try:
            bitrate = int(v)
        except (TypeError, ValueError):
            bitrate = 0
    return {
        "format": fmt.get("format_name", "") or "",
        "codec": audio_stream.get("codec_name", "") or "",
        "duration": duration,
        "bitrate": bitrate,
        "sample_rate": int(audio_stream.get("sample_rate") or 0) or 0,
        "channels": int(audio_stream.get("channels") or 0) or 0,
    }


def _read_metadata(path):
    return {
        "title": read_title(path),
        "artist": read_artist(path),
        "album": read_album(path),
        "album_artist": read_album_artist(path),
        "year": read_year(path),
        "genre": read_genre(path),
        "tracknumber": read_tracknumber(path),
        "total_tracks": read_total_tracks(path),
    }


def _read_cover_bytes(path):
    info = read_embedded_cover_b64(path)
    if not info:
        return None
    try:
        return base64.b64decode(info["data"]), info.get("mime", "image/jpeg")
    except Exception:
        return None


def _build_ffmpeg_cmd(input_path, output_path, output_ext, options):
    cmd = ["ffmpeg", "-y", "-i", input_path, "-vn"]
    cmd.extend(["-c:a", ENCODER_MAP[output_ext]])
    bitrate = options.get("bitrate")
    if bitrate:
        cmd.extend(["-b:a", str(bitrate)])
    quality = options.get("quality")
    if quality is not None and output_ext == ".mp3":
        cmd.extend(["-q:a", str(quality)])
    cmd.append(output_path)
    return cmd


def _cleanup_temp(temp_output):
    if temp_output is not None and os.path.exists(temp_output):
        try:
            os.unlink(temp_output)
        except OSError:
            pass


def convert_audio(input_path, output_path, options=None):
    global _sigterm_received, _temp_output_path

    options = options or {}
    warnings = []
    errors = []

    input_path = os.path.abspath(input_path)
    output_path = os.path.abspath(output_path)

    if not os.path.isfile(input_path):
        return {
            "success": False,
            "output_path": output_path,
            "warnings": warnings,
            "errors": ["Input file not found: " + input_path],
            "metadata_transferred": False,
            "cover_transferred": False,
        }

    if os.path.lexists(output_path):
        return {
            "success": False,
            "output_path": output_path,
            "warnings": warnings,
            "errors": ["Output file already exists: " + output_path],
            "metadata_transferred": False,
            "cover_transferred": False,
        }

    input_ext = os.path.splitext(input_path)[1].lower()
    output_ext = os.path.splitext(output_path)[1].lower()

    if output_ext not in OUTPUT_FORMATS:
        return {
            "success": False,
            "output_path": output_path,
            "warnings": warnings,
            "errors": ["Unsupported output format: " + output_ext],
            "metadata_transferred": False,
            "cover_transferred": False,
        }

    encoder = ENCODER_MAP[output_ext]
    if not _encoder_available(encoder):
        return {
            "success": False,
            "output_path": output_path,
            "warnings": warnings,
            "errors": ["Encoder not available: " + encoder],
            "metadata_transferred": False,
            "cover_transferred": False,
        }

    output_dir = os.path.dirname(output_path)
    if not output_dir:
        output_dir = "."
    if not os.path.isdir(output_dir):
        return {
            "success": False,
            "output_path": output_path,
            "warnings": warnings,
            "errors": ["Output directory not found: " + output_dir],
            "metadata_transferred": False,
            "cover_transferred": False,
        }

    # Create a new session/process group so FFmpeg inherits it.
    # PHP can then signal the entire group with posix_kill(-$pid, ...).
    try:
        os.setsid()
    except OSError as exc:
        warnings.append("Unable to create process group: " + str(exc))

    metadata = _read_metadata(input_path)
    cover_bytes = _read_cover_bytes(input_path)
    cover_transferred = False
    metadata_written = False

    fd, temp_output = tempfile.mkstemp(dir=output_dir, suffix=output_ext)
    os.close(fd)
    _temp_output_path = temp_output
    _sigterm_received = False

    try:
        cmd = _build_ffmpeg_cmd(input_path, temp_output, output_ext, options)
        try:
            returncode, stdout, stderr = _run_ffmpeg(cmd, 300)
        except subprocess.TimeoutExpired:
            errors.append("Conversion timed out")
            return {
                "success": False,
                "output_path": output_path,
                "warnings": warnings,
                "errors": errors,
                "metadata_transferred": False,
                "cover_transferred": False,
            }
        except OSError as exc:
            errors.append("Conversion engine error: " + str(exc))
            return {
                "success": False,
                "output_path": output_path,
                "warnings": warnings,
                "errors": errors,
                "metadata_transferred": False,
                "cover_transferred": False,
            }

        if _sigterm_received:
            errors.append("Conversion terminated by signal")
            return {
                "success": False,
                "output_path": output_path,
                "warnings": warnings,
                "errors": errors,
                "metadata_transferred": False,
                "cover_transferred": False,
            }

        if returncode != 0:
            errors.append("FFmpeg failed: " + stderr.strip()[:500])
            return {
                "success": False,
                "output_path": output_path,
                "warnings": warnings,
                "errors": errors,
                "metadata_transferred": False,
                "cover_transferred": False,
            }

        if not os.path.isfile(temp_output) or os.path.getsize(temp_output) == 0:
            errors.append("Conversion produced empty output")
            return {
                "success": False,
                "output_path": output_path,
                "warnings": warnings,
                "errors": errors,
                "metadata_transferred": False,
                "cover_transferred": False,
            }

        track = 0
        try:
            track_str = metadata["tracknumber"] or ""
            track = int(track_str.split("/")[0]) if track_str else 0
        except (ValueError, TypeError, AttributeError):
            track = 0
        total = 1
        try:
            total_str = metadata["total_tracks"] or ""
            total = int(total_str.split("/")[0]) if total_str else 1
        except (ValueError, TypeError, AttributeError):
            total = 1

        try:
            save_tags(
                temp_output,
                metadata["title"],
                metadata["artist"],
                metadata["album"],
                metadata["album_artist"],
                metadata["year"],
                track,
                total,
                metadata["genre"],
            )
            metadata_written = True
        except Exception as exc:
            warnings.append("Could not write metadata: " + str(exc))

        if cover_bytes and options.get("embed_cover", True) and output_ext != ".wav":
            data, mime = cover_bytes
            if mime == "image/jpeg":
                cover_fd, cover_temp = tempfile.mkstemp(dir=output_dir, suffix=".jpg")
                try:
                    with os.fdopen(cover_fd, "wb") as handle:
                        handle.write(data)
                    set_embedded_cover(temp_output, cover_temp)
                    cover_transferred = True
                except Exception as exc:
                    warnings.append("Could not embed cover: " + str(exc))
                finally:
                    try:
                        os.unlink(cover_temp)
                    except OSError:
                        pass
            else:
                warnings.append("Cover format not transferable: " + mime)

        if _is_lossy(input_ext) and _is_lossy(output_ext):
            warnings.append("Lossy-to-lossy conversion may reduce audio quality")

        # Atomic publish via hard link: never overwrites an existing file.
        try:
            os.link(temp_output, output_path)
        except FileExistsError:
            errors.append("Output file already exists (concurrent conversion)")
            return {
                "success": False,
                "output_path": output_path,
                "warnings": warnings,
                "errors": errors,
                "metadata_transferred": False,
                "cover_transferred": False,
            }
        except OSError as exc:
            errors.append("Unable to publish output file: " + str(exc))
            return {
                "success": False,
                "output_path": output_path,
                "warnings": warnings,
                "errors": errors,
                "metadata_transferred": False,
                "cover_transferred": False,
            }

        # Link succeeded: remove the temp directory entry, keep output_path.
        try:
            os.unlink(temp_output)
        except OSError:
            pass
        temp_output = None

    finally:
        _cleanup_temp(temp_output)
        _temp_output_path = None

    return {
        "success": True,
        "output_path": output_path,
        "warnings": warnings,
        "errors": errors,
        "metadata_transferred": metadata_written,
        "cover_transferred": cover_transferred,
    }


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(json.dumps({"success": False, "error": "Usage: convert.py convert <input> <output> <options_json>"}))
        sys.exit(1)

    command = sys.argv[1]
    if command == "convert":
        input_path = sys.argv[2]
        output_path = sys.argv[3]
        options = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
        result = convert_audio(input_path, output_path, options)
        print(json.dumps(result))
    else:
        print(json.dumps({"success": False, "error": f"Unknown command: {command}"}))
        sys.exit(1)
