"""roughcut - turn a folder of AI-generated shots into a finished cut.

  roughcut demo DIR                         write a 4-shot sample project (no AI footage needed)
  roughcut make shots.json -o OUT           plan + render + QC + timeline in one go
  roughcut plan shots.json [-o edl.json]    edit decisions only (trims, J/L cuts, sound fades)
  roughcut render edl.json -o film.mp4      render an EDL (hand-edit it first if you like)
  roughcut qc film.mp4 [--edl edl.json]     loudness, true peak, black frames, cuts on the planned frame
  roughcut timeline edl.json -o edit.svg    draw the edit
  roughcut sheet film.mp4 -o sheet.jpg      contact sheet of 12 frames
  roughcut listen shots.json                did each shot say its scripted line? (faster-whisper)
  roughcut spot edl.json                    music-spotting prompt for any LLM
  roughcut cues edl.json reply.txt -o cues.json   validate the LLM's spotting answer into a cue sheet
  roughcut rules [--lang zh]                the director's rule card for writing AI shots
"""
import argparse
import json
import os
import sys

from roughcut import __version__

GLYPH = {"pass": "ok  ", "warn": "warn", "fail": "FAIL", "info": "    "}


def _out(text=""):
    sys.stdout.write(text + "\n")


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _save_json(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def _plan(shots_path, speech_engine="auto", size=None):
    from roughcut import edit, shots, speech

    sl = shots.measure(shots.load(shots_path))
    cache = os.path.join(sl["base"], ".roughcut", "speech.json")
    how = speech.fill(sl, speech_engine, cache)
    clips, total = edit.plan(sl["shots"], sl["fps"])
    first = sl["shots"][0]
    w, h = size or (first.get("width"), first.get("height"))
    return edit.to_edl(clips, total, sl["fps"], w, h), how


def _print_edl(edl, how=None):
    _out("%-5s %-12s %-14s %-17s %-17s %s" % ("shot", "scene", "cut in", "picture (src s)", "sound (src s)",
                                                "on film"))
    for c in edl["clips"]:
        kind = {"start": "start", "same": "same scene", "space": "new space J", "time": "time jump J"}[c["cut_in"]]
        _out("%-5s %-12s %-14s %6.2f - %-8.2f %6.2f - %-8.2f %6.2f - %.2f%s" % (
            c["id"], (c["scene"] or "")[:12], kind, c["vin"], c["vout"], c["ain"], c["aout"], c["t0"], c["t1"],
            "   L cut: line runs over the next cut" if c["l_cut"] else ""))
    _out("total %.2f s at %s fps%s" % (edl["total"], edl["fps"], ("  ·  speech: %s" % how) if how else ""))


def _render(edl, out_mp4, work, encoder="libx264", music_path=None, color_match=False):
    from roughcut import color, music, render

    os.makedirs(work, exist_ok=True)
    if color_match:
        color.match(edl, work)
    pic = render.picture(edl, os.path.join(work, "picture.mp4"), work, encoder, luts=color_match)
    snd = render.production_sound(edl, os.path.join(work, "sound.wav"), work)
    if music_path:
        cues = music.load_cues(music_path)
        mus, duck = music.score(edl, cues, snd, work)
        render.master(pic, snd, out_mp4, mus, duck)
    else:
        render.master(pic, snd, out_mp4)
    return out_mp4


def _print_qc(rep):
    for c in rep["checks"]:
        _out("  %s  %-26s %-34s %s" % (GLYPH[c["status"]], c["name"], c["value"],
                                       ("expect " + c["expect"]) if c["expect"] else ""))
    _out("QC %s" % ("passed" if rep["ok"] else "FAILED"))


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(prog="roughcut", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version="roughcut " + __version__)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("demo", help="write a 4-shot sample project")
    p.add_argument("dir")

    for name in ("make", "plan"):
        p = sub.add_parser(name, help="plan + render + QC" if name == "make" else "edit decisions only")
        p.add_argument("shots")
        p.add_argument("-o", "--out", default=None)
        p.add_argument("--speech", default="auto", choices=["auto", "silero", "none"],
                       help="where to get speech spans for shots that do not list them (default: auto)")
        p.add_argument("--size", default=None, help="output size WxH (default: the first shot's)")
        if name == "make":
            p.add_argument("--music", default=None, help="cue sheet JSON with audio files")
            p.add_argument("--color-match", action="store_true", help="match brightness within each scene")
            p.add_argument("--encoder", default="libx264")

    p = sub.add_parser("render", help="render an EDL")
    p.add_argument("edl")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--work", default=None)
    p.add_argument("--music", default=None)
    p.add_argument("--color-match", action="store_true")
    p.add_argument("--encoder", default="libx264")

    p = sub.add_parser("qc", help="check a finished film")
    p.add_argument("film")
    p.add_argument("--edl", default=None)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("timeline", help="draw an EDL as SVG")
    p.add_argument("edl")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--music", default=None)

    p = sub.add_parser("sheet", help="contact sheet")
    p.add_argument("film")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("-n", type=int, default=12)

    p = sub.add_parser("listen", help="compare each shot's speech with its scripted lines")
    p.add_argument("shots")
    p.add_argument("--model", default="small")
    p.add_argument("--language", default=None)
    p.add_argument("--threshold", type=float, default=0.8)

    p = sub.add_parser("spot", help="print a music-spotting prompt")
    p.add_argument("edl")
    p.add_argument("--style", default="")

    p = sub.add_parser("cues", help="turn an LLM spotting answer into a validated cue sheet")
    p.add_argument("edl")
    p.add_argument("reply")
    p.add_argument("-o", "--out", required=True)

    p = sub.add_parser("rules", help="print the director's rule card")
    p.add_argument("--lang", default="en", choices=["en", "zh"])

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 2
    try:
        return _dispatch(a)
    except (ValueError, RuntimeError, OSError) as error:
        sys.stderr.write("roughcut: %s\n" % error)
        return 1


def _size(text):
    if not text:
        return None
    w, _, h = text.lower().partition("x")
    return int(w), int(h)


def _dispatch(a):
    if a.cmd == "demo":
        from roughcut import demo
        r = demo.make(a.dir)
        _out("wrote %d shots to %s (voices: %s)" % (r["shots"], os.path.join(a.dir, "shots.json"), r["voice"]))
        _out("next: roughcut make %s -o %s" % (os.path.join(a.dir, "shots.json"), os.path.join(a.dir, "out")))
        return 0
    if a.cmd == "plan":
        edl, how = _plan(a.shots, a.speech, _size(a.size))
        out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.shots)), "edl.json")
        _save_json(out, edl)
        _print_edl(edl, how)
        _out("wrote %s" % out)
        return 0
    if a.cmd == "make":
        from roughcut import qc, timeline
        out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.shots)), "out")
        os.makedirs(out, exist_ok=True)
        edl, how = _plan(a.shots, a.speech, _size(a.size))
        _save_json(os.path.join(out, "edl.json"), edl)
        _print_edl(edl, how)
        film = os.path.join(out, "film.mp4")
        _render(edl, film, os.path.join(out, "work"), a.encoder, a.music, a.color_match)
        cues = None
        if a.music:
            from roughcut import music
            cues = music.load_cues(a.music)
        with open(os.path.join(out, "timeline.svg"), "w", encoding="utf-8") as fh:
            fh.write(timeline.svg(edl, cues))
        rep = qc.check(film, edl)
        _save_json(os.path.join(out, "qc.json"), rep)
        _out()
        _print_qc(rep)
        _out("film      %s" % film)
        _out("timeline  %s" % os.path.join(out, "timeline.svg"))
        return 0 if rep["ok"] else 1
    if a.cmd == "render":
        edl = _load_json(a.edl)
        work = a.work or os.path.join(os.path.dirname(os.path.abspath(a.out)), "work")
        _render(edl, a.out, work, a.encoder, a.music, a.color_match)
        _out("wrote %s" % a.out)
        return 0
    if a.cmd == "qc":
        from roughcut import qc
        rep = qc.check(a.film, _load_json(a.edl) if a.edl else None)
        if a.json:
            _out(json.dumps(rep, ensure_ascii=False, indent=1))
        else:
            _print_qc(rep)
        return 0 if rep["ok"] else 1
    if a.cmd == "timeline":
        from roughcut import music, timeline
        cues = music.load_cues(a.music) if a.music else None
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(timeline.svg(_load_json(a.edl), cues))
        _out("wrote %s" % a.out)
        return 0
    if a.cmd == "sheet":
        from roughcut import sheet
        sheet.contact_sheet(a.film, a.out, a.n)
        _out("wrote %s" % a.out)
        return 0
    if a.cmd == "listen":
        from roughcut import listen, shots
        rep = listen.check(shots.load(a.shots), a.model, a.language, threshold=a.threshold)
        for r in rep:
            _out("  %s  shot %-4s worst %.2f  heard: %s" % (GLYPH[r["status"]], r["shot"], r["worst"], r["heard"][:70]))
        bad = [r for r in rep if r["status"] == "fail"]
        _out("%d shots with dialogue, %d below %.2f" % (len(rep), len(bad), a.threshold))
        return 1 if bad else 0
    if a.cmd == "spot":
        from roughcut import music
        _out(music.spot_prompt(_load_json(a.edl), a.style))
        return 0
    if a.cmd == "cues":
        from roughcut import music
        with open(a.reply, encoding="utf-8") as fh:
            sheet = music.parse_cues(fh.read(), _load_json(a.edl))
        _save_json(a.out, sheet)
        for q in sheet["cues"]:
            _out("  %s  %7.2f - %-7.2f %s" % (q["id"], q["start"], q["end"], q["mood"]))
        _out("wrote %s  (fill in each cue's 'path' with an audio file, then render --music)" % a.out)
        return 0
    if a.cmd == "rules":
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules")
        name = "director_rules.zh-CN.md" if a.lang == "zh" else "director_rules.md"
        with open(os.path.join(here, name), encoding="utf-8") as fh:
            _out(fh.read().rstrip())
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
