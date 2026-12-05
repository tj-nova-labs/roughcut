# Contributing

Every number in roughcut (4 frames in, 8 out, 8-frame J lead, -14 LUFS) is where a real problem stopped
showing in real films. To change one, or add a rule:

1. Write the failing case first. `tests/test_edit.py` covers the edit logic without ffmpeg;
   `tests/test_render.py` renders the synthetic demo end to end and checks it with `roughcut qc`.
2. Break your change on purpose and confirm a test fails.
3. Core stays stdlib + ffmpeg, Python 3.9+, Linux / macOS / Windows. Heavy libraries go behind an extra.
4. Output must stay inspectable: anything the planner decides lands in `edl.json`.
5. Keep the demo deterministic (fixed seeds) so the README output matches what users see.

Wanted: OTIO / FCPXML export, per-shot loudness matching before the mix, subtitle burn-in from `dialogue`,
a `--dry-run` that prints the ffmpeg graphs.
