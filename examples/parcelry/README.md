# Parcelry: a stills tour with motion

A made-up shipping app (static HTML in `app/`) and the full tour of it: three motion bursts (typing a search,
a timeline panel sliding in, an assistant reply streaming), the pointer, word captions, the studio frame,
music and effects. `readme.py` is the short cut used for the GIF at the top of the repo README.

From this folder, with `S=../../skills/dashboard-walkthrough` and `stills/setup.sh` run once:

```bash
(cd app && python3 -m http.server 8767 &)
node capture.mjs                                                        # shots/ + boxes.json + bursts, ~25 s
$S/stills/.venv/bin/python $S/stills/narrate.py tour.py audio
$S/stills/.venv/bin/python $S/stills/engine.py build tour.py --hires shots --audio audio --work work --out out --name parcelry-tour
```

About 1 minute of video; the build takes a minute or two.
