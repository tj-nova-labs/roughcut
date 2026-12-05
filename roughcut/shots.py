"""Load and validate a shot list (shots.json).

{
  "fps": 24,
  "shots": [
    {"video": "shots/01.mp4",            # required, relative to this file
     "audio": "shots/01.wav",            # optional lossless track from the generator
     "scene": "kitchen",                 # same scene -> soft cut; new scene -> J cut
     "cut": "auto",                      # auto | same | space | time (override the cut type into this shot)
     "note": "Next morning, ...",        # shot description; a time phrase at the start means a time jump
     "dialogue": [{"speaker": "MEI", "line": "..."}],
     "speech": [[0.9, 2.6]],             # optional: seconds with speech; otherwise detected
     "trim": {"vin": 1.2, "vout": 4.0, "ain_min": 1.5, "aout_max": 4.0}}   # optional director override
  ]
}
"""
import json
import os

from roughcut import ff

CUT_TYPES = ("auto", "same", "space", "time")


class ShotListError(ValueError):
    pass


def load(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    base = os.path.dirname(os.path.abspath(path))
    fps = data.get("fps", 24)
    if not isinstance(fps, (int, float)) or not 1 <= fps <= 120:
        raise ShotListError("fps must be a number between 1 and 120")
    shots = data.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ShotListError("shots must be a non-empty list")
    out = []
    for n, s in enumerate(shots):
        if not isinstance(s, dict) or not s.get("video"):
            raise ShotListError("shot %d: 'video' is required" % n)
        cut = s.get("cut", "auto")
        if cut not in CUT_TYPES:
            raise ShotListError("shot %d: cut must be one of %s" % (n, ", ".join(CUT_TYPES)))
        video = os.path.normpath(os.path.join(base, s["video"]))
        if not os.path.exists(video):
            raise ShotListError("shot %d: video not found: %s" % (n, s["video"]))
        audio = s.get("audio")
        if audio:
            audio = os.path.normpath(os.path.join(base, audio))
            if not os.path.exists(audio):
                raise ShotListError("shot %d: audio not found: %s" % (n, s["audio"]))
        speech = s.get("speech")
        if speech is not None:
            try:
                speech = [[float(a), float(b)] for a, b in speech]
            except (TypeError, ValueError):
                raise ShotListError("shot %d: speech must be a list of [start, end] seconds" % n)
        out.append({
            "i": n,
            "id": str(s.get("id", n + 1)),
            "video": video,
            "audio": audio or None,
            "scene": str(s.get("scene") or s.get("location") or ""),
            "cut": cut,
            "note": str(s.get("note") or s.get("text") or ""),
            "dialogue": s.get("dialogue") or [],
            "speech": speech,
            "trim": s.get("trim") or {},
        })
    ids = [s["id"] for s in out]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise ShotListError("duplicate shot id: %s (ids default to the position, 1-based)" % ", ".join(dup))
    return {"fps": fps, "base": base, "shots": out}


def measure(shotlist):
    """Fill in duration and audio presence from ffprobe."""
    for s in shotlist["shots"]:
        info = ff.probe(s["video"])
        if info["duration"] <= 0:
            raise ShotListError("shot %s: could not read the duration of %s" % (s["id"], s["video"]))
        s["dur"] = info["duration"]
        s["width"], s["height"], s["src_fps"] = info["width"], info["height"], info["fps"]
        s["has_audio"] = bool(s["audio"]) or info["has_audio"]
    return shotlist
