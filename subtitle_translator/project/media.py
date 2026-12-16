"""Optional local video decoding. No network protocols, playback daemon or model."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .errors import ProjectError

# Restrict demuxing to self-contained containers (no playlists or concat scripts).
_INPUT = ["-protocol_whitelist", "file", "-format_whitelist",
          "matroska,webm,avi,mpegts,mpeg,mov,mp4,m4a,3gp,3g2,mj2"]
_SCALE = "scale=960:540:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1"


def installed():
    return all(shutil.which(name) for name in ("ffmpeg", "ffprobe"))


def _run(name, *args):
    binary = shutil.which(name)
    if not binary:
        raise ProjectError("video_tools_missing", "Install FFmpeg and FFprobe for local video access")
    try:
        return subprocess.run([binary, "-hide_banner", *args], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=40, check=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProjectError("invalid_video", "Cannot decode this local video with FFmpeg") from exc


def signature(path):
    try:
        if path.resolve(strict=True) != path or not path.is_file():
            raise OSError
        stat = path.stat()
        return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]
    except (OSError, RuntimeError) as exc:
        raise ProjectError("video_unavailable", "Relink the original video") from exc


def inspect_video(path):
    before = signature(path)
    probe = _run("ffprobe", "-v", "error", *_INPUT, "-select_streams", "V:0",
                 "-show_entries", "stream=index:format=duration", "-of", "json", str(path))
    try:
        info = json.loads(probe.stdout)
        duration = round(float(info["format"]["duration"]) * 1000)
        if duration <= 0 or not info["streams"]:
            raise ValueError
    except (KeyError, ValueError, OverflowError) as exc:
        raise ProjectError("invalid_video", "A video stream with a known duration is required") from exc
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise ProjectError("video_unavailable", "Cannot read the local video") from exc
    if before != signature(path):
        raise ProjectError("video_unavailable", "Video changed during linking")
    return dict(video_id=digest.hexdigest(), duration_ms=duration, signature=before)


def decode(path, at_ms, clip_ms=None):
    """Sample the last presented picture at the requested instant, including the final frame."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / ("preview.webm" if clip_ms else "frame.jpg")
        if clip_ms:
            _run("ffmpeg", "-v", "error", "-ss", f"{at_ms/1000:.3f}", *_INPUT, "-i", str(path),
                 "-t", f"{clip_ms/1000:.3f}", "-map", "0:V:0", "-map", "0:a:0?",
                 "-map_metadata", "-1", "-map_chapters", "-1", "-vf", "fps=24," + _SCALE,
                 "-c:v", "libvpx", "-pix_fmt", "yuv420p", "-deadline", "realtime", "-cpu-used", "6",
                 "-b:v", "1200k", "-c:a", "libopus", "-ac", "2", "-b:a", "80k", str(target))
            pts = None
        else:
            # Seek near the target, preserving PTS relative to the beginning of the movie.
            # update=1 leaves the last accepted picture even on variable-frame-rate sources.
            seek = max(0, at_ms - 1000)
            result = _run("ffmpeg", "-nostats", "-copyts", "-start_at_zero",
                          "-ss", f"{seek/1000:.3f}", "-t", f"{(at_ms-seek+100)/1000:.3f}",
                          *_INPUT, "-i", str(path), "-map", "0:V:0", "-map_metadata", "-1",
                          "-vf", f"settb=1/1000,select=lte(pts\\,{at_ms}),showinfo," + _SCALE,
                          "-fps_mode", "passthrough", "-q:v", "3", "-update", "1", str(target))
            stamps = re.findall(rb"showinfo.*?\bpts:\s*(-?\d+)", result.stderr)
            if not stamps:
                raise ProjectError("video_out_of_range", "No frame near this time")
            pts = int(stamps[-1])
        if not target.is_file() or not 0 < target.stat().st_size <= 8 * 1024 * 1024:
            raise ProjectError("invalid_video", "No usable preview was produced")
        return target.read_bytes(), pts
