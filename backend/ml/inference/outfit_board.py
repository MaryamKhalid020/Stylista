"""Outfit board: a clean flat-lay collage of the user's own garments
(Pinterest / Polyvore style). Pieces never have to line up with a body, so
photos taken from different angles still look tidy together.

Layout: the main pieces (top + bottom, or a dress) fill a large left column,
smaller pieces (layer, hijab/dupatta, bag, shoes) stack in a right column.
"""
from __future__ import annotations

from PIL import Image, ImageFilter

from inference.outfit_composer import slot_for

BOARD_W, BOARD_H = 900, 1200
MARGIN = 44
BACKGROUND = (246, 242, 236)
SIDE_ORDER = ["hijab", "dupatta", "layer", "accessory", "bag", "shoes"]
SIDE_WEIGHT = {"layer": 3.0, "dupatta": 2.4, "hijab": 2.0, "accessory": 1.0, "bag": 1.5, "shoes": 1.2}
MAX_UPSCALE = 2.5


def _tight(image: Image.Image) -> Image.Image:
    image = image.convert("RGBA")
    box = image.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    return image.crop(box) if box else image


def _fit(image: Image.Image, width: int, height: int) -> Image.Image:
    scale = min(width / image.width, height / image.height, MAX_UPSCALE)
    size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
    return image.resize(size, Image.LANCZOS)


def _paste(canvas: Image.Image, piece: Image.Image, box, valign: str = "center") -> None:
    x0, y0, x1, y1 = box
    fitted = _fit(piece, x1 - x0, y1 - y0)
    x = x0 + (x1 - x0 - fitted.width) // 2
    if valign == "bottom":
        y = y1 - fitted.height
    elif valign == "top":
        y = y0
    else:
        y = y0 + (y1 - y0 - fitted.height) // 2
    # Soft drop shadow so pieces sit on the board instead of floating.
    alpha = fitted.getchannel("A")
    shadow = Image.new("RGBA", fitted.size, (60, 45, 35, 0))
    shadow.putalpha(alpha.point(lambda v: int(v * 0.22)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    canvas.alpha_composite(shadow, (x + 6, y + 10))
    canvas.alpha_composite(fitted, (x, y))


def compose_board(pieces: list[tuple[str, Image.Image]]) -> Image.Image:
    """pieces: (category name, RGBA cut-out) -> RGB board image."""
    canvas = Image.new("RGBA", (BOARD_W, BOARD_H), BACKGROUND + (255,))
    tops, bottoms, bodies, side = [], [], [], []
    for category, image in pieces:
        slot = slot_for(category)
        image = _tight(image)
        if slot == "body":
            bodies.append(image)
        elif slot in ("top", "longTop"):
            tops.append((slot, image))
        elif slot == "bottom":
            bottoms.append(image)
        else:
            side.append((slot, image))

    # Main column: one dress, or one top + one bottom; extras move to the side.
    main_body = bodies[0] if bodies else None
    main_top = tops[0] if tops else None
    main_bottom = bottoms[0] if bottoms else None
    if main_body is not None:
        side += [("layer", image) for _, image in tops]
        side += [("accessory", image) for image in bottoms]
        main_top = main_bottom = None
    else:
        side += [("layer", image) for _, image in tops[1:]]
    side += [("accessory", image) for image in bodies[1:]]
    side += [("accessory", image) for image in bottoms[1:]]
    if main_body is None and main_top is None and main_bottom is None and side:
        slot, image = side.pop(0)  # e.g. only a jacket: make it the hero
        main_top = (slot, image)

    left, right = MARGIN, BOARD_W - MARGIN
    if side:
        right = int(BOARD_W * 0.62)
    top_y, bottom_y = MARGIN, BOARD_H - MARGIN

    if side:
        side.sort(key=lambda entry: SIDE_ORDER.index(entry[0]) if entry[0] in SIDE_ORDER else 3)
        gap = 22
        x0, x1 = right + 24, BOARD_W - MARGIN
        weights = [SIDE_WEIGHT.get(slot, 1.2) for slot, _ in side]
        usable = (bottom_y - top_y) - gap * (len(side) - 1)
        y = top_y
        for (slot, image), weight in zip(side, weights):
            height = int(usable * weight / sum(weights))
            _paste(canvas, image, (x0, y, x1, y + height))
            y += height + gap

    if main_body is not None:
        _paste(canvas, main_body, (left, top_y, right, bottom_y))
    else:
        height = bottom_y - top_y
        if main_top is not None and main_bottom is not None:
            long_top = main_top[0] == "longTop"
            split = 0.50 if long_top else 0.43
            # A little overlap: the top sits over the waistband, as if tucked/worn.
            top_box = (left, top_y, right, top_y + int(height * split))
            bottom_box = (left + 30, top_y + int(height * (split - 0.04)), right - 30, bottom_y)
            _paste(canvas, main_bottom, bottom_box, valign="top")
            _paste(canvas, main_top[1], top_box, valign="bottom")
        elif main_top is not None:
            _paste(canvas, main_top[1], (left, top_y, right, bottom_y))
        elif main_bottom is not None:
            _paste(canvas, main_bottom, (left, top_y, right, bottom_y))

    return canvas.convert("RGB")
