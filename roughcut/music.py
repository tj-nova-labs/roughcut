"""Score goes on last: a spotting prompt for any LLM, a validator for its answer, and auto gain + ducking.

roughcut does not generate music. Fill each cue with any instrumental track (a music model, a library,
your own) and give the cue sheet to `roughcut render --music cues.json`.
"""
import json
import os
import re

from roughcut import render as R
from roughcut.edit import speech_on_timeline

SPOT_PROMPT = """You are the music supervisor on a {total:.0f}-second short film. Below is the locked cut.
Make a spotting sheet: where score comes in and goes out.

Rules:
1. Dialogue and each shot's own production sound lead. Score goes on last and sits underneath.
2. Score does not follow picture cuts: every cue starts and ends at least 0.5 s away from any cut,
   on a story beat (a turn in feeling, just after a reveal, a character leaving).
3. Leave room before key lines and reveals: the cue has faded out at least 1.5 s before, or has not started.
4. The opening seconds may be production sound only. No more than {cap:.0f} s of score in total.
5. 2 to 4 cues, each at least 15 s. The last cue resolves at the end (fully faded 2 to 4 s before the end).
6. One theme, one set of instruments, one key and tempo for the whole film. Cues change only mood and density.
7. Instrumental only, no vocals.
{style}
Cuts (seconds): {cuts}
Timeline:
{table}

Reply with one JSON object and nothing else:
{{"theme": "<the film's single theme and instruments, one sentence>", "key": "<e.g. A minor>", "bpm": <integer>,
  "cues": [{{"id": "M1", "start": <seconds>, "end": <seconds>, "why": "<why in here, why out there>",
             "mood": "<mood, density, dynamics for this cue>", "fade_in": <seconds>, "fade_out": <seconds>}}]}}
"""


def timeline_table(clips):
    rows = []
    for c in clips:
        lines = []
        for d in c.get("dialogue") or []:
            tag = "V.O." if d.get("off_screen") else "line"
            lines.append("%s %s: %s" % (tag, d.get("speaker", ""), d.get("line", "")))
        rows.append("[%.1f-%.1f] shot %s %s | picture: %s | %s" % (
            c["t0"], c["t1"], c["id"], c.get("scene") or "", (c.get("note") or "")[:90].replace("\n", " "),
            "; ".join(lines) if lines else "no dialogue"))
    return "\n".join(rows)


def spot_prompt(edl, style=""):
    clips, total = edl["clips"], edl["total"]
    return SPOT_PROMPT.format(total=total, cap=0.65 * total, style=("Style: " + style + "\n") if style else "",
                              cuts=", ".join("%.2f" % c["t0"] for c in clips[1:]) or "none",
                              table=timeline_table(clips))


def parse_cues(text, edl, min_len=12.0):
    """Validate an LLM spotting answer: keep cues off the cuts (>= 0.5 s), inside the film, >= min_len s."""
    clips, total = edl["clips"], edl["total"]
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except ValueError:
        data = {}
    cuts = [c["t0"] for c in clips[1:]]
    cues = []
    for q in data.get("cues", []) if isinstance(data, dict) else []:
        try:
            s, e = float(q["start"]), float(q["end"])
        except (KeyError, TypeError, ValueError):
            continue
        for cut in cuts:
            if abs(s - cut) < 0.5:
                s = cut + 0.6
            if abs(e - cut) < 0.5 and e < total - 1:
                e = cut + 0.6
        s, e = max(0.0, s), min(total, e)
        if e - s < min_len:
            continue
        cues.append({"id": q.get("id") or "M%d" % (len(cues) + 1), "start": round(s, 2), "end": round(e, 2),
                     "why": q.get("why", ""), "mood": q.get("mood", ""),
                     "fade_in": max(0.8, min(6.0, float(q.get("fade_in") or 2.5))),
                     "fade_out": max(1.5, min(8.0, float(q.get("fade_out") or 3.0))),
                     "path": q.get("path", "")})
    if not cues and total >= min_len:  # fallback: one cue under the second half, resolving at the end
        cues = [{"id": "M1", "start": round(total * 0.55, 2), "end": round(total, 2), "why": "fallback",
                 "mood": "tender, slowly rising, resolving at the end", "fade_in": 3.0, "fade_out": 4.0, "path": ""}]
    d = data if isinstance(data, dict) else {}
    return {"theme": d.get("theme") or "", "key": d.get("key") or "", "bpm": int(d.get("bpm") or 0) or None,
            "cues": cues}


def load_cues(path):
    with open(path, encoding="utf-8") as fh:
        sheet = json.load(fh)
    base = os.path.dirname(os.path.abspath(path))
    cues = sheet["cues"] if isinstance(sheet, dict) else sheet
    for q in cues:
        if not q.get("path"):
            raise ValueError("cue %s has no audio file ('path')" % q.get("id"))
        q["path"] = os.path.normpath(os.path.join(base, q["path"]))
        if not os.path.exists(q["path"]):
            raise ValueError("cue %s: file not found: %s" % (q.get("id"), q["path"]))
        q["start"], q["end"] = float(q["start"]), float(q["end"])
    return cues


def score(edl, cues, sound_wav, work, under_db=8.0, duck_db=10.0):
    """Gain every cue to sit under_db below the production sound, place it, and build the ducking envelope."""
    sound_i = R.loudness(sound_wav)[0]
    for q in cues:
        if "gain_db" not in q:
            ci = R.loudness(q["path"])[0]
            q["gain_db"] = round(((sound_i if sound_i is not None else -20.0) - under_db) -
                                 (ci if ci is not None else -14.0), 2)
    mus = R.music(cues, edl["total"], os.path.join(work, "music.wav"), work)
    duck = os.path.join(work, "duck.wav")
    R.duck_envelope(speech_on_timeline(edl["clips"]), edl["total"], duck, depth_db=duck_db)
    return mus, duck
