"""Poster mode: one picture across several stickers.

A poster is only a list of ordinary labels. Each holds the same picture layer with a box as big as the whole poster,
moved so that this sticker's part lands on it: what `render` already does for a zoomed picture, so every look (dither,
invert, remove background, turn...) works and a client prints the stickers one by one like any other label.

With marks, neighbours overlap: the last OVERLAP dots before a seam are printed on both stickers, and two ticks at the
seam say where the edge of the next sticker goes. The next one is stuck over that strip, which hides the ticks.
"""
from __future__ import annotations

from dataclasses import replace

from PIL import Image, ImageDraw

from . import doodle, layers
from .protocol import auto_density
from .render import render, to_bitmap
from .spec import SH, W, LabelSpec

MOST = layers.PICTURE_ZOOM  # stickers each way: a picture's box can't be bigger than this many labels
SIZES = tuple((cols, rows) for rows in range(1, MOST + 1) for cols in range(1, MOST + 1) if cols * rows > 1)
DEFAULT_SIZE = (2, 2)
OVERLAP = 16  # dots (2 mm) two neighbours share when there are marks
TICK = 10  # how long a mark is, in dots
DOTS_PER_MM = 8


def size(cols: int, rows: int, marks: bool = True) -> tuple[int, int]:
    """The assembled poster in dots."""
    shared = OVERLAP if marks else 0
    return cols * W - (cols - 1) * shared, rows * SH - (rows - 1) * shared


def size_name(cols: int, rows: int) -> str:
    width, height = (side / DOTS_PER_MM / 10 for side in size(cols, rows))
    return f"{cols} \u00d7 {rows} ({cols * rows} stickers, about {width:.0f} \u00d7 {height:.0f} cm)"


def _marks(right: bool, below: bool) -> str:
    """The ticks of a sticker with a neighbour to the right and/or below, as a doodle (black, with white ink beside it so
    they show on a dark picture). Every dot is inside the strip the neighbour covers."""
    ink = Image.new("L", (W, SH), 0)
    draw = ImageDraw.Draw(ink)
    x, y = W - OVERLAP, SH - OVERLAP
    for level, at in ((doodle.BLACK, 0), (doodle.WHITE, 2)):  # each two dots wide
        if right:
            for top in (0, SH - TICK):
                draw.rectangle((x + at, top, x + at + 1, top + TICK - 1), fill=level)
        if below:
            for left in (0, W - TICK):
                draw.rectangle((left, y + at, left + TICK - 1, y + at + 1), fill=level)
    return doodle.encode(ink)


def tiles(label: LabelSpec, cols: int, rows: int, fit: str = "cover", marks: bool = True) -> tuple[list[LabelSpec], bytes]:
    """The stickers of a poster of the label's top visible picture, row by row from the top left, and their pixels: W x SH
    bytes each (0 = black, 255 = white), one sticker after another. ValueError when there is no picture or no such size."""
    if (cols, rows) not in SIZES:
        raise ValueError(f"A poster can be up to {MOST} \u00d7 {MOST} stickers.")
    pictures = [p for p in layers.parse(label.layers) if p.t == "image" and p.path and not p.hidden]
    if not pictures:
        raise ValueError("Add a picture first: a poster is one picture across several stickers.")
    width, height = size(cols, rows, marks)
    shared = OVERLAP if marks else 0
    stickers, bitmaps = [], []
    for row in range(rows):
        for col in range(cols):
            part = replace(pictures[-1], x=-col * (W - shared), y=-row * (SH - shared), w=width, h=height, fit=fit)
            sticker = LabelSpec(layers=layers.encode([part]), density=label.density,
                                doodle=_marks(col < cols - 1, row < rows - 1) if marks else "")
            stickers.append(sticker)
            bitmaps.append(to_bitmap(render(sticker)))
    if label.density < 0:  # one darkness for all: chosen per sticker, a dark part and a light part would not match (the gap rows count, as in protocol.tspl)
        density = auto_density(b"".join(b.tobytes() for b in bitmaps))
        stickers = [replace(s, density=density) for s in stickers]
    return stickers, b"".join(b.crop((0, 0, W, SH)).convert("L").tobytes() for b in bitmaps)
