"""Ask Stylista: turn a free-text (English / Roman Urdu / Hindi) request such as
"kal mehndi pe jana hai, kuch peela aur simple, jeans nahi" into wardrobe
outfits. Free and local: keyword understanding + the existing recommender
(CLIP occasion fit, templates, compatibility model) + preference re-ranking.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# occasion keyword -> (occasion passed to the recommender, display name)
OCCASION_WORDS: list[tuple[tuple[str, ...], str, str]] = [
    (("mehndi", "mehendi", "mayun", "mayoun", "dholki", "dholak", "sangeet"), "Mehndi", "a mehndi"),
    (("barat", "baraat", "rukhsati"), "Barat", "a barat"),
    (("walima", "valima", "reception"), "Walima", "a walima"),
    (("nikah", "nikkah"), "Nikah", "a nikah"),
    (("shaadi", "shadi", "wedding", "biyah", "byah"), "Wedding", "a wedding"),
    (("eid",), "Eid", "Eid"),
    (("milad", "quran khwani", "jumma", "jummah", "dua"), "Festive", "a religious gathering"),
    (("festive", "festival", "diwali", "holi", "basant"), "Festive", "a festive event"),
    (("birthday", "bday", "party", "get together", "get-together", "gathering", "concert"), "Party", "a party"),
    (("dinner", "date", "dawat", "restaurant", "lunch"), "Party", "a dinner"),
    (("interview", "office", "work", "meeting", "presentation", "job", "internship"), "Office", "work"),
    (("conference", "seminar", "ceremony", "award", "convocation", "graduation", "formal"), "Formal", "a formal event"),
    (("university", "uni", "college", "class", "lecture", "campus", "school", "exam"), "University", "university"),
    (("travel", "trip", "airport", "flight", "tour", "safar", "picnic"), "Travel", "a trip"),
    (("mall", "shopping", "hangout", "hang out", "friends", "movie", "outing", "cafe", "coffee", "casual", "ghoomne"), "Casual", "a casual outing"),
    (("ghar", "home", "daily", "everyday", "roz"), "Daily Wear", "everyday wear"),
]

COLOUR_WORDS: dict[str, tuple[str, ...]] = {
    "black": ("black", "kala", "kaala", "kali", "kaali"),
    "white": ("white", "safaid", "safed", "sufaid", "off white", "off-white"),
    "red": ("red", "laal", "lal"),
    "maroon": ("maroon", "burgundy", "wine"),
    "blue": ("blue", "neela", "nila", "neeli", "nili"),
    "navy": ("navy",),
    "green": ("green", "hara", "hari", "olive", "mint", "sabz"),
    "yellow": ("yellow", "peela", "pila", "peeli", "pili", "mustard"),
    "pink": ("pink", "gulabi"),
    "purple": ("purple", "jamni", "lilac", "lavender"),
    "orange": ("orange", "narangi", "peach"),
    "brown": ("brown", "bhoora", "bhura", "camel", "tan", "chocolate"),
    "grey": ("grey", "gray", "surmai", "silver"),
    "beige": ("beige", "cream", "nude", "skin", "khaki"),
    "gold": ("gold", "golden", "sunehri"),
}

# what the user may ask for -> words that identify such an item (label / category)
PIECE_WORDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # name: (words the user says, words matched in the item's name/category)
    "jeans": (("jeans", "jean", "denim"), ("jean", "denim")),
    "trousers": (("trouser", "trousers", "pant", "pants", "pent"), ("trouser", "pant", "palazzo")),
    "shalwar": (("shalwar", "salwar", "churidar"), ("shalwar", "salwar", "churidar")),
    "palazzo": (("palazzo", "plazo"), ("palazzo",)),
    "skirt": (("skirt",), ("skirt",)),
    "kurti": (("kurti", "kurta", "kameez", "qameez"), ("kurt", "kameez")),
    "shirt": (("shirt", "blouse"), ("shirt", "blouse")),
    "t-shirt": (("tshirt", "t-shirt", "tee"), ("t-shirt", "tee")),
    "top": (("top",), ("top", "blouse", "shirt", "tee")),
    "dress": (("dress", "frock", "maxi"), ("dress", "frock", "maxi")),
    "gown": (("gown", "anarkali"), ("gown", "anarkali")),
    "saree": (("saree", "sari", "saari"), ("saree", "sari")),
    "lehenga": (("lehenga", "lehnga", "lengha"), ("lehenga",)),
    "abaya": (("abaya",), ("abaya",)),
    "hijab": (("hijab", "scarf", "stole"), ("hijab", "scarf", "stole")),
    "dupatta": (("dupatta", "chunri", "chunni"), ("dupatta",)),
    "jacket": (("jacket", "coat", "blazer"), ("jacket", "coat", "blazer", "outerwear")),
    "cardigan": (("cardigan", "shrug"), ("cardigan", "shrug", "outerwear")),
    "sweater": (("sweater", "jumper", "pullover"), ("sweater", "jumper", "pullover")),
    "hoodie": (("hoodie", "sweatshirt"), ("hoodie", "sweatshirt")),
    "waistcoat": (("waistcoat", "vest"), ("waistcoat", "vest")),
    "sherwani": (("sherwani",), ("sherwani",)),
    "shoes": (("shoes", "shoe", "sneakers", "sneaker", "heels", "sandals", "khussa", "kolhapuri"), ("shoe", "sneaker", "heel", "sandal", "khussa", "boot")),
    "bag": (("bag", "purse", "clutch", "handbag"), ("bag", "purse", "clutch")),
}

NEGATIONS = ("no", "not", "without", "nahi", "nahin", "nai", "mat", "bina", "dont", "don't", "avoid", "except")
DRESSY_WORDS = ("fancy", "elegant", "formal", "heavy", "bhari", "shiny", "glam", "glamorous", "classy", "dressy", "party wear", "festive", "sparkly", "embroidered")
SIMPLE_WORDS = ("simple", "sada", "saada", "casual", "comfy", "comfortable", "light", "halka", "relaxed", "chill", "plain", "minimal", "basic")
DESI_WORDS = ("desi", "eastern", "traditional", "ethnic", "shalwar kameez", "pakistani", "indian")
WESTERN_WORDS = ("western", "english")


@dataclass
class StyleRequest:
    text: str
    occasion: str | None = None  # passed to the recommender
    occasion_label: str | None = None  # "a mehndi"
    colours: list[str] = field(default_factory=list)
    avoid_colours: list[str] = field(default_factory=list)
    pieces: list[str] = field(default_factory=list)
    avoid_pieces: list[str] = field(default_factory=list)
    vibe: str | None = None  # "dressy" / "simple"
    style: str | None = None  # "desi" / "western"

    def chips(self) -> list[str]:
        chips: list[str] = []
        if self.occasion_label:
            chips.append(self.occasion_label.removeprefix("a ").capitalize())
        if self.style:
            chips.append(self.style.capitalize())
        if self.vibe:
            chips.append("Dressy" if self.vibe == "dressy" else "Simple")
        chips += [f"{c.capitalize()}" for c in self.colours]
        chips += [p.capitalize() for p in self.pieces]
        chips += [f"No {x}" for x in self.avoid_colours + self.avoid_pieces]
        return chips


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z][a-z'\-]*", text.lower())


def _has(text: str, words: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)


def _negated(tokens: list[str], index: int) -> bool:
    """'no jeans', 'jeans nahi', 'without jeans', 'jeans mat'."""
    before = tokens[max(0, index - 2):index]
    after = tokens[index + 1:index + 3]
    return any(t in NEGATIONS for t in before) or any(t in ("nahi", "nahin", "nai", "mat") for t in after)


def parse_request(text: str) -> StyleRequest:
    clean = " ".join(text.lower().split())
    request = StyleRequest(text=text.strip())
    for words, occasion, label in OCCASION_WORDS:
        if _has(clean, words):
            request.occasion, request.occasion_label = occasion, label
            break
    tokens = _tokens(clean)
    for index, token in enumerate(tokens):
        for colour, words in COLOUR_WORDS.items():
            if token in words:
                target = request.avoid_colours if _negated(tokens, index) else request.colours
                if colour not in target:
                    target.append(colour)
        for piece, (said, _) in PIECE_WORDS.items():
            if token in said or (token.endswith("s") and token[:-1] in said):
                target = request.avoid_pieces if _negated(tokens, index) else request.pieces
                if piece not in target:
                    target.append(piece)
    if _has(clean, DRESSY_WORDS):
        request.vibe = "dressy"
    if _has(clean, SIMPLE_WORDS):
        request.vibe = "simple"
    if _has(clean, DESI_WORDS):
        request.style = "desi"
    elif _has(clean, WESTERN_WORDS):
        request.style = "western"
    if request.occasion is None:
        # Unknown event: let CLIP match the user's own words.
        request.occasion = " ".join(clean.split()[:8])[:50] or None
    return request


def _item_text(item) -> str:
    return f"{item.label} {item.category_name} {item.model_label or ''}".lower()


def _matches_piece(item, piece: str) -> bool:
    return any(word in _item_text(item) for word in PIECE_WORDS[piece][1])


def _matches_colour(item, colour: str) -> bool:
    name = (item.color_name or "").lower()
    return any(word in name for word in COLOUR_WORDS[colour]) or colour in name


def missing_pieces(request: StyleRequest, items) -> list[str]:
    return [p for p in request.pieces if not any(_matches_piece(i, p) for i in items)]


def rerank(entries: list[dict], items_by_id: dict, request: StyleRequest, limit: int = 5) -> list[dict]:
    """Apply the user's wishes on top of the recommender's ranking."""
    wanted = [p for p in request.pieces if any(_matches_piece(i, p) for i in items_by_id.values())]
    scored = []
    for entry in entries:
        items = [items_by_id[i] for i in entry["item_ids"] if i in items_by_id]
        if any(_matches_piece(i, p) for i in items for p in request.avoid_pieces):
            continue
        if any(_matches_colour(i, c) for i in items for c in request.avoid_colours):
            continue
        if wanted and not all(any(_matches_piece(i, p) for i in items) for p in wanted):
            continue
        score = float(entry["rank_score"])
        reasons = list(entry.get("reasons", []))
        hits = [c for c in request.colours if any(_matches_colour(i, c) for i in items)]
        if hits:
            score += 0.3 * len(hits)
            reasons.insert(0, f"Has the {', '.join(hits)} you asked for.")
        if request.style:
            score += 0.3 if entry.get("style") == request.style else -0.3
        if request.vibe and items:
            formality = sum(i.formality for i in items) / len(items)
            score += 0.15 * (formality - 1) if request.vibe == "dressy" else 0.15 * (1 - formality)
        scored.append({**entry, "rank_score": score, "reasons": reasons})
    scored.sort(key=lambda e: e["rank_score"], reverse=True)
    return scored[:limit]


def build_reply(request: StyleRequest, count: int, missing: list[str]) -> str:
    if count == 0:
        if missing:
            return (
                f"I couldn't find {', '.join(missing)} in your wardrobe. "
                "Add a photo of it, or ask without it."
            )
        return "I couldn't put together a look for that from your wardrobe yet. Try adding a few more pieces."
    parts = [f"Here {'is' if count == 1 else 'are'} {count} look{'s' if count != 1 else ''}"]
    if request.occasion_label:
        parts.append(f"for {request.occasion_label}")
    details = []
    if request.pieces:
        details.append(f"with your {', '.join(p for p in request.pieces if p not in missing)}" if [p for p in request.pieces if p not in missing] else "")
    if request.colours:
        details.append(f"in {' / '.join(request.colours)}")
    if request.vibe:
        details.append("kept simple" if request.vibe == "simple" else "on the dressy side")
    if request.avoid_pieces or request.avoid_colours:
        details.append("without " + ", ".join(request.avoid_pieces + request.avoid_colours))
    reply = " ".join(parts) + (" " + ", ".join(d for d in details if d) if any(details) else "") + "."
    if missing:
        reply += f" (I couldn't find {', '.join(missing)} in your wardrobe, so those are left out.)"
    return reply
