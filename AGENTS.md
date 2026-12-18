# dashboard-walkthrough

A Claude Code plugin with one skill that turns a web app into a narrated 1080p MP4, in two modes: a live Playwright recording (`lib/walkthrough.js`) and a stills tour (`stills/`). The README is for people installing it; this file is for agents changing it.

## SKILL.md is the product

`skills/dashboard-walkthrough/SKILL.md` is what other agents read when they make a video, so a change to the engines is unfinished until SKILL.md says it: every new spec key, flag or default goes into the matching mode's section in the same change, and the matching file in `templates/` shows it in use. A lesson learned from a real run goes under that mode's gotchas heading, as the rule plus the symptom that revealed it.

The SKILL.md `description` decides when the skill triggers. Edit it only to add or remove a real use case.

## Releases

A user-visible change bumps `version` in `.claude-plugin/plugin.json` (semver; currently on 1.x), so `claude plugin update` picks it up.

## Dependencies stay self-installing

The live engine installs its own Node packages from `lib/package.json` and downloads Chromium on first use; the stills engine runs in the venv `stills/setup.sh` builds, with the Kokoro-82M voice cached in `~/.cache/kokoro`. A new dependency goes into `lib/package.json` and its lock file, or into `setup.sh`, so a fresh install still needs no manual steps. Narration stays free and keyless: Edge neural voices for live, local Kokoro for stills.

## Checking a change

There is no test suite; a change is checked by rendering:

- **Live engine:** run a scene file with `--rehearse` (verifies every selector, no video), then a real take.
- **Stills engine:** render `examples/parcelry` (its README has the commands), look at single frames before a full build, then watch the full build.
- **README GIF:** `docs/demo.gif` comes from `examples/parcelry/readme.py`; regenerate it when the stills look changes.

## Examples show only the made-up app

Parcelry (`examples/parcelry/app/`) is the one app whose screens live in this repo. Videos made for real clients are described in the README in words only; their screens, captures and recordings stay out of the repo. Generated media (`*.mp4`, shots, audio, work folders) is git-ignored, and stays that way.
