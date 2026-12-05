"""The edit decision list (EDL): where every shot starts and ends, in picture and in sound.

Rules, in order of priority:
  1. Trim the wind-up and the end drift of every AI shot (4 frames in, 8 frames out),
     but never cut into a line of dialogue.
  2. Picture and sound are cut separately and stay locked to their shot:
       same scene   -> short crossfade of the two shots' production sound
       new space    -> the next shot's sound comes in early (J cut)
       time jump    -> the next scene's sound comes in even earlier
       a line ends right at a cut into a new space -> picture leaves first, sound trails (L cut)
  3. Picture in/out points snap to whole frames, so lips stay in sync after many cuts.
  4. Sound overlaps become equal-power fades; the film fades in over 12 frames and out over 1 s.
"""
import math
import re

SPEECH_PAD = 0.12        # breath kept around a line
L_CUT_WINDOW = 0.30      # a line ending this close to a cut into a new space triggers an L cut
FADE_OUT_FILM = 1.0

TIME_JUMP = re.compile(
    r"^\s*(第[一二三四五六七八九十两\d]+天|第二天|次日|隔天|翌日|清晨|凌晨|早上|天快亮|天亮|傍晚|黄昏|深夜|后来|几天后|"
    r"一周后|多年后|半年后|the next|next (night|day|morning|week)|on the (second|third|fourth|next) (night|day)|"
    r"near dawn|at dawn|the following|later that|later,|years later|days later|weeks later|hours later|"
    r"meanwhile|that night|the morning after)", re.I)


class Timing(object):
    """All the frame-based numbers, converted to seconds for a given frame rate."""

    def __init__(self, fps=24):
        self.fps = float(fps)
        fr = 1.0 / self.fps
        self.fr = fr
        self.head_v = 4 * fr                 # picture trimmed from the start (AI wind-up)
        self.tail_v = 8 * fr                 # picture trimmed from the end (AI drift)
        self.lead = {"same": 2 * fr, "space": 8 * fr, "time": 16 * fr}   # next shot's sound enters early
        self.lag = {"same": 2 * fr, "space": 2 * fr, "time": 4 * fr}     # previous shot's sound trails
        self.fade_in_film = 12 * fr


def cut_type(a, b):
    if b.get("cut") in ("same", "space", "time"):
        return b["cut"]
    if TIME_JUMP.match(b.get("note") or ""):
        return "time"
    return "space" if a.get("scene") != b.get("scene") else "same"


def plan(shots, fps=24):
    """shots: dicts with i, dur, scene, cut, note, speech, trim. Returns (clips, total_seconds).
    Each clip gets vin/vout (picture), ain/aout (sound), fin/fout/fout_start (sound fades),
    P (where source time 0 sits on the film timeline) and t0/t1 (picture on the timeline)."""
    T = Timing(fps)
    clips = [dict(s) for s in shots]
    for c in clips:
        o = c.get("trim") or {}
        c["vin"], c["vout"] = T.head_v, c["dur"] - T.tail_v
        if c["speech"]:  # never trim into a line (unless the director set the point)
            if "vin" not in o:
                c["vin"] = min(c["vin"], max(0.0, c["speech"][0][0] - 0.05))
            if "vout" not in o:
                c["vout"] = max(c["vout"], min(c["dur"], c["speech"][-1][1] + SPEECH_PAD))
        if "vin" in o:
            c["vin"] = float(o["vin"])
        if "vout" in o:
            c["vout"] = float(o["vout"])
        c["ain_min"] = float(o.get("ain_min", 0.0))
        c["aout_max"] = float(o.get("aout_max", c["dur"]))
        c["ain"], c["aout"] = max(c["vin"], c["ain_min"]), min(c["vout"], c["aout_max"])
        c["cut_in"] = "start"
        c["l_cut"] = False
    for a, b in zip(clips, clips[1:]):
        kind = cut_type(a, b)
        b["cut_in"] = kind
        lead, lag = T.lead[kind], T.lag[kind]
        # L cut: into a new space or time, a line that ends right at the cut keeps playing over the next picture
        if kind != "same" and a["speech"]:
            end = a["speech"][-1][1]
            if a["vout"] - end < L_CUT_WINDOW and end - a["vin"] > 1.5:
                a["vout"] = max(a["vin"] + 1.0, end - 0.25)
                lag = max(lag, min(a["dur"], end + SPEECH_PAD) - a["vout"])
                a["l_cut"] = True
        # J cut: the next shot's sound starts `lead` early; it needs head room, so trim a little more picture
        if b["vin"] < lead and "vin" not in (b.get("trim") or {}):
            first_speech = b["speech"][0][0] if b["speech"] else 99.0
            if first_speech > lead + 0.05:
                b["vin"] = lead
        b["ain"] = max(b["ain_min"], max(0.0, b["vin"] - lead))
        a["aout"] = min(a["aout_max"], min(a["dur"], a["vout"] + lag))
    # Snap picture to whole frames. Unsnapped points drift a fraction of a frame per cut; after five cuts
    # picture trails sound by three frames and lip sync is visibly off.
    for c in clips:
        c["vin"] = round(c["vin"] * T.fps) / T.fps
        c["vout"] = min(math.floor(c["dur"] * T.fps + 1e-6), round(c["vout"] * T.fps)) / T.fps
        if c["vout"] - c["vin"] < T.fr:
            raise ValueError("shot %s is shorter than one frame after trimming" % c.get("id", c["i"]))
        c["ain"] = max(c["ain_min"], min(c["ain"], c["vin"]))
        c["aout"] = min(c["aout_max"], max(c["aout"], c["vout"]))
    t = 0.0
    for c in clips:
        c["P"] = t - c["vin"]
        c["t0"], c["t1"] = t, t + (c["vout"] - c["vin"])
        t = c["t1"]
    total = t
    # Sound fades = the overlap with the neighbouring shot's sound (equal-power curves at render time)
    for k, c in enumerate(clips):
        if k == 0:
            c["fin"] = T.fade_in_film
        else:
            prev = clips[k - 1]
            c["fin"] = max(2 * T.fr, (prev["P"] + prev["aout"]) - (c["P"] + c["ain"]))
        if k + 1 < len(clips):
            nxt = clips[k + 1]
            overlap = (c["P"] + c["aout"]) - (nxt["P"] + nxt["ain"])
            c["fout"] = max(T.fr, overlap)
            last_speech = max([e for _, e in c["speech"]] or [0.0]) + SPEECH_PAD
            c["fout_start"] = max(c["aout"] - c["fout"], min(last_speech, c["aout"] - 2 * T.fr))
            c["fout"] = c["aout"] - c["fout_start"]
        else:  # last shot: sound and picture fade out together
            c["aout"] = c["vout"]
            c["fout"] = min(FADE_OUT_FILM, c["aout"] - c["ain"])
            c["fout_start"] = c["aout"] - c["fout"]
    return clips, total


def speech_on_timeline(clips, merge_gap=0.85):
    """Dialogue as heard in the finished film (only the part of each shot's sound that plays)."""
    segs = []
    for c in clips:
        for s, e in c["speech"]:
            s2, e2 = max(s, c["ain"]), min(e, c["aout"])
            if e2 > s2:
                segs.append([c["P"] + s2, c["P"] + e2])
    segs.sort()
    merged = []
    for s, e in segs:
        if merged and s - merged[-1][1] < merge_gap:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


EDL_KEYS = ("i", "id", "video", "audio", "has_audio", "dur", "scene", "note", "dialogue", "cut_in", "l_cut",
            "speech", "vin", "vout", "ain", "aout", "fin", "fout", "fout_start", "P", "t0", "t1")


def to_edl(clips, total, fps, width=None, height=None):
    def r(v):
        return round(v, 4) if isinstance(v, float) else v
    return {"roughcut_edl": 1, "fps": fps, "width": width, "height": height, "total": round(total, 4),
            "clips": [{k: r(c.get(k)) for k in EDL_KEYS} for c in clips]}
