"""End-to-end: synthetic project -> plan -> render -> QC. Needs ffmpeg on PATH (skipped otherwise)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from roughcut import cli, demo, ff, qc, timeline  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not on PATH")
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="roughcut-test-")
        cls.info = demo.make(cls.dir)
        cls.out = os.path.join(cls.dir, "out")
        cls.rc = cli.main(["make", os.path.join(cls.dir, "shots.json"), "-o", cls.out, "--speech", "none"])
        with open(os.path.join(cls.out, "edl.json"), encoding="utf-8") as fh:
            cls.edl = json.load(fh)
        with open(os.path.join(cls.out, "qc.json"), encoding="utf-8") as fh:
            cls.qc = json.load(fh)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_make_passes_qc(self):
        self.assertEqual(self.rc, 0, json.dumps(self.qc, indent=1))
        self.assertTrue(self.qc["ok"])

    def test_film_length_matches_edl(self):
        d = ff.probe(os.path.join(self.out, "film.mp4"))["duration"]
        self.assertAlmostEqual(d, self.edl["total"], delta=2.0 / self.edl["fps"] + 0.05)

    def test_cut_types_in_demo(self):
        kinds = [c["cut_in"] for c in self.edl["clips"]]
        self.assertEqual(kinds, ["start", "same", "space", "time"])

    def test_loudness_and_peak(self):
        checks = {c["name"]: c for c in self.qc["checks"]}
        self.assertEqual(checks["true peak"]["status"], "pass")
        self.assertIn(checks["integrated loudness"]["status"], ("pass", "warn"))

    def test_no_black_frames(self):
        checks = {c["name"]: c for c in self.qc["checks"]}
        self.assertEqual(checks["black frames"]["status"], "pass")

    def test_cuts_land_on_the_planned_frame(self):
        rows = qc.cut_accuracy(os.path.join(self.out, "film.mp4"), self.edl)
        seen = [r for r in rows if r["offset_frames"] is not None]
        self.assertTrue(seen, rows)
        for r in seen:
            self.assertLessEqual(abs(r["offset_frames"]), 1.0, r)

    def test_timeline_svg(self):
        s = timeline.svg(self.edl)
        self.assertTrue(s.startswith("<svg") and s.rstrip().endswith("</svg>"))
        self.assertIn("PICTURE", s)

    def test_sheet(self):
        out = os.path.join(self.dir, "sheet.jpg")
        self.assertEqual(cli.main(["sheet", os.path.join(self.out, "film.mp4"), "-o", out]), 0)
        self.assertGreater(os.path.getsize(out), 1000)

    def test_rules(self):
        self.assertEqual(cli.main(["rules"]), 0)
        self.assertEqual(cli.main(["rules", "--lang", "zh"]), 0)

    def test_score_with_ducking(self):
        """A tone 'score' under the whole film: render with --music, QC still passes, and the score
        is quieter while someone speaks than in the silent stretch of shot 3."""
        tone = os.path.join(self.dir, "score.wav")
        ff.ffmpeg(["-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=20", "-af", "volume=0.3", tone])
        cues = os.path.join(self.dir, "cues.json")
        with open(cues, "w", encoding="utf-8") as fh:
            json.dump({"cues": [{"id": "M1", "start": 0.5, "end": self.edl["total"], "fade_in": 1.0,
                                 "fade_out": 2.0, "path": "score.wav"}]}, fh)
        out = os.path.join(self.dir, "scored.mp4")
        work = os.path.join(self.dir, "work_scored")
        self.assertEqual(cli.main(["render", os.path.join(self.out, "edl.json"), "-o", out, "--work", work,
                                   "--music", cues]), 0)
        self.assertTrue(qc.check(out, self.edl)["ok"])
        import wave
        with wave.open(os.path.join(work, "duck.wav")) as w:
            rate = w.getframerate()
            raw = w.readframes(w.getnframes())
        gain = [int.from_bytes(raw[k:k + 2], "little", signed=True) / 32767.0 for k in range(0, len(raw), 2)]
        speech_t = self.edl["clips"][0]["P"] + self.edl["clips"][0]["speech"][0][0] + 0.3
        quiet_t = (self.edl["clips"][2]["t0"] + self.edl["clips"][2]["t1"]) / 2
        self.assertLess(gain[int(speech_t * rate)], 0.4)
        self.assertGreater(gain[int(quiet_t * rate)], 0.99)

    def test_silent_shot_and_spot(self):
        """A generator that returns picture only must not break the sound graph."""
        silent = os.path.join(self.dir, "shots", "silent.mp4")
        ff.ffmpeg(["-f", "lavfi", "-i", "gradients=s=1280x720:c0=0x0f766e:c1=0x042f2e:rate=24:duration=3",
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", silent])
        with open(os.path.join(self.dir, "shots.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        data["shots"].insert(2, {"id": "2b", "video": "shots/silent.mp4", "scene": "stairs", "speech": []})
        sp = os.path.join(self.dir, "shots_silent.json")
        with open(sp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        out = os.path.join(self.dir, "out_silent")
        self.assertEqual(cli.main(["make", sp, "-o", out, "--speech", "none"]), 0)
        self.assertEqual(cli.main(["spot", os.path.join(out, "edl.json")]), 0)


if __name__ == "__main__":
    unittest.main()
