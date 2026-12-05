"""Draw an EDL as an SVG timeline: picture, the two alternating sound tracks with their fades,
dialogue, and score with ducking. Useful for reviewing an edit without opening an NLE."""
from xml.sax.saxutils import escape

from roughcut.edit import speech_on_timeline

BG, PANEL, LINE, TEXT, MUTED, SOFT = "#0F172A", "#1E293B", "#334155", "#F1F5F9", "#94A3B8", "#CBD5E1"
ACCENT, OK, WARN = "#3B82F6", "#22C55E", "#F59E0B"
CUT_COLOR = {"same": MUTED, "space": ACCENT, "time": WARN}
MONO = "JetBrains Mono, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "IBM Plex Sans, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"


def svg(edl, cues=None, width=1280, title=None, legend=True, background=True):
    clips, total = edl["clips"], max(edl["total"], 0.001)
    left, right, top = 132, 28, 64
    track_h, gap = 34, 14
    tracks = ["PICTURE", "SOUND A", "SOUND B", "DIALOGUE"] + (["SCORE"] if cues else [])
    height = top + len(tracks) * (track_h + gap) + (78 if legend else 34)
    sx = (width - left - right) / float(total)

    def x(t):
        return left + max(0.0, min(total, t)) * sx

    def ty(name):
        return top + tracks.index(name) * (track_h + gap)

    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (
        width, height, width, height),
        '<rect width="100%%" height="100%%" rx="12" fill="%s"/>' % BG if background else ""]
    head = title or "roughcut  ·  %d shots  ·  %.1f s  ·  %s fps" % (len(clips), edl["total"], edl["fps"])
    o.append('<text x="%d" y="34" fill="%s" font-family="%s" font-size="15" font-weight="600">%s</text>' % (
        left, TEXT, MONO, escape(head)))
    # ruler
    step = 1 if total <= 20 else 2 if total <= 40 else 5 if total <= 120 else 10
    rb = top + len(tracks) * (track_h + gap) - gap + 18
    t = 0
    while t <= total + 1e-6:
        o.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="1"/>' % (
            x(t), top - 6, x(t), rb - 12, PANEL))
        o.append('<text x="%.1f" y="%d" fill="%s" font-family="%s" font-size="11" text-anchor="middle">%ds</text>' % (
            x(t), rb + 2, MUTED, MONO, t))
        t += step
    for name in tracks:
        y = ty(name)
        o.append('<text x="%d" y="%d" fill="%s" font-family="%s" font-size="11" letter-spacing="1.2">%s</text>' % (
            24, y + track_h / 2 + 4, MUTED, MONO, name))
        o.append('<rect x="%d" y="%d" width="%.1f" height="%d" rx="6" fill="%s"/>' % (
            left, y, width - left - right, track_h, PANEL))
    # picture
    y = ty("PICTURE")
    for c in clips:
        x0, x1 = x(c["t0"]), x(c["t1"])
        o.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="5" fill="%s" stroke="%s"/>' % (
            x0 + 1, y + 1, max(1.0, x1 - x0 - 2), track_h - 2, LINE, "#475569"))
        label = "%s  %s" % (c["id"], c.get("scene") or "")
        if x1 - x0 > 34:
            o.append('<text x="%.1f" y="%d" fill="%s" font-family="%s" font-size="12">%s</text>' % (
                x0 + 8, y + track_h / 2 + 4, TEXT, SANS, escape(label[:max(2, int((x1 - x0 - 12) / 7))])))
    for c in clips[1:]:
        col = CUT_COLOR.get(c["cut_in"], MUTED)
        o.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="2"/>' % (
            x(c["t0"]), y - 5, x(c["t0"]), y + track_h + 5, col))
    # sound A/B with fade ramps; overlap with the neighbour shown in accent
    for k, c in enumerate(clips):
        y = ty("SOUND A" if k % 2 == 0 else "SOUND B")
        a0, a1 = c["P"] + c["ain"], c["P"] + c["aout"]
        f_in = min(c["fin"], (a1 - a0) / 2)
        f_out_start = c["P"] + c["fout_start"]
        yt, yb = y + 5, y + track_h - 5
        pts = [(x(a0), yb), (x(a0 + f_in), yt), (x(f_out_start), yt), (x(a1), yb)]
        o.append('<polygon points="%s" fill="%s" stroke="%s"/>' % (
            " ".join("%.1f,%.1f" % p for p in pts), "#3B4B63", "#64748B"))
        if c["t0"] - a0 > 0.02:      # sound before picture: J (amber when it is a time jump)
            o.append('<rect x="%.1f" y="%d" width="%.1f" height="3" fill="%s"/>' % (
                x(a0), yb + 2, x(c["t0"]) - x(a0), WARN if c["cut_in"] == "time" else ACCENT))
        if a1 - c["t1"] > 0.02 and k + 1 < len(clips):   # sound after picture: L / overlap
            o.append('<rect x="%.1f" y="%d" width="%.1f" height="3" fill="%s"/>' % (
                x(c["t1"]), yb + 2, x(a1) - x(c["t1"]), OK if c.get("l_cut") else ACCENT))
    # dialogue
    y = ty("DIALOGUE")
    for s, e in speech_on_timeline(clips, merge_gap=0.0):
        o.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="3" fill="%s"/>' % (
            x(s), y + 10, max(2.0, x(e) - x(s)), track_h - 20, SOFT))
    # score + ducking
    if cues:
        y = ty("SCORE")
        segs = speech_on_timeline(clips)
        for q in cues:
            s, e = float(q["start"]), float(q["end"])
            fi, fo = float(q.get("fade_in", 2.0)), float(q.get("fade_out", 3.0))
            pts = [(x(s), y + track_h - 5), (x(s + fi), y + 5), (x(e - fo), y + 5), (x(e), y + track_h - 5)]
            o.append('<polygon points="%s" fill="%s" fill-opacity="0.35" stroke="%s"/>' % (
                " ".join("%.1f,%.1f" % p for p in pts), ACCENT, ACCENT))
            for a, b in segs:
                a2, b2 = max(a - 0.15, s), min(b + 0.7, e)
                if b2 > a2:
                    o.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" fill="%s" fill-opacity="0.75"/>' % (
                        x(a2), y + 5, x(b2) - x(a2), track_h - 10, PANEL))
    if not legend:
        o.append("</svg>")
        return "\n".join(o)
    # legend
    ly = height - 26
    items = [(MUTED, "same-scene cut"), (ACCENT, "new space · J cut"), (WARN, "time jump"),
             (OK, "L cut (line runs over the cut)")]
    lx = left
    for col, name in items:
        o.append('<rect x="%d" y="%d" width="14" height="4" rx="2" fill="%s"/>' % (lx, ly - 4, col))
        o.append('<text x="%d" y="%d" fill="%s" font-family="%s" font-size="12">%s</text>' % (
            lx + 20, ly + 1, MUTED, SANS, escape(name)))
        lx += 26 + int(len(name) * 6.9) + 22
    o.append("</svg>")
    return "\n".join(o)
