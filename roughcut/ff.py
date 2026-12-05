"""Thin wrappers around the ffmpeg / ffprobe binaries."""
import json
import os
import re
import shutil
import subprocess

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class FFmpegError(RuntimeError):
    pass


def binaries():
    ff = os.environ.get("ROUGHCUT_FFMPEG") or shutil.which("ffmpeg")
    fp = os.environ.get("ROUGHCUT_FFPROBE") or shutil.which("ffprobe")
    if not ff or not fp:
        raise FFmpegError("ffmpeg and ffprobe must be on PATH (or set ROUGHCUT_FFMPEG / ROUGHCUT_FFPROBE)")
    return ff, fp


def run(args, timeout=3600, cwd=None, check=True):
    p = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=NO_WINDOW, cwd=cwd)
    if check and p.returncode != 0:
        tail = p.stderr.decode("utf-8", "replace")[-1500:]
        raise FFmpegError("%s exited with %d:\n%s" % (os.path.basename(args[0]), p.returncode, tail))
    return p


def ffmpeg(args, timeout=3600, cwd=None, check=True):
    return run([binaries()[0], "-hide_banner", "-nostdin", "-y"] + list(args), timeout, cwd, check)


_VERSION = None


def version():
    """(major, minor) of the ffmpeg on PATH. Git snapshots ("N-...") count as new."""
    global _VERSION
    if _VERSION is None:
        out = run([binaries()[0], "-version"]).stdout.decode("utf-8", "replace")
        m = re.search(r"ffmpeg version n?(\d+)(?:\.(\d+))?", out)
        _VERSION = (int(m.group(1)), int(m.group(2) or 0)) if m else (99, 0)
    return _VERSION


def filter_script_args(path):
    """ffmpeg 7+ reads option values from files with -/option; older builds use -filter_complex_script."""
    return ["-/filter_complex", path] if version() >= (7, 0) else ["-filter_complex_script", path]


def probe(path):
    """Duration, size, frame rate and whether there is an audio stream."""
    p = run([binaries()[1], "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,sample_rate",
             "-of", "json", path], 120)
    data = json.loads(p.stdout.decode("utf-8", "replace") or "{}")
    info = {"duration": float(data.get("format", {}).get("duration") or 0.0), "has_audio": False,
            "width": None, "height": None, "fps": None, "vcodec": None, "acodec": None}
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and info["width"] is None:
            info.update(width=s.get("width"), height=s.get("height"), vcodec=s.get("codec_name"))
            num, _, den = (s.get("avg_frame_rate") or "0/1").partition("/")
            try:
                info["fps"] = round(float(num) / float(den or 1), 3) if float(den or 1) else None
            except ValueError:
                info["fps"] = None
        elif s.get("codec_type") == "audio" and not info["has_audio"]:
            info.update(has_audio=True, acodec=s.get("codec_name"))
    return info
