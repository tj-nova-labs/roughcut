"""Render an EDL: picture track, production-sound track, optional score, loudness-mastered film."""
import math
import os
import re
import wave

from roughcut import ff

SR = 48000
TARGET_LUFS = -14.0
TARGET_TP = -1.5     # AAC overshoots true peak by about 0.1 dB; keep 0.5 dB of margin


def _write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def _encoder_args(encoder):
    if encoder == "libx264":
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", "16", "-b:v", "0",
                "-spatial-aq", "1", "-temporal-aq", "1", "-pix_fmt", "yuv420p"]
    if encoder == "h264_videotoolbox":
        return ["-c:v", "h264_videotoolbox", "-b:v", "16M", "-pix_fmt", "yuv420p"]
    return ["-c:v", encoder, "-pix_fmt", "yuv420p"]


def picture(edl, out_mp4, work, encoder="libx264", luts=False):
    """Trim every shot to [vin, vout] on whole frames, optional per-shot LUT, butt-join (hard cuts),
    12-frame fade in, 1 s fade out. Shots with another size or frame rate are conformed to the first."""
    fps, clips = edl["fps"], edl["clips"]
    w, h = edl.get("width"), edl.get("height")
    inputs, parts = [], []
    for n, c in enumerate(clips):
        inputs += ["-i", c["video"]]
        chain = "[%d:v]fps=%s,trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS" % (
            n, fps, int(round(c["vin"] * fps)), int(round(c["vout"] * fps)))
        if w and h:
            chain += ",scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1" % (
                w, h, w, h)
        chain += ",format=yuv420p"
        if luts and os.path.exists(os.path.join(work, "luts", "%d.cube" % c["i"])):
            # relative path + cwd=work: a Windows drive colon would need escaping inside the filter string
            chain += ",lut3d=file=luts/%d.cube:interp=tetrahedral" % c["i"]
        parts.append(chain + "[v%d]" % n)
    total = sum(c["vout"] - c["vin"] for c in clips)
    fade_in = 12.0 / fps
    graph = ";".join(parts) + ";" + "".join("[v%d]" % n for n in range(len(clips))) + \
        "concat=n=%d:v=1:a=0,fade=t=in:d=%.4f,fade=t=out:st=%.4f:d=%.4f[vout]" % (
            len(clips), fade_in, max(0.0, total - 1.0), min(1.0, total))
    _write(os.path.join(work, "picture.fc"), graph)
    ff.ffmpeg(inputs + ff.filter_script_args("picture.fc") + ["-map", "[vout]", "-r", str(fps)] +
              _encoder_args(encoder) + ["-an", os.path.abspath(out_mp4)], cwd=work)
    return out_mp4


def production_sound(edl, out_wav, work):
    """Dialogue + each shot's own production sound, each shot's sound taken over [ain, aout] with
    equal-power fades and placed on the timeline. Nothing is stripped, no single ambience bed is laid."""
    clips, total = edl["clips"], edl["total"]
    inputs, parts = [], []
    for n, c in enumerate(clips):
        if c.get("audio"):
            inputs += ["-i", c["audio"]]
        elif c.get("has_audio", True):
            inputs += ["-i", c["video"]]
        else:  # silent generator output: a silent track keeps the graph uniform
            inputs += ["-f", "lavfi", "-t", "%.4f" % c["dur"], "-i", "anullsrc=r=%d:cl=stereo" % SR]
        start_ms = int(round((c["P"] + c["ain"]) * 1000))
        dur = c["aout"] - c["ain"]
        fin = min(c["fin"], dur / 2)
        fout_st = max(0.0, c["fout_start"] - c["ain"])
        fout = max(0.001, min(c["fout"], dur - fout_st))
        parts.append(
            "[%d:a]atrim=start=%.6f:end=%.6f,asetpts=PTS-STARTPTS,aresample=%d,"
            "aformat=sample_fmts=fltp:channel_layouts=stereo,afade=t=in:d=%.4f:curve=qsin,"
            "afade=t=out:st=%.4f:d=%.4f:curve=qsin,adelay=%d:all=1[a%d]" % (
                n, c["ain"], c["aout"], SR, max(0.001, fin), fout_st, fout, max(0, start_ms), n))
    graph = ";".join(parts) + ";" + "".join("[a%d]" % n for n in range(len(clips))) + \
        "amix=inputs=%d:normalize=0:duration=longest:dropout_transition=0,apad,atrim=end=%.4f[aout]" % (
            len(clips), total)
    _write(os.path.join(work, "sound.fc"), graph)
    ff.ffmpeg(inputs + ff.filter_script_args("sound.fc") + ["-map", "[aout]", "-c:a", "pcm_s24le",
                                                             "-ar", str(SR), os.path.abspath(out_wav)], cwd=work)
    return out_wav


def loudness(path):
    """(integrated LUFS, true peak dBTP, max short-term LUFS)."""
    p = ff.ffmpeg(["-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"], 1800, check=False)
    err = p.stderr.decode("utf-8", "replace")
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
    st = [float(x) for x in re.findall(r"\bS:\s*(-?[\d.]+)", err)]
    st = [x for x in st if x > -70]
    return (float(i[-1]) if i else None), (float(tp[-1]) if tp else None), (max(st) if st else None)


def music(cues, total, out_wav, work):
    """Place every cue on the timeline with its own fades. cues: [{path, start, end, fade_in, fade_out, gain_db}]"""
    inputs, parts = [], []
    for n, q in enumerate(cues):
        inputs += ["-i", q["path"]]
        dur = q["end"] - q["start"]
        parts.append(
            "[%d:a]atrim=end=%.4f,asetpts=PTS-STARTPTS,aresample=%d,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            "volume=%.2fdB,afade=t=in:d=%.3f:curve=qsin,afade=t=out:st=%.3f:d=%.3f:curve=qsin,adelay=%d:all=1[m%d]" % (
                n, dur, SR, q.get("gain_db", 0.0), q.get("fade_in", 2.0), max(0.0, dur - q.get("fade_out", 3.0)),
                q.get("fade_out", 3.0), int(round(q["start"] * 1000)), n))
    graph = ";".join(parts) + ";" + "".join("[m%d]" % n for n in range(len(cues))) + \
        "amix=inputs=%d:normalize=0:duration=longest,apad,atrim=end=%.4f[mout]" % (len(cues), total)
    _write(os.path.join(work, "music.fc"), graph)
    ff.ffmpeg(inputs + ff.filter_script_args("music.fc") + ["-map", "[mout]", "-c:a", "pcm_s24le",
                                                             "-ar", str(SR), os.path.abspath(out_wav)], cwd=work)
    return out_wav


def duck_envelope(segs, total, out_wav, depth_db=10.0, rate=1000):
    """Gain curve for the score: down over 150 ms before a line, hold 200 ms after it, back up over 500 ms."""
    n = int(math.ceil(total * rate)) + 1
    low = 10 ** (-depth_db / 20.0)
    g = [1.0] * n
    for s, e in segs:
        a0, a1, r1 = s - 0.15, e + 0.20, e + 0.70
        for k in range(max(0, int(a0 * rate)), min(n, int(r1 * rate) + 1)):
            t = k / float(rate)
            if t < s:
                v = 1.0 - (1.0 - low) * (t - a0) / 0.15
            elif t <= a1:
                v = low
            else:
                v = low + (1.0 - low) * (t - a1) / 0.5
            g[k] = min(g[k], max(low, min(1.0, v)))
    with wave.open(out_wav, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(b"".join(int(v * 32767).to_bytes(2, "little", signed=True) for v in g))
    return g


def master(picture_mp4, sound_wav, out_mp4, music_wav=None, duck_wav=None):
    """Light compression + dynamic loudnorm (with its true-peak limiter) to -14 LUFS, then mux with picture.
    Linear loudnorm under-shoots on material with sharp peaks (chimes, footsteps); gain + alimiter does not
    catch inter-sample peaks. A 2:1 compressor at -24 dB in front of dynamic loudnorm does both."""
    extra = ["-i", music_wav, "-i", duck_wav] if music_wav else []
    norm = ("acompressor=threshold=-24dB:ratio=2:attack=20:release=250:makeup=2,"
            "loudnorm=I=%.1f:TP=%.1f:LRA=11" % (TARGET_LUFS, TARGET_TP - 0.5))
    if music_wav:  # inputs: 0 picture, 1 production sound, 2 score, 3 duck envelope
        graph = ("[3:a]aresample=%d,aformat=channel_layouts=stereo[d];[2:a][d]amultiply[md];"
                 "[1:a][md]amix=inputs=2:normalize=0:duration=first[mix]" % SR)
    else:
        graph = "[1:a]anull[mix]"
    ff.ffmpeg(["-i", picture_mp4, "-i", sound_wav] + extra + [
        "-filter_complex", graph + ";[mix]" + norm + ",aresample=%d[o]" % SR,
        "-map", "0:v", "-map", "[o]", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-shortest",
        "-movflags", "+faststart", out_mp4])
    return out_mp4
