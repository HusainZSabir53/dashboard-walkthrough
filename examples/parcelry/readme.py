import json, os
B = json.load(open(os.path.join(os.path.dirname(__file__), "shots", "boxes.json")))
DB, SE, OR, TL, DL, AS = B["dashboard"], B["search"], B["order"], B["timeline"], B["dialog"], B["assistant"]
NAME, TITLE = "readme", "Parcelry"
VOICE, SPEED = "af_heart", 1.05
CURSOR, WORD_CAPTIONS, FRAME, BLUR = True, True, True, True
MUSIC, SFX = "bed", True
COVER = False   # the README cut needs no thumbnail


def ch(n, title, say):
    return {"kind": "chapter", "num": n, "of": 3, "title": title, "say": say, "label": title}


def b(shot, focus, say, hl=None, tag=None, **kw):
    return {"kind": "board", "board": shot, "focus": focus, "say": say, "hl": hl or [], "tag": tag, **kw}


SEGS = [
    dict(b("dashboard", (272, 100, 1128, 600), "Three orders are late, and each one says why.", [DB["late"], DB["lateCard"]], "Late orders"), label="Dashboard"),
    dict(b("search", (260, 60, 1150, 360), "Type a name, and the list narrows as you type.", [SE["search"]], "Search", burst=True, click=SE["search"]), label="Orders"),
    dict(b("timeline", "full", "Open an order, and its timeline slides in.", [], None, burst=True, click=OR["tlbtn"]), label="Order #4819"),
    dict(b("timeline", (1000, 0, 440, 520), "It shows exactly where the parcel got stuck.", [TL["events"]], "Delayed at the hub"), label="Order #4819"),
    dict(b("assistant", (273, 100, 1126, 760), "Or just ask. The assistant answers from your live orders.", [], None, burst=True, click=AS["ask"], zoom_to=(330, 330, 720, 150), zoom_at=1.6), label="Assistant"),
]
