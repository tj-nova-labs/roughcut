"""Quality control for a finished film: spec, loudness, black frames, cut accuracy against the EDL."""
import re

from roughcut import ff
from roughcut.render import loudness

LUFS_TARGET, LUFS_TOL = -14.0, 1.0
TP_MAX = -1.0
ST_MAX = -9.0


def black_frames(path, duration, head=1.0, tail=1.6):
    """Black intervals outside the opening fade-in (first `head` s) and closing fade-out (last `tail` s)."""
    p = ff.ffmpeg(["-i", path, "-vf", "blackdetect=d=0.04:pic_th=0.98:pix_th=0.10", "-an", "-f", "null", "-"],
                  1800, check=False)
    found = re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", p.stderr.decode("utf-8", "replace"))
    out = []
    for s, e in ((float(a), float(b)) for a, b in found):
        s2, e2 = max(s, head), min(e, duration - tail)
        if e2 - s2 > 0.001:
            out.append([round(s, 3), round(e, 3)])
    return out


def scene_cuts(path, threshold=0.2):
    p = ff.ffmpeg(["-i", path, "-vf", "select='gt(scene,%s)',showinfo" % threshold, "-an", "-f", "null", "-"],
                  1800, check=False)
    return [float(x) for x in re.findall(r"pts_time:([\d.]+)", p.stderr.decode("utf-8", "replace"))]


def cut_accuracy(path, edl):
    """For every planned cut, the nearest detected picture change and the offset in frames.
    Cuts between near-identical shots may not register as a scene change; those report detected=None."""
    fps = edl["fps"]
    got = scene_cuts(path)
    rows = []
    for c in edl["clips"][1:]:
        near = min(got, key=lambda g: abs(g - c["t0"])) if got else None
        off = None if near is None else round((near - c["t0"]) * fps, 1)
        if off is not None and abs(off) > 3:
            near, off = None, None
        rows.append({"shot": c["id"], "planned": round(c["t0"], 3), "detected": near, "offset_frames": off})
    return rows


def check(path, edl=None):
    """Returns {"checks": [{name, status, value, expect}], "ok": bool}. status: pass | warn | fail | info."""
    info = ff.probe(path)
    checks = []

    def add(name, status, value, expect=""):
        checks.append({"name": name, "status": status, "value": value, "expect": expect})

    add("duration", "info", "%.2f s" % info["duration"])
    add("video", "info", "%sx%s %s fps %s" % (info["width"], info["height"], info["fps"], info["vcodec"]))
    add("audio stream", "pass" if info["has_audio"] else "fail", info["acodec"] or "none", "present")
    if edl:
        drift = info["duration"] - edl["total"]
        add("length vs EDL", "pass" if abs(drift) <= 2.0 / edl["fps"] else "warn",
            "%+.3f s" % drift, "within 2 frames")
    if info["has_audio"]:
        i, tp, st = loudness(path)
        if i is not None:
            add("integrated loudness", "pass" if abs(i - LUFS_TARGET) <= LUFS_TOL else "warn",
                "%.1f LUFS" % i, "%.0f +/- %.0f" % (LUFS_TARGET, LUFS_TOL))
        if tp is not None:
            add("true peak", "pass" if tp <= TP_MAX else "fail", "%.1f dBTP" % tp, "<= %.1f" % TP_MAX)
        if st is not None:
            add("max short-term", "pass" if st <= ST_MAX else "warn", "%.1f LUFS" % st, "<= %.0f" % ST_MAX)
    blacks = black_frames(path, info["duration"])
    add("black frames", "pass" if not blacks else "fail",
        "none" if not blacks else ", ".join("%.2f-%.2f" % (s, e) for s, e in blacks),
        "none outside the fades")
    if edl and len(edl["clips"]) > 1:
        rows = cut_accuracy(path, edl)
        seen = [r for r in rows if r["offset_frames"] is not None]
        worst = max([abs(r["offset_frames"]) for r in seen] or [0.0])
        add("cuts on the planned frame", "pass" if worst <= 1.0 else "fail",
            "%d/%d detected, worst %.1f frames" % (len(seen), len(rows), worst), "<= 1 frame")
    ok = not any(c["status"] == "fail" for c in checks)
    return {"file": path, "ok": ok, "checks": checks}
