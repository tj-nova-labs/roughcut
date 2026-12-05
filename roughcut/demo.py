"""Generate a small synthetic project (4 shots, 2 scenes, a time jump) so every command can be tried
without any AI footage. Voices use the system text-to-speech when there is one (macOS `say`,
espeak-ng / espeak on Linux); otherwise each line is a soft tone. Speech spans are written into
shots.json, so no detector is needed."""
import json
import os
import shutil
import subprocess
import tempfile

from roughcut import ff

W, H, FPS, SR = 1280, 720, 24, 48000

SHOTS = [
    {"scene": "kitchen", "note": "Mei pours tea at the window.", "colors": ("0x8a6442", "0x3b2a1e"),
     "noise": "pink", "amp": 0.020, "speaker": "MEI", "line": "You're up early.", "at": 1.0, "pad": 1.6},
    {"scene": "kitchen", "note": "Jun at the table, rain on the glass.", "colors": ("0xb08d57", "0x4a3826"),
     "noise": "pink", "amp": 0.020, "speaker": "JUN", "line": "Couldn't sleep. The rain kept going all night.",
     "at": 0.7, "pad": 0.45},
    {"scene": "street", "note": "Wide: the street in the rain, nobody out.", "colors": ("0x2b4f7d", "0x1b2a3f"),
     "noise": "brown", "amp": 0.060, "speaker": None, "line": None, "at": 0, "pad": 4.2},
    {"scene": "street", "note": "The next morning, the street is dry.", "colors": ("0xcbd5e1", "0x64748b"),
     "noise": "white", "amp": 0.006, "speaker": "MEI", "line": "Told you it would stop.", "at": 1.2, "pad": 1.8},
]


def _tts(text, out_wav, work):
    """Returns True if a spoken line was written to out_wav."""
    if shutil.which("say"):
        aiff = os.path.join(work, "tts.aiff")
        if subprocess.run(["say", "-o", aiff, text], capture_output=True).returncode == 0:
            ff.ffmpeg(["-i", aiff, "-ar", str(SR), "-ac", "1", out_wav])
            return True
    for exe in ("espeak-ng", "espeak"):
        if shutil.which(exe):
            if subprocess.run([exe, "-w", out_wav, text], capture_output=True).returncode == 0:
                return True
    return False


def _tone(seconds, out_wav):
    ff.ffmpeg(["-f", "lavfi", "-i", "sine=frequency=220:sample_rate=%d:duration=%.3f" % (SR, seconds),
               "-af", "volume=0.25,tremolo=f=5:d=0.6,afade=t=in:d=0.05,afade=t=out:st=%.3f:d=0.08" % (
                   max(0.0, seconds - 0.08)), out_wav])


def make(out_dir):
    os.makedirs(os.path.join(out_dir, "shots"), exist_ok=True)
    work = tempfile.mkdtemp(prefix="roughcut-demo-")
    voice = None
    shots = []
    try:
        for n, s in enumerate(SHOTS, 1):
            line_wav, span = None, None
            if s["line"]:
                line_wav = os.path.join(work, "line%d.wav" % n)
                if _tts(s["line"], line_wav, work):
                    voice = voice or "tts"
                else:
                    _tone(0.32 * len(s["line"].split()) + 0.4, line_wav)
                    voice = "tone"
                spoken = ff.probe(line_wav)["duration"]
                span = [round(s["at"], 3), round(s["at"] + spoken, 3)]
                dur = s["at"] + spoken + s["pad"]
            else:
                dur = s["pad"]
            c0, c1 = s["colors"]
            video = os.path.join(out_dir, "shots", "%02d.mp4" % n)
            x0, y0, x1, y1 = [(0, 0, W, H), (W, 0, 0, H), (0, H, W, 0), (W, H, 0, 0)][(n - 1) % 4]
            src = ["-f", "lavfi", "-i", "gradients=s=%dx%d:c0=%s:c1=%s:x0=%d:y0=%d:x1=%d:y1=%d:seed=%d:speed=0.015:"
                   "rate=%d:duration=%.3f" % (W, H, c0, c1, x0, y0, x1, y1, n, FPS, dur)]
            amb = ["-f", "lavfi", "-i", "anoisesrc=color=%s:amplitude=%.3f:sample_rate=%d:seed=%d:duration=%.3f" % (
                s["noise"], s["amp"], SR, 100 + n, dur)]
            if line_wav:
                graph = "[2:a]aresample=%d,adelay=%d:all=1[l];[1:a][l]amix=inputs=2:normalize=0:duration=first[a]" % (
                    SR, int(s["at"] * 1000))
                ff.ffmpeg(src + amb + ["-i", line_wav, "-filter_complex", graph, "-map", "0:v", "-map", "[a]",
                                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac",
                                       "-b:a", "192k", "-ac", "2", "-shortest", video])
            else:
                ff.ffmpeg(src + amb + ["-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                                       "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-shortest", video])
            shot = {"id": str(n), "video": "shots/%02d.mp4" % n, "scene": s["scene"], "note": s["note"],
                    "dialogue": [{"speaker": s["speaker"], "line": s["line"]}] if s["line"] else [],
                    "speech": [span] if span else []}
            shots.append(shot)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(os.path.join(out_dir, "shots.json"), "w", encoding="utf-8") as fh:
        json.dump({"fps": FPS, "shots": shots}, fh, ensure_ascii=False, indent=2)
    return {"dir": out_dir, "shots": len(shots), "voice": voice or "none"}
