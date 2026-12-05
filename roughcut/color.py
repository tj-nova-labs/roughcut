"""Match brightness and contrast across shots of the same scene (one .cube LUT per shot).

Shots generated from the same references are already close; correcting fully looks fake. So every shot
moves halfway toward the scene's reference shot (the one with median brightness), lightness only:
a close-up full of red sweater and a wide shot full of green neon differ in content, not in grade,
and matching chroma would push the sweater toward green. pip install "roughcut[color]".
"""
import json
import os

from roughcut import ff

N = 33
STRENGTH = 0.5
LIM_L = 5.0
LIM_SD = (0.92, 1.08)
W, H = 216, 120


def available():
    try:
        import numpy  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _frames(np, path, t_in, t_out, k=6):
    out = []
    for t in np.linspace(t_in + 0.2, max(t_in + 0.3, t_out - 0.2), k):
        p = ff.ffmpeg(["-v", "error", "-ss", "%.3f" % t, "-i", path, "-frames:v", "1", "-vf", "scale=%d:%d" % (W, H),
                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], 120, check=False)
        if len(p.stdout) == W * H * 3:
            out.append(np.frombuffer(p.stdout, np.uint8).reshape(-1, 3))
    return np.concatenate(out).astype(np.float64) / 255.0 if out else None


def _srgb_to_lab(np, rgb):
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)


def _lab_to_srgb(np, lab):
    fy = (lab[:, 0] + 16) / 116
    fx, fz = fy + lab[:, 1] / 500, fy - lab[:, 2] / 200
    f = np.stack([fx, fy, fz], 1)
    xyz = np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27)) * np.array([0.95047, 1.0, 1.08883])
    m = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560],
                  [0.0556434, -0.2040259, 1.0572252]])
    c = np.clip(xyz @ m.T, 0, 1)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def _write_cube(np, path, mu_s, sd_s, mu_r, sd_r):
    ratio = np.clip(sd_r / np.maximum(sd_s, 1e-6), *LIM_SD)
    ratio[1:] = 1.0
    shift = np.clip(mu_r - mu_s, [-LIM_L, 0.0, 0.0], [LIM_L, 0.0, 0.0])
    g = np.linspace(0, 1, N)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")        # .cube order: red fastest, blue slowest
    rgb = np.stack([r.ravel(), gg.ravel(), b.ravel()], 1)
    lab = _srgb_to_lab(np, rgb)
    moved = (lab - mu_s) * ratio + mu_s + shift
    out = _lab_to_srgb(np, lab + STRENGTH * (moved - lab))
    with open(path, "w", encoding="ascii") as fh:
        fh.write('TITLE "roughcut match"\nLUT_3D_SIZE %d\n' % N)
        for row in out:
            fh.write("%.6f %.6f %.6f\n" % tuple(row))
    return ratio.tolist(), shift.tolist()


def match(edl, work):
    """Writes work/luts/<i>.cube for every non-reference shot and returns a per-shot report."""
    if not available():
        raise RuntimeError('numpy is not installed: pip install "roughcut[color]"')
    import numpy as np

    os.makedirs(os.path.join(work, "luts"), exist_ok=True)
    stats = {}
    for c in edl["clips"]:
        px = _frames(np, c["video"], c["vin"], c["vout"])
        if px is not None:
            lab = _srgb_to_lab(np, px)
            stats[c["i"]] = (c.get("scene") or "", lab.mean(0), lab.std(0), c["id"])
    report = {}
    for scene in sorted({v[0] for v in stats.values()}):
        group = {i: v for i, v in stats.items() if v[0] == scene}
        order = sorted(group, key=lambda i: group[i][1][0])
        ref = order[len(order) // 2]
        for i, (_, mu, sd, sid) in group.items():
            if i == ref:
                report[sid] = {"scene": scene, "reference": True, "L": round(float(mu[0]), 1)}
                continue
            ratio, shift = _write_cube(np, os.path.join(work, "luts", "%d.cube" % i), mu, sd,
                                       group[ref][1], group[ref][2])
            report[sid] = {"scene": scene, "reference_shot": group[ref][3], "L": round(float(mu[0]), 1),
                           "shift_L": round(shift[0], 2), "contrast_ratio": round(ratio[0], 3)}
    with open(os.path.join(work, "color_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    return report
