"""Contact sheet: N evenly spaced frames of a film in one image, for a quick look (by you or a vision model)."""
from roughcut import ff


def contact_sheet(path, out_jpg, n=12, cols=4, width=480):
    dur = ff.probe(path)["duration"]
    if dur <= 0:
        raise ff.FFmpegError("could not read the duration of %s" % path)
    inputs = []
    for k in range(n):
        inputs += ["-ss", "%.3f" % (dur * (k + 0.5) / n), "-i", path]
    layout = "|".join("%s_%s" % ("+".join(["w0"] * (k % cols)) or "0", "+".join(["h0"] * (k // cols)) or "0")
                      for k in range(n))
    graph = "".join("[%d:v]scale=%d:-2,setsar=1[v%d];" % (k, width, k) for k in range(n)) + \
        "".join("[v%d]" % k for k in range(n)) + "xstack=inputs=%d:layout=%s:fill=0x0F172A" % (n, layout)
    ff.ffmpeg(inputs + ["-filter_complex", graph, "-frames:v", "1", "-q:v", "3", out_jpg], 600)
    return out_jpg
