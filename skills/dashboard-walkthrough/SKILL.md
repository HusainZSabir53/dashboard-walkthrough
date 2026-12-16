---
name: dashboard-walkthrough
description: Make a narrated walkthrough video of a web app or dashboard (1080p MP4 with voiceover and captions). Two modes - a live screen recording driven by a scene list, or a stills tour that zooms, pans and spotlights 3x screenshots or design boards with chapter cards. Use when the user asks for a walkthrough, demo video, product tour, screen recording, feature explainer or handover video of a web app, or a video made from screenshots or design boards.
---

# Dashboard Walkthrough Video

Produces a **1920x1080 30fps MP4 with spoken narration**: a section-by-section tour of a
web app. Two modes:

| Mode | What you get | Use when |
| --- | --- | --- |
| **Live recording** (`lib/walkthrough.js`) | The real app recorded in a browser: cursor, clicks, typing, live data, phone view | The app runs locally and the motion itself matters (a live chat reply, a form filling in) |
| **Stills tour** (`stills/`) | 3x screenshots with smooth zoom and pan, spotlighted elements, tags, captions, chapter and title cards | A feature explainer for stakeholders; screens on a shared or production site you must not change; designs not built yet (render the board HTML); you want crisp, re-cuttable results |

The stills tour is the default for product and feature explainers: every frame is sharp,
nothing can fail mid-take, and changing one line of narration re-renders in minutes.

# Live recording

You write a **scene list**. The engine handles cursor, chips, TTS, timing and encoding.

## House style (derived from the reference demo)

| Element | Spec |
| --- | --- |
| Canvas | 1920x1080, 30fps, H.264 + AAC |
| Cursor | Soft grey translucent dot, glides to targets, shrinks on click |
| Highlight | Blue focus ring on whatever the cursor lands on |
| Bottom-left chip | Fixed identity — `App Name · Role` — never changes |
| Bottom-right chip | Current section, changes per scene, acts as the caption |
| Narration | One spoken line per scene; the scene holds until the line finishes |
| Arc | Entry → each section in nav order → phone view → exit |

The bottom-right chip is the caption track. If a viewer mutes the video, those chips
alone should still explain the tour.

## Process

Four phases. Do not skip to recording.

### 1. Discover

The app must be **running** first. Confirm the URL responds and that its data
source is up (API, DB, whatever it reads) — a walkthrough of empty states is worthless.

Then dump what is actually on each page, per route:

```js
await page.evaluate(() => [...document.querySelectorAll('nav a, button, [role="tab"], h1, h2')]
  .filter(el => el.offsetParent).map(el => el.tagName + ' :: ' + el.textContent.trim().slice(0, 45)));
```

Record the real nav labels, tab names, and headings. Never guess selectors.
Prefer `getByRole` / `:has-text()` over CSS chains that break on re-render.

### 2. Write scenes

A scene is data. `say` is the narration, `chip` is the caption, `do` drives the page:

```js
{
  chip: 'Overview',
  say: 'The overview opens on headline metrics for the selected period.',
  goto: '/',
  do: async (w) => { await w.pan('[data-testid="kpi-card"]', 4); },
}
```

Scene fields: `chip`, `say`, `goto`, `phone` (true/false), `pause` (extra seconds), `do`.

Driver (`w`) methods: `goto` `chip` `move` `click` `type` `pan` `scroll` `phone` `wait` `page`.

**Narration rules**
- One idea per scene, 12-30 spoken words. Longer lines make the scene drag.
- Say what the viewer is *looking at* and why it matters — not what you are clicking.
  Good: "Top movers ranks sectors by quarter-on-quarter change."
  Bad: "Now I click on the top movers tab."
- Spell out abbreviations the voice would mangle: `QoQ` → "quarter on quarter".
- Numbers read better as words when approximate: "about four thousand".

**Pacing** is automatic: a scene stays on screen for the length of its own narration.
To linger after the voice stops, add `pause: 2`.

### 3. Rehearse

```bash
node walkthrough/<app>.js --rehearse
```

No video, no TTS, no network cost — it runs every scene and reports each selector that
did not resolve. **Fix every warning before recording.** Silent selector failures are the
main way these recordings come out broken.

Exit code is non-zero if any scene threw.

### 4. Record

```bash
node walkthrough/<app>.js
```

Synthesises narration, records, then muxes each clip at the offset its scene actually
started — so audio stays aligned even when a step ran long. Prints the final duration.

## Runner template

```js
const { runWalkthrough } = require(require('path').join(__dirname,
  '../../.claude/skills/dashboard-walkthrough/skills/dashboard-walkthrough/lib/walkthrough.js'));

runWalkthrough({
  baseUrl: 'http://localhost:8080',
  out: 'walkthrough.mp4',
  identity: 'My Dashboard · Analyst',
  voice: 'en-US-AriaNeural',   // en-GB-RyanNeural, en-US-GuyNeural, en-IN-NeerjaNeural
  rate: '-8%',                 // slower than default reads as more deliberate
  scenes: require('./scenes.js'),
}).catch((e) => { console.error(e); process.exit(1); });
```

See `templates/scenes.example.js` for a full scene list.

## First run

Nothing to install by hand. The engine carries its own Playwright, ffmpeg and TTS; on the
first `runWalkthrough` call it runs `npm install` and fetches Chromium itself (a minute or
two, once). To do it ahead of time instead:

```bash
cd <skill>/lib && npm install && npx playwright install chromium
```

## Gotchas

- **`"type": "module"` projects**: name your runner and scenes `.cjs`, not `.js`, or Node
  rejects `require`. Most Vite apps set this.
- **`:has-text()` is a Playwright selector, not CSS** — putting it in `addStyleTag` silently
  invalidates the whole rule. Hide things by text with `page.evaluate`, not a stylesheet.
- **Prefer in-app nav clicks over `goto`** after the first load. In an SPA a click keeps the
  overlays and any injected styles alive; `goto` reloads and white-flashes.
- **Overlays vanish on hard navigation** — the engine re-injects via `addInitScript`, but if
  the app does a full page reload mid-scene, call `w.chip(...)` again after it.
- **Skip buttons that call an LLM** ("Interpret", "Ask for a recommendation") — they are slow
  and can fail mid-take. Narrate that the feature exists and move the cursor to it instead.
- **Phone view is top-left, not centred.** Playwright anchors the page at the top-left of the
  fixed video canvas and pads the rest grey; it scales down only when the viewport is *larger*
  than the canvas, and it never centres. So `phone: true` gives a narrow strip in the corner
  against a grey field, with the chips cramped inside that strip. Verified across 430x932,
  480x1080 and 760x1700. Either accept that look, drop the phone scene, or post-process:
  split the phone window out, `crop` the used region, `scale` and `pad` it centred, then
  concat. Do not promise a centred phone shot without doing that last step.
- **`pan()` skips anything below the fold** — `scroll()` first, then pan.
- **TTS needs network** (Microsoft Edge voice endpoint). It is free and keyless, but offline
  runs will fail at the synthesis step, before the browser opens.
- **Long videos**: ~12 minutes encodes in a couple of minutes at `preset medium`. Budget for it.
- Keep the raw `.walkthrough/audio/` clips if you plan to re-cut; the `raw/` webm is deleted
  after a successful mux.

# Stills tour

Four steps: **capture** the screens, **spec** the tour, **narrate**, **build**.
One-time setup (venv with Pillow, numpy and kokoro-onnx, plus the ~340 MB Kokoro model in `~/.cache/kokoro`):

```bash
S=<this skill's folder>        # e.g. ~/.claude/plugins/cache/.../skills/dashboard-walkthrough
$S/stills/setup.sh
```

## House style

| Element | Spec |
| --- | --- |
| Arc | Title card, "what it is" card, "why it matters" card with 3 to 4 items, then numbered chapters (a chapter card, then 3 to 8 screen segments), then a closing "in short" card |
| Camera | Zooms to fit the `focus` rectangle (max 2.1x) and glides between segments on the same screen; a new screen cross-fades through white with a small push-in |
| Spotlight | Blue rounded outline around each `hl` rectangle, the rest dimmed; `tag` is a 2 to 4 word blue callout beside the first one, placed automatically above or below, left or right, wherever it covers the least (inside the screen, off the other highlights, over the plainest pixels) |
| Chapter label | The chapter's `label`, top left, on a plain band (`LABEL_BAND = 84`) so screens never sit under it |
| Captions | Sentence by sentence, bottom centre, timed to the measured audio. `WORD_CAPTIONS = True`: words brighten from grey to white as they are spoken |
| Pointer | `CURSOR = True`: a dark arrow pointer glides to each spotlight and the spotlight appears as it lands; its tip sits inside the lower-right corner so it never covers a label. `"click": rect` points at that rect instead, turns into a pointing hand as it lands and adds a click pulse (use it for buttons and links); `"click": False` hides it for one segment |
| Studio frame | `FRAME = True`: the screen sits in a rounded window with a slim title bar (the chapter label goes there) on a soft gradient, the page fills the window like a browser, and captions get their own strip below it instead of covering the screen. Ignores `LABEL_BAND` |
| Sound | `MUSIC = "bed"`: a quiet built-in music bed (made in code, free to use) about 13 dB under the voice, dipping further while it speaks; or a path to your own royalty-free track. `SFX = True`: a soft whoosh on each new screen and a light click on `"click"` segments |
| Motion | `"burst": True` on a segment plays a burst captured with `cap.burst()` (typing, a panel sliding in, a reply streaming) inside the same camera, pointer and captions. Two or three per tour is what makes it feel like a working product. `BLUR = True` adds motion blur to fast camera moves |
| Cover | Every build also writes `<name>-cover.png` (1920x1080) and `<name>-cover.jpg` (1280x720, under YouTube's 2 MB) and puts the cover in both mp4s, so Finder, Drive and chat apps show it. Title and subtitle on the left (from the first card), a framed close-up of one screen with its highlight and the hand on the right. `COVER = {"board", "focus", "hl", "title", "sub", "eyebrow"}` picks it (default: the first segment with a highlight); `COVER = False` skips it; `engine.py cover SPEC ...` makes only the cover |
| Voice | Kokoro-82M `af_heart` at 1.05, local and free. 9 to 14 words per screen segment (12 words is about 4.5 s) |
| Output | `<name>.mp4` (H.264 crf 17), `<name>-share.mp4` (crf 24, about 2.5x smaller, for chat and email) and `<name>-script.md` (every line with its start time). No WebM: nobody used it |

No disclaimers on screen or in the voice ("planned design", "not built yet", "example numbers").
They weaken the story; put caveats in the message that sends the video, not in the video.

## 1. Capture

`stills/capture.mjs` opens the app at 1440 wide with `deviceScaleFactor: 3`, so zooms stay sharp.
Copy `templates/capture.example.mjs` to `walkthrough/capture.mjs`, point its import at `$S/stills/capture.mjs`,
sign in, and for each screen:

```js
await cap.fit(); await cap.shot("orders");                  // grows the window until nothing scrolls, then a 3x PNG
await cap.rec("orders", {                                   // boxes for the spec, into shots/boxes.json
  filters: () => cap.sbox('[data-testid="order-filters"]'),
  late:    () => cap.tbox("Late", 2, { exact: true }),      // smallest element with that text, then 2 parents up
});
```

- **Read-only by default.** Every request that is not GET/HEAD/OPTIONS is aborted unless its path ends with
  an `allow` entry (the sign-in call). This is what makes it safe to shoot a shared pilot or production site.
  If the script changes anything itself (the active org, a setting), put it back in a `finally`.
- **Measure in the same state as the shot.** Boxes are CSS px of the shot; take them before you resize,
  scroll or open anything.
- `fit()` also grows past inner scroll panes (a scrolling `<main>` in a fixed shell), which `fullPage`
  screenshots miss. For a side panel or dialog, set the window back to 1440x900 first, open it, then shoot.
- `shot()` blurs focus and parks the mouse, so no focus ring or hover state lands in the still.
- **Motion**: `cap.burst(name, async (b) => ...)` takes a burst of 3x frames, one per small step, so playback
  is smooth however slow the screenshots are. It writes `shots/<name>/` and `shots/<name>.png` (the last frame,
  for still segments after it).
  - `await b.type(page.locator("#search"), "Jun")` types one letter per frame; `await b.hold(0.6)` holds.
  - `await b.animate(() => page.click("#open-timeline"))` steps the CSS transitions the click starts (Web Animations API).
  - `await b.run(4000)` advances timers, for text that streams in with `setInterval`. It needs
    `await page.clock.install()` before the page loads.
  - Then a segment `{"kind": "board", "board": "search", "burst": True, ...}` plays it. Playback starts at
    `play_at` (default: just after the pointer lands), and the segment grows to fit the burst.
  - Text that streams in is small in a wide shot: `"zoom_to": rect, "zoom_at": 1.6` glides the camera toward
    that rect (the reply's final box) from `zoom_at` seconds into the burst until it ends, and the next segment
    on the same page carries on from there.
  - The still before a burst is usually the same page: give the burst segment `"cont": True` so the camera
    glides on instead of dipping through white (both shots must be the same size).
- Design boards not built yet: point `page.goto` at each board's `file://` HTML and shoot it the same way.
- Check every box by eye before writing the spec:
  `$S/stills/.venv/bin/python $S/stills/check_boxes.py walkthrough/shots` draws them on `shots/check/*.png`.

## 2. Spec

A spec is plain Python (`templates/spec.example.py`): `NAME`, `TITLE`, optional `LABEL_BAND`, `VOICE`,
`SPEED`, `CURSOR`, `WORD_CAPTIONS`, `FRAME`, `MUSIC`, `SFX`, `BLUR`, and `SEGS`, played in order. For a polished tour,
turn all of them on (see the template); every one is off by default. Rects are `(x, y, w, h)` in shot pixels; load `boxes.json` and use them directly.

```python
{"kind": "card", "eyebrow": "WHY IT MATTERS", "title": "...", "sub": "...", "items": ["..."], "numbered": True, "big": True, "say": "..."}
{"kind": "chapter", "num": 1, "of": 5, "title": "Switch it on", "sub": "...", "label": "top-left label", "say": "First, ..."}
{"kind": "board", "board": "orders", "focus": "full" | (x, y, w, h), "hl": [rect, ...], "tag": "Late orders", "say": "...", "click": rect | False, "burst": True, "play_at": 1.2, "cont": True, "zoom_to": rect, "zoom_at": 1.6, "label": "..."}
```

- `focus` is where the camera goes; `hl` is what lights up. Keep `hl` inside `focus`.
- Timing is automatic: narration starts 0.45 s in, the camera move takes 1.1 s, the spotlight fades in at 0.75 s,
  and a screen segment lasts at least 3.9 s and never less than its narration plus 0.75 s.
- Narration says what the viewer is looking at and why it matters, in the product's own words for things
  ("Suggested by AI", not "the AI chip"). Chapter lines are short: "Second, choosing who gets it."

## 3. Narrate

```bash
$S/stills/.venv/bin/python $S/stills/narrate.py walkthrough/spec.py walkthrough/audio
```

One WAV per line, cached by text: re-running only speaks the lines you changed.

## 4. Build

```bash
E="$S/stills/.venv/bin/python $S/stills/engine.py"
$E frames walkthrough/spec.py 12 40 95 --hires walkthrough/shots --audio walkthrough/audio --work walkthrough/work   # stills first
$E build  walkthrough/spec.py --hires walkthrough/shots --audio walkthrough/audio --work walkthrough/work --out out --name orders-tour
```

**Look at stills before the full render.** `frames` writes `work/frame_<t>.png` in seconds; check one per
chapter (tag placement, a heading cut by the band, a spotlight on the wrong row). Times for each segment are in
`work/timeline.json` (`start`, `dur`); the spotlight is visible from `start + 0.75`.
The build renders in parallel worker processes (5 s chunks), then muxes. A 4-minute tour takes a few minutes.

## Stills gotchas

- **A heading cut in half under the label band** means the focus top sits just below it. Grow the focus
  upward to include the heading (keep the `hl` inside), or drop `LABEL_BAND` to 0.
- **Two builds at once need separate `--work` folders.** Never `pkill -f engine.py`; you may kill the other one.
- Short screens (a dialog, one card) zoom up to 2.1x; a 1440-wide screen at `focus: "full"` shows at about 1.3x.
  Pick a focus about the size of what you talk about, not the whole page.
- Boxes from `tbox` land on the smallest matching element. Use `up` to reach the card or row, `exact` to avoid
  prefix matches, `sel` to limit the search (`'[role="dialog"] *'`).
- Pages that set CSS `zoom` on `<html>` or `<body>`: the helpers multiply it back in, so boxes still match the shot.
