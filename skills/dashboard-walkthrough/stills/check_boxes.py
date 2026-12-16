"""Draw every recorded box from boxes.json on its 3x shot, to check them by eye before writing the spec.

  stills/.venv/bin/python check_boxes.py SHOTS_DIR [NAME ...]    # writes SHOTS_DIR/check/<name>.png
"""
import json, os, sys
from PIL import Image, ImageDraw

shots = sys.argv[1]
boxes = json.load(open(os.path.join(shots, "boxes.json")))
os.makedirs(os.path.join(shots, "check"), exist_ok=True)
for name in sys.argv[2:] or boxes:
    im = Image.open(os.path.join(shots, name + ".png")).convert("RGB")
    im = im.resize((im.width // 3, im.height // 3), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for key, r in boxes.get(name, {}).items():
        if not r:
            print(name, key, "NOT FOUND"); continue
        x, y, w, h = r
        d.rectangle((x, y, x + w, y + h), outline=(255, 0, 0), width=2); d.text((x + 3, y + 2), key, fill=(255, 0, 0))
    im.save(os.path.join(shots, "check", name + ".png")); print(name, im.size)
