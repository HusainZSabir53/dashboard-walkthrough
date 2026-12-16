"""Stills tour spec: read by narrate.py and engine.py. Plain Python.
Rects are (x, y, w, h) in CSS px of the shot (screens 1440 wide). Copy them from boxes.json, or load it here."""
import json, os
B = json.load(open(os.path.join(os.path.dirname(__file__), "shots", "boxes.json")))

NAME, TITLE = "orders-tour", "Orders"
LABEL_BAND = 84          # plain band at the top for the chapter label, so screens never sit under it (0 = off)
VOICE, SPEED = "af_heart", 1.05
CURSOR, WORD_CAPTIONS = True, True   # pointer glides to each spotlight; captions brighten word by word
FRAME = True                         # screen in a rounded window on a soft gradient; captions below it
MUSIC, SFX = "bed", True             # quiet built-in music under the voice; soft whoosh and click


def ch(n, title, say, sub=""):
    return {"kind": "chapter", "num": n, "of": 2, "title": title, "sub": sub, "say": say, "label": title}


def b(shot, focus, say, hl=None, tag=None):
    return {"kind": "board", "board": shot, "focus": focus, "say": say, "hl": hl or [], "tag": tag}


SEGS = [
    {"kind": "card", "eyebrow": "PRODUCT TOUR", "title": "Orders", "big": True, "sub": "From a new order to a shipped parcel",
     "say": "This is Orders, from a new order to a shipped parcel."},
    {"kind": "card", "eyebrow": "WHY IT MATTERS", "title": "One place for every order",
     "items": ["Every order in one list", "Problems flagged before they cost money", "Each team sees only its own work"],
     "say": "Every order in one list, problems flagged early, and each team sees only its own work."},

    ch(1, "Find an order", "First, finding an order.", "The orders list"),
    b("orders", "full", "The list opens on today's orders, newest first."),
    b("orders", B["orders"]["filters"], "Filters narrow it by status, customer or date.", [B["orders"]["filters"]], "Filters"),
    b("orders", B["orders"]["late"], "Late orders are flagged in amber, so nothing slips.", [B["orders"]["late"]], "Late orders"),

    ch(2, "Ship it", "Second, shipping it.", "The order page"),
    b("order", B["order"]["items"], "Each order lists its items, with stock beside each line.", [B["order"]["items"]], "Items and stock"),
    b("order", B["order"]["ship"], "One button books the courier and emails the customer.", [B["order"]["ship"]], "Ship") | {"click": B["order"]["ship"]},

    {"kind": "card", "eyebrow": "IN SHORT", "title": "Find it, check it, ship it", "numbered": True,
     "items": ["Find any order fast", "See problems early", "Ship in one step"],
     "say": "Find any order fast, see problems early, and ship in one step."},
]
