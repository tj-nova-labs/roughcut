"""Where people speak inside each shot.

The edit never cuts into a line of dialogue, so it needs speech spans per shot. They can come from
the shot list ("speech": [[s, e], ...]) or from Silero VAD (pip install "roughcut[vad]").
Results are cached next to the shot list so a re-plan does not run the model again.
"""
import json
import os
import sys

from roughcut import ff

SR = 16000


def _key(path):
    st = os.stat(path)
    return "%s|%d|%d" % (os.path.abspath(path), st.st_size, int(st.st_mtime))


def _pcm(path):
    p = ff.ffmpeg(["-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], 600)
    return p.stdout


def silero_available():
    try:
        import silero_vad  # noqa: F401
        import torch  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _silero(paths):
    import array
    import io

    import silero_vad
    import torch
    from silero_vad import get_speech_timestamps

    # torch.jit.load opens the file through C; non-ASCII install paths fail there, so load from memory.
    jit = os.path.join(os.path.dirname(silero_vad.__file__), "data", "silero_vad.jit")
    with open(jit, "rb") as fh:
        model = torch.jit.load(io.BytesIO(fh.read()), map_location="cpu")
    model.eval()
    out = {}
    for path in paths:
        try:
            a = array.array("h")
            a.frombytes(_pcm(path))
            wav = torch.tensor(a, dtype=torch.float32) / 32768.0
            ts = get_speech_timestamps(wav, model, sampling_rate=SR, threshold=0.5, min_speech_duration_ms=200,
                                       min_silence_duration_ms=200, speech_pad_ms=60, return_seconds=True)
            out[path] = [[round(t["start"], 3), round(t["end"], 3)] for t in ts]
        except Exception as error:  # noqa: BLE001
            print("roughcut: speech detection failed for %s: %s" % (path, error), file=sys.stderr)
            out[path] = []
    return out


def fill(shotlist, engine="auto", cache_path=None):
    """Set shot["speech"] for every shot that does not already have it.
    engine: auto (Silero if installed, else none) | silero | none."""
    todo = [s for s in shotlist["shots"] if s["speech"] is None]
    if not todo:
        return "given"
    if engine == "auto":
        engine = "silero" if silero_available() else "none"
    if engine == "none":
        for s in todo:
            s["speech"] = []
        return "none"
    if engine != "silero":
        raise ValueError("unknown speech engine: %s" % engine)
    if not silero_available():
        raise RuntimeError('Silero VAD is not installed: pip install "roughcut[vad]"')
    cache = {}
    if cache_path and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as fh:
            cache = json.load(fh)
    srcs = {s["i"]: (s["audio"] or s["video"]) for s in todo}
    missing = sorted({p for p in srcs.values() if _key(p) not in cache})
    if missing:
        found = _silero(missing)
        for p, spans in found.items():
            cache[_key(p)] = spans
        if cache_path:
            os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as fh:
                json.dump(cache, fh, ensure_ascii=False, indent=1)
    for s in todo:
        s["speech"] = cache.get(_key(srcs[s["i"]]), [])
    return "silero"
