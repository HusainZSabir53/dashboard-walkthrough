# dashboard-walkthrough

A Claude Code skill that makes **narrated walkthrough videos of web apps**: 1080p MP4 with voiceover and captions, in two modes.

- **Live recording.** You write a scene list (what to show, what to say); the engine drives the running app in a browser with a soft cursor, highlight rings, identity and section chips and a phone-view segment, then muxes neural-TTS narration.
- **Stills tour.** You capture the real screens as 3x screenshots (read-only, safe on a shared site) or render design boards, then write a spec of chapters and segments. The engine zooms and pans across the stills, spotlights the elements you name, adds tags, captions and chapter cards, and narrates with a local Kokoro voice. Optional extras: motion bursts (typing, panels sliding in, replies streaming, captured frame by frame so they stay sharp), a pointer that glides to each spotlight, word-by-word captions, a studio window frame, motion blur on camera moves, a quiet music bed with soft sound effects, and a cover thumbnail built into the mp4.

![A stills tour of a demo shipping app: late orders on the dashboard, a search typed letter by letter, an order timeline sliding in, and an assistant reply streaming, with a pointer and captions](docs/demo.gif)

*A 25-second stills tour of [a small demo app](examples/parcelry), made with this skill with every extra on (GIF, no sound; the mp4 has the voiceover, music and effects).*

## Install

As a plugin (recommended):

```bash
claude plugin marketplace add HusainZSabir53/dashboard-walkthrough
claude plugin install dashboard-walkthrough
```

Or drop the skill folder into a project directly:

```bash
git clone https://github.com/HusainZSabir53/dashboard-walkthrough /tmp/dw
cp -r /tmp/dw/skills/dashboard-walkthrough .claude/skills/
```

Live recording needs nothing else: the engine installs its own Node dependencies
and downloads Chromium on first use. Requires Node 18+. TTS uses the free Microsoft Edge
neural voices (network needed at synthesis time, no key).

The stills tour also needs Python 3.10+ and one setup run, which makes a venv (Pillow, numpy,
kokoro-onnx) and downloads the Kokoro-82M model (~340 MB) to `~/.cache/kokoro`:

```bash
skills/dashboard-walkthrough/stills/setup.sh
```

## Use

In Claude Code: *"make a walkthrough video of this dashboard"* or *"make an explainer video of this feature from the screens"*. The skill triggers on walkthrough / demo video / product tour / screen recording / feature explainer / handover video, and picks the mode.

Or drive it directly. Live recording:

```bash
node walkthrough/<app>.cjs --rehearse   # dry run: verifies every selector, no video, no TTS
node walkthrough/<app>.cjs              # synthesise narration, record, mux, encode
```

Stills tour (`S` is the skill folder):

```bash
node walkthrough/capture.mjs                                                    # 3x shots + boxes.json
$S/stills/.venv/bin/python $S/stills/narrate.py walkthrough/spec.py walkthrough/audio
$S/stills/.venv/bin/python $S/stills/engine.py frames walkthrough/spec.py 12 40 --hires walkthrough/shots --audio walkthrough/audio --work walkthrough/work
$S/stills/.venv/bin/python $S/stills/engine.py build  walkthrough/spec.py --hires walkthrough/shots --audio walkthrough/audio --work walkthrough/work --out out --name tour
```

`build` writes `tour.mp4`, `tour-share.mp4` (about 2.5x smaller, for chat and email), `tour-cover.png` and `tour-cover.jpg` (the thumbnail, also inside both mp4s) and `tour-script.md` (every line with its start time).

See [SKILL.md](skills/dashboard-walkthrough/SKILL.md) for both processes, the house styles, the scene and spec formats, and the gotchas learned the hard way. Starters: [scenes.example.js](skills/dashboard-walkthrough/templates/scenes.example.js), [capture.example.mjs](skills/dashboard-walkthrough/templates/capture.example.mjs), [spec.example.py](skills/dashboard-walkthrough/templates/spec.example.py).

## Examples

### Live recording: the first video it produced

A handover walkthrough of a government economic-intelligence dashboard (React/Vite front end, FastAPI + ClickHouse back end), recorded against live data on a local stack.

- **5 min 35 s**, 1920×1080, **29 scenes, one take, zero failures**
- Arc: sign-in → real-time invoice KPIs and top movers → sector and regional canvas → period/currency controls → macro baseline and indicator charts → scenario simulator (presets, manual shock inputs, impact tabs) → policy advisor with its 130-scheme incentive register → the built-in briefing assistant → appendix → profile → phone view → sign-out
- The **chatbot segment is a live round-trip**: the script opens the assistant, types a question, sends it, and holds until the streamed reply carries real figures, then narrates the sourced answer. The question was chosen so the backend answers it from a data tool rather than free-form prose — the take never depends on what an LLM might say.
- Narration: `en-GB-RyanNeural` at −6 %, roughly 10 s per scene. Each scene holds for exactly the length of its own line, so audio and picture stay aligned with no post-editing.

Everything that run taught is folded into [SKILL.md](skills/dashboard-walkthrough/SKILL.md): init scripts fire before `document.documentElement` exists, a shared TTS socket dies partway through a long script, `:has-text()` is not CSS, and phone view renders top-left rather than centred.

### Stills tours: feature explainers

Three explainers for an enterprise SaaS feature, each between 3½ and 4 minutes, built with the same engine and the same look:

- **Two design walkthroughs** of a feature not built yet: 19 design boards each, rendered from their HTML at 3x, 43 and 48 segments in 6 to 7 chapters.
- **One tour of the shipped feature on a shared pilot site**: 12 real screens (employee and admin views, side panels, dialogs) captured read-only, 44 segments in 7 chapters, 3 min 42 s. An admin and two employee test accounts; every write request from the page was blocked, and the one thing the script changed (the admin's active organisation) was put back in a `finally`.
- Each line was re-voiced and re-rendered several times after review without touching the captures: narration is cached per line, and a full re-render takes a few minutes.

What those builds taught is in the "Stills tour" half of [SKILL.md](skills/dashboard-walkthrough/SKILL.md): grow the window past inner scroll panes before the shot, measure boxes in the same state as the shot, keep a plain band for the chapter label, look at stills before the full render, and leave disclaimers out of the video.

## Layout

```
.claude-plugin/plugin.json          plugin manifest
.claude-plugin/marketplace.json     lets this repo serve as its own marketplace
skills/dashboard-walkthrough/
  SKILL.md                          both modes: process, house style, gotchas
  lib/walkthrough.js                live engine: overlay, driver, TTS, mux, self-bootstrap
  lib/package.json                  playwright · msedge-tts · ffmpeg-static · ffprobe-static
  stills/capture.mjs                3x read-only screen capture + element boxes
  stills/check_boxes.py             draws the boxes on the shots to check them
  stills/narrate.py                 Kokoro-82M narration, one cached WAV per line
  stills/engine.py                  zoom/pan, spotlight, tags, captions, cards, encode
  stills/setup.sh                   venv + Kokoro model, once
  stills/fonts/                     Inter (SIL Open Font License)
  templates/scenes.example.js       starter scenes (live)
  templates/capture.example.mjs     starter capture (stills)
  templates/spec.example.py         starter spec (stills)
examples/parcelry/                  demo app + capture, full tour and README cut, with motion
```

Working on the skill itself with a coding agent? Start with [AGENTS.md](AGENTS.md).

MIT — see [LICENSE](LICENSE). Inter is under the SIL Open Font License ([stills/fonts/OFL.txt](skills/dashboard-walkthrough/stills/fonts/OFL.txt)).
