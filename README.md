<p align="center"><img src="docs/header.png" alt="roughcut" width="100%"></p>

<p align="center"><b>Turn a folder of AI-generated shots into a finished cut. roughcut trims every shot's wind-up and drift without cutting into a line, cuts picture and sound separately (J and L cuts), crossfades each shot's own sound, ducks your score under dialogue, masters to -14 LUFS, and checks the result frame by frame. ffmpeg is the only requirement.</b></p>

<p align="center"><a href="https://github.com/tj-nova-labs/roughcut/actions/workflows/ci.yml"><img src="https://github.com/tj-nova-labs/roughcut/actions/workflows/ci.yml/badge.svg" alt="CI"></a></p>

<p align="center"><a href="#quick-start">Quick start</a> · <a href="#your-shots">Your shots</a> · <a href="#what-it-decides">What it decides</a> · <a href="#checks">Checks</a> · <a href="#how-it-compares">Compare</a> · <a href="#faq">FAQ</a> · <a href="README.zh-CN.md">中文</a></p>

## Quick start

```bash
pip install git+https://github.com/tj-nova-labs/roughcut     # Python 3.9+, ffmpeg on PATH
roughcut demo demo                                          # 4 synthetic shots, 2 scenes, a time jump
roughcut make demo/shots.json -o demo/out
```

```text
shot  scene        cut in         picture (src s)   sound (src s)     on film
1     kitchen      start            0.17 - 3.29       0.17 - 3.38       0.00 - 3.12
2     kitchen      same scene       0.17 - 3.71       0.08 - 4.10       3.12 - 6.67   L cut: line runs over the next cut
3     street       new space J      0.33 - 3.88       0.00 - 4.03       6.67 - 10.21
4     street       time jump J      0.67 - 4.42       0.00 - 4.42      10.21 - 13.96
total 13.96 s at 24 fps

  ok    integrated loudness        -14.1 LUFS                         expect -14 +/- 1
  ok    true peak                  -2.0 dBTP                          expect <= -1.0
  ok    black frames               none                               expect none outside the fades
  ok    cuts on the planned frame  3/3 detected, worst 0.0 frames     expect <= 1 frame
QC passed
```

<p align="center"><img src="docs/demo.gif" alt="roughcut make: edit decisions for four shots, then the QC report" width="100%"></p>

`roughcut timeline` draws the same edit. The two sound tracks alternate so you can see every overlap: blue is a shot's sound arriving before its picture (J cut), amber a time jump, green a line that keeps playing over the next shot (L cut).

<p align="center"><img src="docs/timeline.png" alt="Timeline of the demo edit: picture, two sound tracks with fades, dialogue" width="100%"></p>

## Your shots

One JSON file next to your clips. Only `video` is required.

```json
{
  "fps": 24,
  "shots": [
    {"video": "shots/01.mp4", "scene": "kitchen", "note": "Mei pours tea at the window.",
     "dialogue": [{"speaker": "MEI", "line": "You're up early."}]},
    {"video": "shots/02.mp4", "scene": "kitchen"},
    {"video": "shots/03.mp4", "scene": "street", "note": "The next morning, the street is dry.",
     "audio": "shots/03.wav", "speech": [[1.2, 2.9]], "trim": {"vin": 0.5}}
  ]
}
```

| Field | Meaning |
|---|---|
| `scene` | Same scene as the previous shot: soft sound cut. A new scene: the next shot's sound leads in. |
| `note` | The shot description. One that opens with a time phrase ("The next morning", "Years later", "第二天") marks a time jump. |
| `cut` | Override the cut into this shot: `same`, `space` or `time`. |
| `speech` | Seconds where someone speaks. Leave it out and roughcut detects it with Silero VAD (`pip install "roughcut[vad]"`), or plans without it. |
| `audio` | A lossless track from the generator, used instead of the clip's compressed audio. |
| `trim` | Your call wins: `vin` / `vout` for picture, `ain_min` / `aout_max` to keep babble out of the sound. |

Clips from any generator work. Shots with a different size or frame rate are conformed to the first; shots without an audio track get silence.

## What it decides

| Situation | Picture | Sound |
|---|---|---|
| Every shot | 4 frames off the start (wind-up), 8 off the end (drift) | each shot keeps its own production sound, no ambience bed laid over the film |
| A line near either end | never cut into speech, 0.12 s of breath kept | |
| Same scene | hard cut | 2-frame crossfade on each side |
| New space | hard cut | the next shot's sound starts 8 frames early (J cut) |
| Time jump | hard cut | 16 frames early |
| A line ends right at a cut into a new space | picture leaves 0.25 s before the line ends | the line finishes over the next shot (L cut) |
| Every cut | snapped to a whole frame, so lips stay in sync after many cuts | equal-power fades over the overlap |
| The film | 12-frame fade in, 1 s fade out | compressor + dynamic loudnorm to -14 LUFS, true peak under -1.5 dBTP |
| Score (optional) | | sits 8 dB under the production sound and ducks 10 dB around each line: 150 ms down, 200 ms hold, 500 ms back |

Everything lands in `edl.json`. Edit it by hand and run `roughcut render edl.json -o film.mp4`.

**Score.** roughcut does not compose. `roughcut spot edl.json` prints a spotting prompt for any LLM (cues on story beats, at least 0.5 s off every cut, silence before key lines); `roughcut cues edl.json reply.txt -o cues.json` validates the answer. Put an audio file in each cue's `path` and render with `--music cues.json`.

**Color.** `--color-match` moves every shot halfway toward the brightness and contrast of its scene's median shot. Chroma stays: a close-up full of a red sweater is content, not a grading error (`pip install "roughcut[color]"`).

## Checks

| Command | What it measures | Fails when |
|---|---|---|
| `roughcut qc film.mp4 --edl edl.json` | integrated loudness, true peak, max short-term, black frames, every cut against the planned frame, length against the EDL | true peak above -1 dBTP, any black frame outside the fades, a cut more than 1 frame off |
| `roughcut listen shots.json` | transcribes each shot (faster-whisper) and scores how much of the scripted line was said, in order | a line scores under 0.8: the model dropped words, repeated itself or filled silence with babble |
| `roughcut sheet film.mp4 -o sheet.jpg` | 12 evenly spaced frames in one image, for you or a vision model | |

`roughcut rules` prints the director's rule card behind all this: 48 checkable rules for writing, reviewing and planning AI shots, learned from what broke (faces deforming on camera moves, props ghosting across faces, lines that do not fit the shot). [English](roughcut/rules/director_rules.md) · [中文](roughcut/rules/director_rules.zh-CN.md)

## Commands

| | |
|---|---|
| `roughcut demo DIR` | sample project, no AI footage needed (uses `say` / espeak for voices when present) |
| `roughcut make shots.json -o OUT` | plan, render, QC and timeline in one step (`--music`, `--color-match`, `--encoder h264_nvenc`) |
| `roughcut plan shots.json` | edit decisions only, written to `edl.json` |
| `roughcut render edl.json -o film.mp4` | render an EDL |
| `roughcut timeline edl.json -o edit.svg` | draw the edit |
| `roughcut qc` · `listen` · `sheet` · `spot` · `cues` · `rules` | see above |

Optional extras: `roughcut[vad]` (Silero VAD), `roughcut[listen]` (faster-whisper), `roughcut[color]` (numpy), `roughcut[all]`.

## How it compares

| | roughcut | [auto-editor](https://github.com/WyattBlue/auto-editor) | [MoviePy](https://github.com/Zulko/moviepy) | [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) |
|---|---|---|---|---|
| Built for | assembling many short generated shots into one film | cutting silence and dead air out of one long recording | writing your own edits in Python | generating a whole short video from a topic |
| Edit decisions | dialogue-safe trims, J/L cuts by scene and time change, frame-snapped | loudness / motion thresholds | yours to write | stock clips over a voice-over |
| Production sound per shot, crossfaded | yes | | yours to write | |
| Loudness mastering and QC report | -14 LUFS, true peak, black frames, cut accuracy, line check | | | |
| Output you can inspect and edit | `edl.json`, SVG timeline | XML for NLEs | | |

## FAQ

**Does it generate video?** No. Bring clips from any generator; roughcut edits, mixes and checks them.

**Why trim 4 frames in and 8 out?** Generated clips start with a short wind-up and end drifting (motion slows, faces soften). The numbers are where that stopped showing in practice; any shot can override them with `trim`.

**Why -14 LUFS?** Several large streaming platforms normalise playback to about that level, so a film mastered there is not turned down or up behind your back. Change `TARGET_LUFS` in `roughcut/render.py` if your platform uses another target.

**Do I need a GPU?** No. Rendering uses libx264 by default; `--encoder h264_nvenc` or `h264_videotoolbox` if you have one. Silero VAD and faster-whisper run on the CPU.

**Windows?** Yes. CI runs Linux, macOS and Windows.

## Credits

Speech detection uses [Silero VAD](https://github.com/snakers4/silero-vad) and the line check uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (both MIT, optional, not bundled). Rendering is [FFmpeg](https://ffmpeg.org), called as an external program.

## License

MIT.
