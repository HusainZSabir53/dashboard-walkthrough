"""Stills-tour engine: zoom/pan over 3x screenshots, spotlight highlights, tags, captions, cards, encode.

Needs Pillow + numpy (setup.sh makes the venv) and ffmpeg. See SKILL.md, "Stills tour".

  python engine.py build SPEC.py --hires SHOTS --audio AUDIO --work WORK --out OUT --name tour
  python engine.py frames SPEC.py 12.5 40 --hires ... --audio ... --work WORK   # PNG stills at those seconds

A spec file is plain Python with SEGS (list of dicts). Narration wavs come from narrate.py.
"""
import sys, os, json, math, re, shutil, subprocess, wave, argparse, importlib.util
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
HERE = os.path.dirname(os.path.abspath(__file__))
_static = os.path.join(HERE, "..", "lib", "node_modules", "ffmpeg-static", "ffmpeg")
FFMPEG = shutil.which("ffmpeg") or (_static if os.path.exists(_static) else "ffmpeg")
FONT = os.path.join(HERE, "fonts", "Inter-var.ttf")
HI = 3  # screenshots are taken at 3x (deviceScaleFactor 3)
BLUE, INK, MUTED, BG = (37, 99, 235), (15, 23, 42), (100, 116, 139), (230, 234, 241)
LEAD, TAIL = 0.45, 0.3           # silence before/after each narration clip
MOVE = 1.1                      # camera move time
HL_IN, HL_FADE = 0.75, 0.35     # highlight appears this long after the segment starts
XFADE = 0.5
MIN_DUR = {"board": 3.9, "card": 3.0, "chapter": 2.4}
# Safe area on screen for the focus rectangle (keeps it clear of the corner pills and the captions).
SX0, SX1, SY0, SY1 = 60, 1860, 112, 905
SAFE_W, SAFE_H, SAFE_CY, SMAX = 1720, 740, (112 + 905) / 2, 2.1
BAND = 0  # spec LABEL_BAND: a plain top band (px) for the chapter label, so screens never sit under it (off by default)


# ---------- helpers ----------
_fc = {}
def font(size, wght=400):
    k = (size, wght)
    if k not in _fc:
        f = ImageFont.truetype(FONT, size)
        f.set_variation_by_axes([min(32, max(14, size)), wght])
        _fc[k] = f
    return _fc[k]

def ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * u * (u * (u * 6 - 15) + 10)

def load_spec(path):
    s = importlib.util.spec_from_file_location("spec", path)
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def text_w(txt, f):
    return f.getlength(txt)

def wrap(txt, f, maxw):
    lines, cur = [], ""
    for word in txt.split():
        t = (cur + " " + word).strip()
        if text_w(t, f) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = word
    if cur: lines.append(cur)
    return lines

def pill(canvas, x, y, txt, size, fg, bg, alpha=1.0, wght=600, padx=18, pady=9, radius=None, border=None):
    """Anti-aliased rounded label (drawn at 2x then reduced). Returns (w, h)."""
    f2 = font(size * 2, wght)
    tw = int(text_w(txt, f2)); asc, desc = f2.getmetrics()
    w2, h2 = tw + padx * 4, asc + desc + pady * 4
    patch = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
    d = ImageDraw.Draw(patch)
    r = h2 // 2 if radius is None else radius * 2
    d.rounded_rectangle((0, 0, w2 - 1, h2 - 1), r, fill=bg + (255,), outline=(border + (255,)) if border else None, width=2 if border else 0)
    d.text((padx * 2, pady * 2), txt, font=f2, fill=fg + (255,))
    patch = patch.resize((w2 // 2, h2 // 2), Image.LANCZOS)
    if alpha < 1:
        a = patch.getchannel("A").point(lambda v: int(v * alpha)); patch.putalpha(a)
    canvas.paste(patch, (int(x), int(y)), patch)
    return w2 // 2, h2 // 2


# ---------- timeline ----------
def split_sentences(txt):
    return [s for s in re.split(r"(?<=[.!?])\s+", txt.strip()) if s]

def board_size(hires, name, cache={}):
    if name not in cache:
        with Image.open(os.path.join(hires, name + ".png")) as im:
            cache[name] = (im.width / HI, im.height / HI)
    return cache[name]

FRAMED = False  # spec FRAME: no corner label or caption over the screen, so the page may fill the whole window

def solve_pose(focus, bw, bh):
    if FRAMED:
        return solve_pose_framed(focus, bw, bh)
    if focus == "full":
        top = max(72, BAND + 8)
        s = min(1840 / bw, (952 - top) / bh)
        return [s, bw / 2 - W / 2 / s, bh / 2 - (top + bh * s / 2) / s]
    fx, fy, fw, fh = focus
    s = min(SAFE_W / fw, SAFE_H / fh, SMAX)
    ox = fx + fw / 2 - W / 2 / s
    oy = fy + fh / 2 - SAFE_CY / s
    ox = min(max(ox, 0), bw - W / s) if bw * s >= W else (bw - W / s) / 2
    oy = min(max(oy, 0), bh - H / s) if bh * s >= H else (bh - H / s) / 2
    ox = max(min(ox, fx - SX0 / s), fx + fw - SX1 / s)
    oy = max(min(oy, fy - SY0 / s), fy + fh - SY1 / s)
    return [s, ox, oy]

def speech_bounds(path, thr=0.02):
    """First and last moment (s) the voice is audible in a narration wav."""
    with wave.open(path) as w:
        x = np.abs(np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768); sr = w.getframerate()
    on = np.nonzero(x > thr)[0]
    return (on[0] / sr, on[-1] / sr) if len(on) else (0.0, len(x) / sr)

def word_times(text, t0, t1):
    """Spread the words of a line over [t0, t1] by length, with pauses after commas and full stops."""
    toks = text.split()
    wts = [len(re.sub(r"\W", "", w)) + 2.5 + (2.5 if w.endswith(",") else 4.5 if re.search(r"[.?!:]$", w) and k < len(toks) - 1 else 0)
           for k, w in enumerate(toks)]
    out, c, tot = [], t0, sum(wts)
    for w, wt in zip(toks, wts):
        d = (t1 - t0) * wt / tot; out.append([c, c + d * 0.9, w]); c += d
    return out

def point_at(r):
    """Where the pointer tip lands: inside the lower-right corner, so the arrow never covers the label."""
    return [r[0] + r[2] - min(14, r[2] * 0.2), r[1] + r[3] - min(8, r[3] * 0.25)]

def solve_pose_framed(focus, bw, bh):
    """Like a browser window: never narrower than the page, never past its edges."""
    fx, fy, fw, fh = (0, 0, bw, min(bh, bw * H / W)) if focus == "full" else focus
    s = max(min((W - 120) / fw, (H - 100) / fh, SMAX), W / bw)
    ox = min(max(fx + fw / 2 - W / 2 / s, 0), bw - W / s)
    oy = min(max(fy + fh / 2 - H / 2 / s, 0), max(0, bh - H / s))
    return [s, ox, oy]

TAG_SPOTS = ("al", "ar", "bl", "br")   # above-left, above-right, below-left, below-right of the first highlight
_gray = {}
def board_gray(hires, name):
    if name not in _gray:
        with Image.open(os.path.join(hires, name + ".png")) as im:
            _gray[name] = np.asarray(im.convert("L").resize((im.width // HI, im.height // HI), Image.BILINEAR), np.float32)
    return _gray[name]

def tag_box(spot, scr, tw, th):
    a, b, c, d = scr
    x = min(max(24, a + 6 if spot[1] == "l" else c - 6 - tw), W - 24 - tw)
    return x, (b - th - 6 if spot[0] == "a" else d + 8)

def place_tag(seg, d, hires, frame):
    """The spot where the tag covers the least: inside the screen, off the other highlights, over the plainest pixels."""
    s, ox, oy = d["pose"]; pad = 10
    scr = [((x - ox) * s - pad, (y - oy) * s - pad, (x + w - ox) * s + pad, (y + h - oy) * s + pad) for x, y, w, h in seg["hl"]]
    tw, th = int(text_w(seg["tag"], font(30, 700))) + 36, 52
    top, bottom = (8, H - 8) if frame else (max(64, BAND + 4), 905)
    g = board_gray(hires, seg["board"]); best = None
    for k, spot in enumerate(TAG_SPOTS):
        x, y = tag_box(spot, scr[0], tw, th)
        if y < top or y + th > bottom: continue
        score = k * 2.0
        if any(x < c and x + tw > a and y < dd and y + th > b for a, b, c, dd in scr[1:]): score += 1000
        bx0, by0 = int(max(0, ox + x / s)), int(max(0, oy + y / s))
        patch = g[by0:int(oy + (y + th) / s), bx0:int(ox + (x + tw) / s)]
        score += float(patch.std()) if patch.size else 0
        if best is None or score < best[0]: best = (score, spot)
    return best[1] if best else "al"

def build_timeline(spec, hires, audio):
    global BAND, FRAMED
    FRAMED = getattr(spec, "FRAME", False)
    BAND = 0 if getattr(spec, "FRAME", False) else getattr(spec, "LABEL_BAND", 0)   # framed: the label goes in the title bar
    durs = json.load(open(os.path.join(audio, "durations.json")))
    segs, t, label, prev = [], 0.0, "", None
    for i, seg in enumerate(spec.SEGS):
        sid = "%03d" % i
        d = dict(seg); d["i"] = i
        kind = seg["kind"]
        if kind == "chapter":
            label = seg.get("label", seg["title"])
        a = durs.get(sid)
        ad = a["dur"] if a else 0.0
        d["start"] = t
        d["audio"] = a["file"] if a else None
        d["audio_start"] = t + LEAD
        d["audio_dur"] = ad
        d["dur"] = max(MIN_DUR[kind], LEAD + ad + TAIL)
        if kind == "board" and seg.get("burst"):
            # motion: frames from cap.burst(), played from play_at; the still <board>.png is its last frame
            fj = json.load(open(os.path.join(hires, seg["board"], "frames.json")))
            d["frames"] = [[f["t"], seg["board"] + "/" + f["file"][:-4]] for f in fj["frames"]]
            d["play_at"] = seg.get("play_at", (CUR_AT + 0.3) if getattr(spec, "CURSOR", False) and (seg.get("click") or seg.get("hl")) else 0.6)
            d["dur"] = max(d["dur"], d["play_at"] + fj.get("length", d["frames"][-1][0]) + 0.9)
            if seg.get("zoom_to"):   # glide toward this rect while the burst plays (e.g. a reply as it streams in)
                d["pose2"] = solve_pose(seg["zoom_to"], *board_size(hires, seg["board"]))
                d["z0"] = d["play_at"] + seg.get("zoom_at", 0.0)
                d["z1"] = d["play_at"] + fj.get("length", d["frames"][-1][0])
        d["label"] = seg.get("label", label) if kind == "board" else ""   # a segment may set its own label
        if kind == "board":
            bw, bh = board_size(hires, seg["board"])
            d["pose"] = solve_pose(seg.get("focus", "full"), bw, bh)
            # same screen continues (camera glides, no dip to white); "cont": True also joins a new state of the same page
            d["cont"] = bool(prev and prev["kind"] == "board" and (prev["board"] == seg["board"] or seg.get("cont")))
            d["prev_pose"] = prev.get("pose2", prev["pose"]) if d["cont"] else None
            d["bsize"] = [bw, bh]
            if seg.get("tag") and seg.get("hl"):
                d["tag_at"] = place_tag(seg, d, hires, getattr(spec, "FRAME", False))
            # cursor: glides to "click" (a rect, with a click pulse) or else to the first highlight
            tgt = seg.get("click") or (seg["hl"][0] if seg.get("hl") else None)
            d["cur_to"] = point_at(tgt) if getattr(spec, "CURSOR", False) and tgt and seg.get("click") is not False else None
            d["cur_click"] = bool(seg.get("click"))
            d["cur_from"] = prev["cur_to"] if d["cont"] and prev.get("cur_to") else None
        # captions, split by sentence proportional to length
        caps = []
        if seg.get("say"):
            ss = split_sentences(seg["say"]); tot = sum(len(x) for x in ss); c = d["audio_start"]
            for x in ss:
                dd = ad * len(x) / tot
                caps.append([c, c + dd, x]); c += dd
        d["caps"] = caps
        if seg.get("say") and getattr(spec, "WORD_CAPTIONS", False):
            on, off = speech_bounds(os.path.join(audio, a["file"]))
            d["words"] = word_times(seg["say"], d["audio_start"] + on, d["audio_start"] + off)
        segs.append(d); t += d["dur"]; prev = d
    return {"segs": segs, "total": t + 0.6, "hires": hires, "name": spec.NAME, "band": BAND,
            "word_caps": getattr(spec, "WORD_CAPTIONS", False), "frame": getattr(spec, "FRAME", False),
            "music": getattr(spec, "MUSIC", None), "sfx": getattr(spec, "SFX", False), "blur": getattr(spec, "BLUR", False)}


# ---------- frame rendering (runs in workers) ----------
TL = None
_imgs = {}
def init_worker(tl_path):
    global TL
    TL = json.load(open(tl_path))

def get_board(name):
    if name not in _imgs:
        if len(_imgs) > 2: _imgs.pop(next(iter(_imgs)))
        _imgs[name] = Image.open(os.path.join(TL["hires"], name + ".png")).convert("RGB")
    return _imgs[name]

def camera(seg, t):
    s1, ox1, oy1 = seg["pose"]
    c1 = (ox1 + W / 2 / s1, oy1 + H / 2 / s1)
    if seg["prev_pose"]:
        s0, ox0, oy0 = seg["prev_pose"]; c0 = (ox0 + W / 2 / s0, oy0 + H / 2 / s0)
    else:
        s0 = s1 * 0.94; c0 = c1
    e = ease(t / MOVE)
    s = math.exp(math.log(s0) * (1 - e) + math.log(s1) * e)
    cx = c0[0] * (1 - e) + c1[0] * e; cy = c0[1] * (1 - e) + c1[1] * e
    if seg.get("pose2") and t > seg["z0"]:
        s2, ox2, oy2 = seg["pose2"]; c2 = (ox2 + W / 2 / s2, oy2 + H / 2 / s2)
        e2 = ease((t - seg["z0"]) / max(0.5, seg["z1"] - seg["z0"]))
        s = math.exp(math.log(s) * (1 - e2) + math.log(s2) * e2)
        cx, cy = cx * (1 - e2) + c2[0] * e2, cy * (1 - e2) + c2[1] * e2
        return s, cx - W / 2 / s, cy - H / 2 / s
    s *= 1 + 0.012 * min(1.0, max(0.0, (t - MOVE) / max(1.0, seg["dur"] - MOVE)))
    return s, cx - W / 2 / s, cy - H / 2 / s

def draw_board(canvas, img, s, ox, oy, bw, bh):
    x0, y0, x1, y1 = max(0, ox), max(0, oy), min(bw, ox + W / s), min(bh, oy + H / s)
    if x1 <= x0 or y1 <= y0: return
    d0x, d0y = int(round((x0 - ox) * s)), int(round((y0 - oy) * s))
    d1x, d1y = int(round((x1 - ox) * s)), int(round((y1 - oy) * s))
    dw, dh = d1x - d0x, d1y - d0y
    if dw < 2 or dh < 2: return
    dr = ImageDraw.Draw(canvas)
    for grow, col in ((10, (224, 228, 236)), (6, (216, 221, 230)), (3, (206, 212, 223))):
        dr.rectangle((d0x - grow, d0y - grow + 3, d1x + grow, d1y + grow + 3), fill=col)
    box = ((ox + d0x / s) * HI, (oy + d0y / s) * HI, (ox + d1x / s) * HI, (oy + d1y / s) * HI)
    box = (max(0, box[0]), max(0, box[1]), min(img.width, box[2]), min(img.height, box[3]))
    crop = img.resize((dw, dh), Image.BICUBIC, box=box, reducing_gap=2.0)
    canvas.paste(crop, (d0x, d0y))

def highlight(canvas, rects, tag, alpha, s, ox, oy, spot=None):
    if alpha <= 0.01: return
    pad = 10
    scr = [((x - ox) * s - pad, (y - oy) * s - pad, (x + w - ox) * s + pad, (y + h - oy) * s + pad) for x, y, w, h in rects]
    dim = Image.new("L", (W * 2, H * 2), int(255 * 0.42 * alpha))
    line = Image.new("L", (W * 2, H * 2), 0)
    dd, dl = ImageDraw.Draw(dim), ImageDraw.Draw(line)
    for a, b, c, d in scr:
        box = (a * 2, b * 2, c * 2, d * 2)
        dd.rounded_rectangle(box, 28, fill=0)
        dl.rounded_rectangle(box, 28, outline=int(255 * alpha), width=8)
    dim = dim.resize((W, H), Image.BILINEAR); line = line.resize((W, H), Image.BILINEAR)
    canvas.paste((8, 12, 28), (0, 0), dim)
    canvas.paste(BLUE, (0, 0), line)
    if tag:
        a, b, c, d = scr[0]
        f = font(30, 700); tw = int(text_w(tag, f)) + 36; th = 52
        if spot:
            x, y = tag_box(spot, scr[0], tw, th)
        else:
            x = min(max(24, a + 6), W - 24 - tw)
            y = b - th - 6
            if y < max(64, TL.get("band", 0) + 4): y = d + 8
        pill(canvas, x, y, tag, 30, (255, 255, 255), BLUE, alpha, wght=700, padx=18, pady=7, radius=12)

CUR_GO, CUR_AT = 0.45, 1.15     # cursor starts moving / arrives (s into the segment); the spotlight waits for it

ARROW = [(0, 0), (0, 25), (6, 19.5), (10, 28.5), (14, 26.8), (10.2, 18), (18, 18)]
HAND = [(-1.7, 0), (1.7, 0), (2, 0.7), (2, 7.3), (4, 6.7), (6, 7.3), (8, 8), (10, 9.3), (10, 16), (8, 20), (0, 20),
        (-4, 14.7), (-6, 10), (-4.7, 8.7), (-2, 10.7), (-2, 0.7)]

def cursor(canvas, seg, t, s, ox, oy):
    to = seg["cur_to"]
    end = ((to[0] - ox) * s, (to[1] - oy) * s)
    if seg["cur_from"]:
        fr = seg["cur_from"]; start = ((fr[0] - ox) * s, (fr[1] - oy) * s)
    else:
        start = (end[0] + 260, H + 60)          # enters from below
    e = ease((t - CUR_GO) / (CUR_AT - CUR_GO))
    x, y = start[0] + (end[0] - start[0]) * e, start[1] + (end[1] - start[1]) * e
    k, size = 3, 160
    sc = 1.0
    if seg["cur_click"]:
        u = (t - CUR_AT - 0.1) / 0.28
        if 0 <= u <= 1: sc = 1 - 0.14 * math.sin(math.pi * u)
    layer = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0)); d = ImageDraw.Draw(layer); c = size * k / 2
    if seg["cur_click"]:
        u = (t - CUR_AT - 0.1) / 0.6
        if 0 <= u <= 1:
            rr = (10 + 34 * ease(u)) * k
            d.ellipse((c - rr, c - rr, c + rr, c + rr), outline=BLUE + (int(200 * (1 - u)),), width=3 * k)
    # a dark arrow while moving; on "click" segments it turns into a pointing hand once it lands. Tip at (0, 0).
    hand = seg["cur_click"] and t >= CUR_AT - 0.05
    draw_pointer(layer, c, k, hand, sc)
    layer = layer.resize((size, size), Image.LANCZOS)
    canvas.paste(layer, (int(x - size / 2), int(y - size / 2)), layer)

def draw_pointer(layer, c, k, hand, sc=1.0):
    shape = HAND if hand else ARROW
    z = 1.5 * sc * (1.35 if hand else 1)
    pts = lambda dx, dy: [(c + (px * z + dx) * k, c + (py * z + dy) * k) for px, py in shape]
    shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0)); ImageDraw.Draw(shadow).polygon(pts(1.5, 2.5), fill=(15, 23, 42, 90))
    layer.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(2.5 * k)))
    d = ImageDraw.Draw(layer)
    if hand:
        d.polygon(pts(0, 0), fill=(255, 255, 255, 255), outline=(17, 24, 39, 255), width=int(1.6 * k))
        for fx in (2, 4, 6):
            d.line([(c + fx * z * k, c + 7.3 * z * k), (c + fx * z * k, c + 11.3 * z * k)], fill=(17, 24, 39, 255), width=int(1.2 * k))
    else:
        d.polygon(pts(0, 0), fill=(17, 24, 39, 255), outline=(255, 255, 255, 255), width=int(1.6 * k))

def board_at(seg, t):
    """The still, or for a burst the frame showing at t."""
    if not seg.get("frames"):
        return get_board(seg["board"])
    bt = t - seg["play_at"]; name = seg["frames"][0][1]
    for ft, fn in seg["frames"]:
        if ft <= bt: name = fn
        else: break
    return get_board(name)

def render_board(seg, t):
    img = board_at(seg, t); bw, bh = seg["bsize"]
    s, ox, oy = camera(seg, t)
    canvas = Image.new("RGB", (W, H), BG)
    draw_board(canvas, img, s, ox, oy, bw, bh)
    if TL.get("blur") and t < MOVE:
        # motion blur on camera moves (spec BLUR): average with poses a few ms either side when the move is fast
        s2, ox2, oy2 = camera(seg, min(MOVE, t + 1 / 60))
        if abs((ox2 - ox) * s) + abs((oy2 - oy) * s) + abs(s2 - s) / s * W > 6:
            acc = np.asarray(canvas, np.float32)
            for dt in (-1 / 90, 1 / 90):
                c2 = Image.new("RGB", (W, H), BG); draw_board(c2, img, *camera(seg, max(0, t + dt)), bw, bh)
                acc += np.asarray(c2, np.float32)
            canvas = Image.fromarray((acc / 3).astype(np.uint8))
    hl_in = CUR_AT if seg.get("cur_to") else HL_IN
    a = min(ease((t - hl_in) / HL_FADE), ease((seg["dur"] - t) / 0.3))
    if seg.get("hl"):
        highlight(canvas, seg["hl"], seg.get("tag"), a, s, ox, oy, seg.get("tag_at"))
    if seg.get("cur_to"):
        cursor(canvas, seg, t, s, ox, oy)
    if TL.get("band"):
        ImageDraw.Draw(canvas).rectangle((0, 0, W, TL["band"]), fill=BG)
        ImageDraw.Draw(canvas).line((0, TL["band"], W, TL["band"]), fill=(203, 213, 225), width=2)
    # chapter label, top left
    if seg["label"] and not TL.get("frame"):
        pill(canvas, 36, 26, seg["label"], 24, (30, 41, 59), (255, 255, 255), 0.94, wght=600, border=(203, 213, 225))
    return canvas

def render_card(seg, t):
    chap = seg["kind"] == "chapter"
    canvas = studio_bg().copy() if TL.get("frame") else Image.new("RGB", (W, H), (244, 247, 252) if chap else (253, 253, 253))
    d = ImageDraw.Draw(canvas)
    X = 200
    els = []  # (appear_time, draw_fn(y, alpha) -> height)
    def add(at, h, fn): els.append((at, h, fn))
    def txt(text, size, wght, col, maxw=1500, lh=1.18):
        f = font(size, wght); lines = wrap(text, f, maxw); h = int(size * lh * len(lines))
        def fn(layer, y):
            for k, ln in enumerate(lines):
                ImageDraw.Draw(layer).text((X, y + k * size * lh), ln, font=f, fill=col)
        return h, fn
    eyebrow = seg.get("eyebrow") or ("CHAPTER %s OF %s" % (seg["num"], seg["of"]) if chap else "")
    if eyebrow:
        f = font(26, 700)
        def efn(layer, y, eyebrow=eyebrow, f=f):
            dd = ImageDraw.Draw(layer); x = X
            for ch in eyebrow:
                dd.text((x, y), ch, font=f, fill=BLUE); x += f.getlength(ch) + 4
            dd.rectangle((X, y + 52, X + 56, y + 57), fill=BLUE)
        add(0.15, 76, efn)
    th, tfn = txt(seg["title"], 96 if chap or seg.get("big") else 76, 700, INK, 1560, 1.1)
    add(0.35, th + 30, tfn)
    if seg.get("sub"):
        sh, sfn = txt(seg["sub"], 42, 400, (120, 130, 148), 1500, 1.3)
        add(0.9, sh + 30, sfn)
    items = seg.get("items", [])
    ad = max(seg["audio_dur"], 1.0)
    for k, it in enumerate(items):
        at = seg["item_at"][k] if seg.get("item_at") else LEAD + ad * (0.10 + 0.72 * k / max(1, len(items)))
        add(at, int(40 * 1.2 * len(wrap(it, font(40, 500), 1400))) + 22, make_item(seg, k, it))
    total = sum(h for _, h, _ in els)
    y0 = max(150, (880 - total) // 2 + 20)
    y = y0
    for at, h, fn in els:
        u = ease((t - at) / 0.7)
        if u > 0:
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            fn(layer, y + int((1 - u) * 26))
            if u < 1: layer.putalpha(layer.getchannel("A").point(lambda v: int(v * u)))
            canvas.paste(layer, (0, 0), layer)
        y += h
    return canvas

def make_item(seg, k, it):
    f = font(40, 500)
    lines = wrap(it, f, 1400)
    h = int(40 * 1.2 * len(lines))
    def fn(layer, y):
        dd = ImageDraw.Draw(layer)
        if seg.get("numbered"):
            dd.text((200, y + 3), "%d" % (k + 1), font=font(34, 700), fill=BLUE)
        else:
            dd.ellipse((200, y + 15, 214, y + 29), fill=BLUE)
        for j, ln in enumerate(lines):
            dd.text((250, y + j * 48), ln, font=f, fill=(30, 41, 59))
    return fn

# Studio frame (spec FRAME = True): the screen sits in a rounded window with a slim title bar, on a soft gradient,
# and the captions get their own strip below it instead of covering the screen.
WX, WY, WW, WH, BAR = 160, 26, 1600, 900, 34
_studio = {}
def studio_bg():
    if "bg" not in _studio:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        u = np.clip((xx / W) * 0.55 + (yy / H) * 0.45, 0, 1)[..., None]
        a, b = np.array([241, 245, 250], np.float32), np.array([221, 231, 248], np.float32)
        _studio["bg"] = Image.fromarray((a * (1 - u) + b * u).astype(np.uint8))
        k = 2; win = (WX, WY, WX + WW, WY + BAR + WH)
        sh = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sh).rounded_rectangle((win[0] + 4, win[1] + 18, win[2] - 4, win[3] + 22), 22, fill=70)
        _studio["shadow"] = sh.filter(ImageFilter.GaussianBlur(28))
        m = Image.new("L", (WW * k, (BAR + WH) * k), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, WW * k - 1, (BAR + WH) * k - 1), 16 * k, fill=255)
        _studio["mask"] = m.resize((WW, BAR + WH), Image.LANCZOS)
        bar = Image.new("RGB", (WW, BAR), (248, 250, 252)); d = ImageDraw.Draw(bar)
        for n, col in enumerate(((248, 113, 113), (251, 191, 36), (74, 222, 128))):
            cx = 22 + n * 20; d.ellipse((cx - 6, BAR / 2 - 6, cx + 6, BAR / 2 + 6), fill=col)
        d.line((0, BAR - 1, WW, BAR - 1), fill=(226, 232, 240), width=1)
        _studio["bar"] = bar
    return _studio["bg"]

def framed(screen, label):
    bg = studio_bg().copy()
    bg.paste((15, 23, 42), (0, 0), _studio["shadow"])
    win = Image.new("RGB", (WW, BAR + WH))
    win.paste(_studio["bar"], (0, 0)); win.paste(screen.resize((WW, WH), Image.LANCZOS), (0, BAR))
    if label:
        f = font(17, 600); ImageDraw.Draw(win).text(((WW - text_w(label, f)) / 2, BAR / 2 - 11), label, font=f, fill=(71, 85, 105))
    bg.paste(win, (WX, WY), _studio["mask"])
    return bg

def scene(i, t):
    seg = TL["segs"][i]
    if seg["kind"] == "board":
        return framed(render_board(seg, t), seg["label"]) if TL.get("frame") else render_board(seg, t)
    return render_card(seg, t)

def caption(canvas, t):
    for seg in TL["segs"]:
        for a, b, x in seg["caps"]:
            if a - 0.05 <= t < b + 0.1:
                al = min(ease((t - a) / 0.15), ease((b + 0.1 - t) / 0.12)) if True else 1
                f = font(36, 500); lines = wrap(x, f, 1500)
                lh = 50; wmax = max(text_w(l, f) for l in lines)
                bw_, bh_ = int(wmax) + 64, lh * len(lines) + 30
                patch = Image.new("RGBA", (bw_, bh_), (0, 0, 0, 0))
                ImageDraw.Draw(patch).rounded_rectangle((0, 0, bw_ - 1, bh_ - 1), 18, fill=(15, 23, 42, 222))
                dd = ImageDraw.Draw(patch)
                if TL.get("word_caps") and seg.get("words"):
                    caption_words(dd, seg, x, lines, f, bw_, lh, t)
                else:
                    for k, ln in enumerate(lines):
                        dd.text(((bw_ - text_w(ln, f)) / 2, 14 + k * lh), ln, font=f, fill=(255, 255, 255, 255))
                if al < 1: patch.putalpha(patch.getchannel("A").point(lambda v: int(v * al)))
                y = (WY + BAR + WH + H - bh_) // 2 if TL.get("frame") and seg["kind"] == "board" else H - 44 - bh_
                canvas.paste(patch, ((W - bw_) // 2, y), patch)
                return

def caption_words(dd, seg, sentence, lines, f, bw_, lh, t):
    """Words brighten from grey to white as they are spoken."""
    ws = seg["words"]; n0 = sum(len(c[2].split()) for c in seg["caps"][:[c[2] for c in seg["caps"]].index(sentence)])
    k = n0; sp = text_w(" ", f)
    for li, ln in enumerate(lines):
        x = (bw_ - text_w(ln, f)) / 2; y = 14 + li * lh
        for w in ln.split():
            a, b = (ws[k][0], ws[k][1]) if k < len(ws) else (0, 0)
            ww = text_w(w, f)
            u = ease((t - a) / 0.12)
            col = tuple(int(lo + (255 - lo) * u) for lo in (110, 124, 146)) + (255,)
            dd.text((x, y), w, font=f, fill=col)
            x += ww + sp; k += 1

def render_frame(t):
    segs = TL["segs"]
    i = next((k for k, s in enumerate(segs) if s["start"] <= t < s["start"] + s["dur"]), len(segs) - 1)
    seg = segs[i]; lt = t - seg["start"]
    frame = scene(i, min(lt, seg["dur"] + 0.6))
    if lt < XFADE and not (seg["kind"] == "board" and seg["cont"]):
        white = Image.new("RGB", (W, H), (253, 253, 253))
        if lt < XFADE / 2:   # dip through white: old scene out, then new scene in
            prev = scene(i - 1, segs[i - 1]["dur"]) if i > 0 else white
            frame = Image.blend(prev, white, ease(lt / (XFADE / 2)))
        else:
            frame = Image.blend(white, frame, ease((lt - XFADE / 2) / (XFADE / 2)))
    caption(frame, t)
    if t > TL["total"] - 0.5:
        frame = Image.blend(frame, Image.new("RGB", (W, H), (253, 253, 253)), ease((t - (TL["total"] - 0.5)) / 0.5))
    return frame

def render_chunk(args):
    idx, f0, f1, out = args
    p = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "17",
                          "-pix_fmt", "yuv420p", "-x264-params", "keyint=30:min-keyint=30", out], stdin=subprocess.PIPE)
    for f in range(f0, f1):
        p.stdin.write(render_frame(f / FPS).tobytes())
    p.stdin.close(); p.wait()
    return out


# ---------- audio, script, encode ----------
def build_audio(tl, audio_dir, out_wav):
    sr = 24000
    buf = np.zeros(int((tl["total"] + 1) * sr), dtype=np.float32)
    for s in tl["segs"]:
        if not s["audio"]: continue
        with wave.open(os.path.join(audio_dir, s["audio"])) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
        n = min(len(x), 480); x[:n] *= np.linspace(0, 1, n); x[-n:] *= np.linspace(1, 0, n)
        a = int(s["audio_start"] * sr); buf[a:a + len(x)] += x
    if tl.get("music") or tl.get("sfx"):
        buf = mix_score(tl, buf, sr)
    pcm = (np.clip(buf, -1, 1) * 32767).astype("<i2")
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())

# ---------- score: a quiet music bed that ducks under the voice, and soft effects (spec MUSIC, SFX) ----------
def lowpass(x, hz, sr):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / sr)
    X *= 1 / (1 + (f / hz) ** 4)
    return np.fft.irfft(X, len(x)).astype(np.float32)

def smooth(x, n):
    c = np.cumsum(np.concatenate([[0], x])); y = (c[n:] - c[:-n]) / n
    return np.concatenate([y, np.full(len(x) - len(y), y[-1] if len(y) else 0)])

def music_bed(n, sr):
    """Soft pad and a slow plucked arpeggio, 90 BPM, I-vi-IV-V. Made here, so it is free to use."""
    bar = 4 * 60 / 90; x = np.zeros(n, np.float32)
    chords = [[261.6, 329.6, 392.0], [220.0, 261.6, 329.6], [174.6, 220.0, 261.6], [196.0, 246.9, 293.7]]
    for b in range(int(n / sr / bar) + 1):
        ch = chords[b % 4]; st = int(b * bar * sr); m = min(int(bar * sr), n - st)
        if m <= 0: break
        t = np.arange(m) / sr; e = np.minimum(1, t / 0.6) * np.minimum(1, (bar - t) / 0.6)
        x[st:st + m] += sum(np.sin(np.pi * f * t) + 0.2 * np.sin(2 * np.pi * f * t) for f in ch) * e * 0.1
        for k in range(4):
            f = ch[[0, 1, 2, 1][k]] * 2; ps = st + int(k * bar / 4 * sr); pm = min(int(0.9 * sr), n - ps)
            if pm <= 0: continue
            pt = np.arange(pm) / sr; x[ps:ps + pm] += np.sin(2 * np.pi * f * pt) * np.exp(-pt * 5) * 0.06
    return lowpass(x, 2400, sr)

def sfx_whoosh(sr, d=0.45):
    n = int(d * sr); rng = np.random.default_rng(7)
    k = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    return lowpass(rng.standard_normal(n).astype(np.float32), 900, sr) * k

def sfx_click(sr):
    t = np.arange(int(0.07 * sr)) / sr
    return (np.sin(2 * np.pi * 1100 * t) * 0.6 + np.sin(2 * np.pi * 2300 * t) * 0.25) * np.exp(-t * 90)

def mix_score(tl, voice, sr):
    n = len(voice); out = voice.copy()
    vr = np.sqrt(np.mean(voice[np.abs(voice) > 0.01] ** 2)) if np.any(np.abs(voice) > 0.01) else 0.1
    if tl.get("music"):
        if tl["music"] == "bed":
            m = music_bed(n, sr)
        else:
            raw = subprocess.run([FFMPEG, "-v", "error", "-i", tl["music"], "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                                 capture_output=True, check=True).stdout
            a = np.frombuffer(raw, np.float32); m = np.zeros(n, np.float32); m[:min(n, len(a))] = a[:n]
        m *= vr * 0.22 / (np.sqrt(np.mean(m ** 2)) + 1e-9)            # about 13 dB under the voice
        duck = np.clip(smooth(np.abs(voice), int(0.25 * sr)) / (vr * 0.5), 0, 1)
        m *= 1 - 0.5 * smooth(duck, int(0.3 * sr))                       # and 6 dB lower while it speaks
        fade = np.ones(n, np.float32); fi, fo = int(1.0 * sr), int(1.5 * sr)
        fade[:fi] = np.linspace(0, 1, fi); fade[-fo:] = np.linspace(1, 0, fo)
        out += m * fade
    if tl.get("sfx"):
        wh, ck = sfx_whoosh(sr), sfx_click(sr)
        wh *= vr * 0.35 / (np.sqrt(np.mean(wh ** 2)) + 1e-9); ck *= vr * 0.9 / (np.abs(ck).max() + 1e-9)
        for seg in tl["segs"]:
            hits = []
            if seg["start"] > 0 and not (seg["kind"] == "board" and seg["cont"]): hits.append((seg["start"] - 0.2, wh))
            if seg.get("cur_click"): hits.append((seg["start"] + CUR_AT + 0.1, ck))
            for at, x in hits:
                i = int(at * sr); m = min(len(x), n - i)
                if m > 0: out[i:i + m] += x[:m]
    peak = np.abs(out).max()
    return out * (0.89 / peak) if peak > 0.89 else out

def mmss(t): return "%d:%04.1f" % (int(t // 60), t % 60)

def write_script(tl, spec, path):
    L = [f"# {spec.TITLE}: narration, timings and boards", "",
         f"Video: `{tl['name']}.mp4` (H.264/AAC, 1920x1080, 30 fps) and `{tl['name']}-share.mp4` (smaller copy). Duration {mmss(tl['total'])}.",
         "Narration is local text-to-speech (Kokoro-82M).", "",
         "| Start | Chapter | Board | On screen (tag) | Narration |", "|---|---|---|---|---|"]
    chap = ""
    for s in tl["segs"]:
        if s["kind"] == "chapter": chap = "%s · %s" % (s["num"], s["title"])
        board = s.get("board", "") if s["kind"] == "board" else {"card": "Card: " + s.get("title", ""), "chapter": "Chapter card"}[s["kind"]]
        L.append("| %s | %s | %s | %s | %s |" % (mmss(s["start"]), chap if s["kind"] != "card" else "Intro/closing", board, s.get("tag", "") or "", (s.get("say") or "").replace("|", "/")))
    open(path, "w").write("\n".join(L) + "\n")

def make_cover(spec, tl, hires, out_dir, name):
    """<name>-cover.png (1920x1080) and <name>-cover.jpg (1280x720, for YouTube): title on the left, a framed
    close-up of one screen with its highlight and the hand pointer on the right. spec COVER = {"board", "focus",
    "hl", "title", "sub", "eyebrow"} picks it (default: the first segment with a highlight); COVER = False skips it."""
    cfg = getattr(spec, "COVER", None)
    if cfg is False: return None
    seg = next((x for x in tl["segs"] if x["kind"] == "board" and x.get("hl")), None)
    card = next((x for x in tl["segs"] if x["kind"] == "card"), {})
    cfg = dict(cfg or {})
    if "board" not in cfg:
        if not seg: return None
        foc = seg.get("focus") if isinstance(seg.get("focus"), (list, tuple)) else seg["hl"][0]
        cfg.update(board=seg["board"], focus=foc, hl=seg["hl"][:1])
    bw, bh = board_size(hires, cfg["board"])
    CW, CH, BARH = 1040, 650, 34
    foc = cfg.get("focus")
    fx, fy, fw, fh = foc if isinstance(foc, (list, tuple)) else (0, 0, bw, bh)
    cx, cy = fx + fw / 2, fy + fh / 2                       # widen the focus to the window's shape, inside the screen
    fw, fh = max(fw * 1.15, fh * 1.15 * CW / CH), 0
    fw = min(fw, bw, bh * CW / CH); fh = fw * CH / CW
    fx, fy = min(max(cx - fw / 2, 0), bw - fw), min(max(cy - fh / 2, 0), bh - fh)
    with Image.open(os.path.join(hires, cfg["board"] + ".png")) as im:
        shot = im.convert("RGB").crop((int(fx * HI), int(fy * HI), int((fx + fw) * HI), int((fy + fh) * HI))).resize((CW, CH), Image.LANCZOS)
    z = CW / fw; dr = ImageDraw.Draw(shot)
    for x, y, w, h in cfg.get("hl", []):
        dr.rounded_rectangle(((x - fx) * z - 8, (y - fy) * z - 8, (x + w - fx) * z + 8, (y + h - fy) * z + 8), 14, outline=BLUE, width=5)
    canvas = studio_bg().copy()
    X0, Y0 = 790, (H - CH - BARH) // 2
    sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).rounded_rectangle((X0 + 4, Y0 + 18, X0 + CW - 4, Y0 + BARH + CH + 22), 20, fill=80)
    canvas.paste((15, 23, 42), (0, 0), sh.filter(ImageFilter.GaussianBlur(30)))
    win = Image.new("RGB", (CW, BARH + CH), (248, 250, 252)); d = ImageDraw.Draw(win)
    for n, col in enumerate(((248, 113, 113), (251, 191, 36), (74, 222, 128))):
        d.ellipse((22 + n * 20 - 6, BARH / 2 - 6, 22 + n * 20 + 6, BARH / 2 + 6), fill=col)
    d.line((0, BARH - 1, CW, BARH - 1), fill=(226, 232, 240)); win.paste(shot, (0, BARH))
    m = Image.new("L", (CW * 2, (BARH + CH) * 2), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, CW * 2 - 1, (BARH + CH) * 2 - 1), 32, fill=255)
    canvas.paste(win, (X0, Y0), m.resize((CW, BARH + CH), Image.LANCZOS))
    if cfg.get("hl"):
        px, py = point_at(cfg["hl"][0]); px, py = X0 + (px - fx) * z, Y0 + BARH + (py - fy) * z
        k, size = 3, 160; layer = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
        draw_pointer(layer, size * k / 2, k, True, 1.25)
        layer = layer.resize((size, size), Image.LANCZOS); canvas.paste(layer, (int(px - size / 2), int(py - size / 2)), layer)
    dd = ImageDraw.Draw(canvas); X, y = 110, 0
    eyebrow, title, sub = cfg.get("eyebrow", card.get("eyebrow", "")), cfg.get("title", spec.TITLE), cfg.get("sub", card.get("sub", ""))
    tl_lines = wrap(title, font(96, 800), 640); sub_lines = wrap(sub, font(40, 400), 620) if sub else []
    hgt = (90 if eyebrow else 0) + len(tl_lines) * 106 + (24 + len(sub_lines) * 52 if sub_lines else 0)
    y = (H - hgt) // 2
    if eyebrow:
        f = font(28, 700); x = X
        for chx in eyebrow: dd.text((x, y), chx, font=f, fill=BLUE); x += f.getlength(chx) + 4
        dd.rectangle((X, y + 52, X + 64, y + 58), fill=BLUE); y += 90
    for ln in tl_lines: dd.text((X, y), ln, font=font(96, 800), fill=INK); y += 106
    y += 24
    for ln in sub_lines: dd.text((X, y), ln, font=font(40, 400), fill=(71, 85, 105)); y += 52
    png, jpg = os.path.join(out_dir, name + "-cover.png"), os.path.join(out_dir, name + "-cover.jpg")
    canvas.save(png); canvas.resize((1280, 720), Image.LANCZOS).save(jpg, quality=90)
    return jpg

def attach_cover(path, cover):
    tmp = path + ".tmp.mp4"
    subprocess.check_call([FFMPEG, "-y", "-loglevel", "error", "-i", path, "-i", cover, "-map", "0", "-map", "1", "-c", "copy",
                           "-disposition:v:1", "attached_pic", "-movflags", "+faststart", tmp])
    os.replace(tmp, path)

def encode(tl, work, out_dir, name, audio_dir, workers, cover=None):
    work = os.path.abspath(work)   # the concat list resolves paths from its own folder
    os.makedirs(work, exist_ok=True); os.makedirs(out_dir, exist_ok=True)
    tl_path = os.path.join(work, "timeline.json"); json.dump(tl, open(tl_path, "w"))
    nf = int(math.ceil(tl["total"] * FPS)); step = 150
    jobs = [(k, f, min(nf, f + step), os.path.join(work, "chunk%04d.mp4" % k)) for k, f in enumerate(range(0, nf, step))]
    with Pool(workers, initializer=init_worker, initargs=(tl_path,)) as pool:
        for k, o in enumerate(pool.imap(render_chunk, jobs)):
            print("chunk", k + 1, "/", len(jobs), flush=True)
    open(os.path.join(work, "list.txt"), "w").write("".join("file '%s'\n" % j[3] for j in jobs))
    wav = os.path.join(work, "narration.wav"); build_audio(tl, audio_dir, wav)
    mp4 = os.path.join(out_dir, name + ".mp4")
    subprocess.check_call([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(work, "list.txt"), "-i", wav,
                           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest", "-movflags", "+faststart", mp4])
    share = os.path.join(out_dir, name + "-share.mp4")   # ~2.5x smaller, for chat and email
    subprocess.check_call([FFMPEG, "-y", "-loglevel", "error", "-i", mp4, "-c:v", "libx264", "-preset", "slow", "-crf", "24",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", share])
    if cover:   # shown by Finder, Drive and chat apps before playing
        attach_cover(mp4, cover); attach_cover(share, cover)
    return mp4, share


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "frames", "script", "cover"]); ap.add_argument("spec")
    ap.add_argument("times", nargs="*", type=float)
    ap.add_argument("--hires", required=True); ap.add_argument("--audio", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--out"); ap.add_argument("--name"); ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    spec = load_spec(a.spec)
    tl = build_timeline(spec, a.hires, a.audio)
    os.makedirs(a.work, exist_ok=True)
    if a.cmd == "frames":
        tl_path = os.path.join(a.work, "timeline.json"); json.dump(tl, open(tl_path, "w")); init_worker(tl_path)
        for t in a.times:
            render_frame(t).save(os.path.join(a.work, "frame_%07.2f.png" % t)); print("frame", t)
    elif a.cmd == "cover":
        os.makedirs(a.out, exist_ok=True); print(make_cover(spec, tl, a.hires, a.out, a.name))
    elif a.cmd == "script":
        os.makedirs(a.out, exist_ok=True)
        write_script(tl, spec, os.path.join(a.out, a.name + "-script.md"))
    else:
        os.makedirs(a.out, exist_ok=True)
        write_script(tl, spec, os.path.join(a.out, a.name + "-script.md"))
        cover = make_cover(spec, tl, a.hires, a.out, a.name)
        print(encode(tl, a.work, a.out, a.name, a.audio, a.workers, cover), "duration", mmss(tl["total"]))
