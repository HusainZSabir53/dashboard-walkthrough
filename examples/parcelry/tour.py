import json, os
B = json.load(open(os.path.join(os.path.dirname(__file__), "shots", "boxes.json")))
DB, SE, OR, TL, DL, AS = B["dashboard"], B["search"], B["order"], B["timeline"], B["dialog"], B["assistant"]
NAME, TITLE = "parcelry-tour", "Parcelry"
VOICE, SPEED = "af_heart", 1.05
CURSOR, WORD_CAPTIONS, FRAME, BLUR = True, True, True, True
MUSIC, SFX = "bed", True


def ch(n, title, say):
    return {"kind": "chapter", "num": n, "of": 3, "title": title, "say": say, "label": title}


def b(shot, focus, say, hl=None, tag=None, **kw):
    return {"kind": "board", "board": shot, "focus": focus, "say": say, "hl": hl or [], "tag": tag, **kw}


SEGS = [
    {"kind": "card", "eyebrow": "PRODUCT TOUR", "title": "Parcelry", "big": True, "sub": "Every order on track, from checkout to doorstep",
     "say": "This is Parcelry. It keeps every order on track, from checkout to the doorstep."},

    ch(1, "See what needs attention", "First, what needs attention."),
    b("dashboard", "full", "The dashboard opens on today's numbers and the week so far.", [DB["kpis"]], "Today"),
    b("dashboard", (272, 100, 1128, 600), "Three orders are late, and each one says why.", [DB["late"], DB["lateCard"]], "Late orders"),

    ch(2, "Find and check an order", "Second, finding and checking an order."),
    b("search", (260, 60, 1150, 360), "Type a name, and the list narrows as you type.", [SE["search"]], "Search", burst=True, click=SE["search"]),
    b("search", (260, 60, 1150, 360), "Only Juniper Studio and June and Co match.", [SE["rows2"]], "2 matches", click=False),
    b("order", (260, 30, 1180, 420), "Each order lists its items, and what is running low.", [OR["low"]], "Low stock"),
    b("timeline", "full", "The timeline slides in, with every step so far.", [], None, burst=True, cont=True, click=OR["tlbtn"]),
    b("timeline", (1000, 0, 440, 520), "It shows exactly where the parcel got stuck.", [TL["events"]], "Delayed at the hub"),
    b("dialog", (420, 300, 600, 320), "When it's ready, one click books the courier.", [DL["dialog"]], "Ship", cont=True, click=DL["book"]),

    ch(3, "Just ask", "Third, just asking."),
    b("assistant", (273, 100, 1126, 760), "Or ask in plain words. The assistant answers from your live orders.", [], None, burst=True, click=AS["ask"], zoom_to=(330, 330, 720, 150), zoom_at=1.6),
    b("assistant", (273, 100, 1126, 420), "It names each late order, says why, and suggests what to do.", [AS["reply"]], "The answer", click=False),

    {"kind": "card", "eyebrow": "IN SHORT", "title": "Find it, check it, ship it", "numbered": True,
     "items": ["See what needs attention", "Find any order as you type", "Ask in plain words"],
     "say": "See what needs attention, find any order as you type, and just ask when you need an answer."},
]
