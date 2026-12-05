"""Did the model say the line? Transcribe every shot's sound and compare it with the scripted dialogue.

Video models with native audio drop words, repeat a line, or fill silence with babble. A per-shot score
(share of the scripted line heard, in order) catches that before the edit. pip install "roughcut[listen]".
"""
import difflib
import re

_CJK = re.compile(r"[㐀-䶿一-鿿豈-﫿぀-ヿ가-힯]")
_TOKEN = re.compile(r"[㐀-䶿一-鿿豈-﫿぀-ヿ가-힯]|[A-Za-z0-9']+")


def tokens(text):
    """CJK: one token per character. Everything else: lower-cased words. Punctuation is dropped."""
    return [t.lower() for t in _TOKEN.findall(text or "")]


def match_ratio(want, heard):
    """Share of the scripted tokens that were heard, in order (1.0 = every word, nothing out of order)."""
    a, b = tokens(want), tokens(heard)
    if not a:
        return None
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return round(sum(m.size for m in sm.get_matching_blocks()) / float(len(a)), 2)


def available():
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def check(shotlist, model="small", language=None, device="cpu", threshold=0.8):
    if not available():
        raise RuntimeError('faster-whisper is not installed: pip install "roughcut[listen]"')
    from faster_whisper import WhisperModel

    m = WhisperModel(model, device=device, compute_type="int8" if device == "cpu" else "float16")
    report = []
    for s in shotlist["shots"]:
        lines = [d for d in s["dialogue"] if (d.get("line") or "").strip()]
        if not lines:
            continue
        segs, _ = m.transcribe(s["audio"] or s["video"], language=language, beam_size=5, vad_filter=True)
        heard = " ".join(x.text.strip() for x in segs)
        rows = [{"speaker": d.get("speaker", ""), "line": d["line"], "match": match_ratio(d["line"], heard)}
                for d in lines]
        worst = min(r["match"] for r in rows)
        report.append({"shot": s["id"], "heard": heard, "lines": rows, "worst": worst,
                       "status": "pass" if worst >= threshold else "fail"})
    return report
