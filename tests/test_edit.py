import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from roughcut import edit, listen, music  # noqa: E402
from roughcut.render import duck_envelope  # noqa: E402

FPS = 24


def shot(i, dur, scene, speech=None, note="", cut="auto", trim=None):
    return {"i": i, "id": str(i + 1), "dur": dur, "scene": scene, "note": note, "cut": cut,
            "speech": speech or [], "trim": trim or {}, "dialogue": []}


def on_frame(t):
    return abs(t * FPS - round(t * FPS)) < 1e-6


class PlanTests(unittest.TestCase):
    def test_trims_wind_up_and_drift_without_speech(self):
        clips, total = edit.plan([shot(0, 4.0, "a")], FPS)
        c = clips[0]
        self.assertAlmostEqual(c["vin"], 4 / 24)
        self.assertAlmostEqual(c["vout"], 4.0 - 8 / 24)
        self.assertAlmostEqual(total, c["vout"] - c["vin"])

    def test_never_cuts_into_a_line(self):
        clips, _ = edit.plan([shot(0, 4.0, "a", speech=[[0.05, 3.95]])], FPS)
        c = clips[0]
        self.assertLessEqual(c["vin"], 0.05)
        self.assertGreaterEqual(c["vout"], 3.95)

    def test_picture_points_snap_to_whole_frames(self):
        clips, _ = edit.plan([shot(0, 3.1234, "a", speech=[[0.517, 2.2]]), shot(1, 2.987, "a"),
                              shot(2, 3.333, "b", speech=[[0.9, 2.5]])], FPS)
        for c in clips:
            self.assertTrue(on_frame(c["vin"]), c["vin"])
            self.assertTrue(on_frame(c["vout"]), c["vout"])
            self.assertTrue(on_frame(c["t0"]) and on_frame(c["t1"]))

    def test_cut_types(self):
        a, b = shot(0, 4, "kitchen"), shot(1, 4, "kitchen")
        self.assertEqual(edit.cut_type(a, b), "same")
        self.assertEqual(edit.cut_type(a, shot(1, 4, "street")), "space")
        self.assertEqual(edit.cut_type(a, shot(1, 4, "kitchen", note="The next morning, ...")), "time")
        self.assertEqual(edit.cut_type(a, shot(1, 4, "kitchen", note="第二天，楼道里")), "time")
        self.assertEqual(edit.cut_type(a, shot(1, 4, "street", cut="same")), "same")

    def test_j_cut_sound_leads_picture_into_a_new_space(self):
        clips, _ = edit.plan([shot(0, 4, "a"), shot(1, 4, "b")], FPS)
        b = clips[1]
        lead = (b["t0"] - (b["P"] + b["ain"]))
        self.assertAlmostEqual(lead, 8 / 24, places=4)
        self.assertEqual(b["cut_in"], "space")

    def test_time_jump_leads_further(self):
        clips, _ = edit.plan([shot(0, 4, "a"), shot(1, 4, "a", note="Years later, ...")], FPS)
        b = clips[1]
        self.assertAlmostEqual(b["t0"] - (b["P"] + b["ain"]), 16 / 24, places=4)

    def test_l_cut_when_a_line_ends_at_a_cut_into_a_new_space(self):
        clips, _ = edit.plan([shot(0, 4.0, "a", speech=[[0.7, 3.62]]), shot(1, 4, "b")], FPS)
        a, b = clips
        self.assertTrue(a["l_cut"])
        self.assertLess(a["vout"], 3.62)                       # picture leaves before the line ends
        self.assertGreaterEqual(a["aout"], 3.62)               # sound keeps the whole line
        self.assertGreater(a["P"] + a["aout"], b["t0"])        # and runs over the next picture

    def test_film_fades(self):
        clips, _ = edit.plan([shot(0, 4, "a"), shot(1, 4, "a")], FPS)
        self.assertAlmostEqual(clips[0]["fin"], 12 / 24)
        self.assertAlmostEqual(clips[-1]["aout"], clips[-1]["vout"])
        self.assertAlmostEqual(clips[-1]["fout"], 1.0)

    def test_sound_fades_cover_the_overlap(self):
        clips, _ = edit.plan([shot(0, 4, "a"), shot(1, 4, "b"), shot(2, 4, "b")], FPS)
        for a, b in zip(clips, clips[1:]):
            a_end = a["P"] + a["aout"]
            b_start = b["P"] + b["ain"]
            self.assertGreaterEqual(a_end, b_start - 1e-6)      # no hole in the sound
            self.assertGreater(b["fin"], 0)

    def test_director_override(self):
        clips, _ = edit.plan([shot(0, 6, "a", speech=[[0.4, 1.4], [3.0, 5.0]],
                                   trim={"vin": 2.5, "ain_min": 2.8})], FPS)
        c = clips[0]
        self.assertAlmostEqual(c["vin"], 2.5)
        self.assertGreaterEqual(c["ain"], 2.8 - 1e-9)

    def test_too_short_shot_is_an_error(self):
        with self.assertRaises(ValueError):
            edit.plan([shot(0, 0.3, "a")], FPS)

    def test_edl_round_trips_as_json(self):
        clips, total = edit.plan([shot(0, 4, "a", speech=[[1, 2]]), shot(1, 4, "b")], FPS)
        edl = edit.to_edl(clips, total, FPS, 1280, 720)
        back = json.loads(json.dumps(edl))
        self.assertEqual(back["roughcut_edl"], 1)
        self.assertEqual(len(back["clips"]), 2)

    def test_speech_on_timeline_merges_short_pauses(self):
        clips, _ = edit.plan([shot(0, 4, "a", speech=[[1.0, 1.5], [1.9, 2.4]])], FPS)
        segs = edit.speech_on_timeline(clips)
        self.assertEqual(len(segs), 1)


class MusicTests(unittest.TestCase):
    def edl(self):
        clips, total = edit.plan([shot(i, 10, "a" if i < 3 else "b") for i in range(6)], FPS)
        return edit.to_edl(clips, total, FPS)

    def test_cues_keep_off_cuts(self):
        e = self.edl()
        cut = e["clips"][2]["t0"]
        reply = 'Sure: {"theme": "piano", "key": "C major", "bpm": 70, "cues": [{"id": "M1", "start": %.2f, "end": %.2f, "mood": "x"}]}' % (cut + 0.1, cut + 20)
        sheet = music.parse_cues(reply, e)
        self.assertEqual(len(sheet["cues"]), 1)
        self.assertGreaterEqual(abs(sheet["cues"][0]["start"] - cut), 0.5)

    def test_short_cues_dropped_and_fallback(self):
        e = self.edl()
        sheet = music.parse_cues('{"cues": [{"start": 1, "end": 5}]}', e)
        self.assertEqual(sheet["cues"][0]["why"], "fallback")

    def test_garbage_reply_falls_back(self):
        self.assertEqual(len(music.parse_cues("no json here {", self.edl())["cues"]), 1)

    def test_spot_prompt_lists_cuts(self):
        p = music.spot_prompt(self.edl())
        self.assertIn("Cuts (seconds):", p)
        self.assertIn("shot 1", p)


class DuckTests(unittest.TestCase):
    def test_envelope_dips_under_speech(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            g = duck_envelope([[2.0, 3.0]], 6.0, os.path.join(d, "duck.wav"), depth_db=10, rate=100)
        low = 10 ** (-10 / 20.0)
        self.assertAlmostEqual(g[0], 1.0)
        self.assertAlmostEqual(g[250], low, places=3)          # during the line
        self.assertAlmostEqual(g[int(3.15 * 100)], low, places=3)   # 200 ms hold after
        self.assertAlmostEqual(g[500], 1.0)                   # recovered


class ListenTests(unittest.TestCase):
    def test_tokens(self):
        self.assertEqual(listen.tokens("你好，世界!"), ["你", "好", "世", "界"])
        self.assertEqual(listen.tokens("You're up EARLY."), ["you're", "up", "early"])

    def test_match_ratio(self):
        self.assertEqual(listen.match_ratio("You're up early.", "you're up early"), 1.0)
        self.assertEqual(listen.match_ratio("You're up early.", "you're early"), 0.67)
        self.assertEqual(listen.match_ratio("今天下雨", "今天下雨了"), 1.0)
        self.assertIsNone(listen.match_ratio("...", "x"))


if __name__ == "__main__":
    unittest.main()
