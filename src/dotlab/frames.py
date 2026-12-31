"""The frames a picture can be put in: an instant photo, a strip of film, an old TV, a VHS recording.

A frame is black and white line art as big as the picture's box, drawn from the box's shorter side, so it is the same on a
small sticker and on a poster. The picture shows through its window; the rest of the frame covers it. Like the shapes, it
is drawn without Pillow's own circles and polygons, whose dots differ between versions. To add one: name it in
`spec.FRAMES`, give it a window in `_WINDOWS`, a `_draw_...` in `_DRAWN` and, if needed, a label in `form.LABELS`.
"""
from __future__ import annotations

import functools
import random
from typing import NamedTuple

from PIL import Image, ImageChops

from .shapes import fill, rounded_box

SMALLEST = 40  # the shortest side a frame still makes sense on, in dots; a smaller picture goes without
THINNEST = 12  # on a poster of only the picture it can get smaller than on the label: under this there is nothing to draw


class Art(NamedTuple):
    ink: Image.Image  # the frame, black and white
    cover: Image.Image  # 255 where it covers the picture
    solid: Image.Image | None  # 255 where the framed picture covers what is under it (None: everywhere)


# name -> what the frame takes at the left, top, right and bottom, as shares of the shorter side
_WINDOWS = {
    "instant": (0.07, 0.07, 0.07, 0.21),
    "film": (0.03, 0.15, 0.03, 0.15),
    "tv": (0.10, 0.23, 0.10, 0.17),
    "vhs": (0, 0, 0, 0),
}

CROPPING = tuple(name for name, shares in _WINDOWS.items() if any(shares))  # the picture is cut to their window


def window(name: str, size: tuple[int, int], on_label: tuple[int, int] | None = None) -> tuple[int, int, int, int] | None:
    """Where the picture goes in a frame of `size` dots: (x, y, width, height). None for no frame.
    `on_label`: on a poster, the size the picture has on the label: one too small for a frame there has none here either."""
    side = min(size)
    if name not in _WINDOWS or min(on_label or size) < SMALLEST or side < THINNEST:
        return None
    left, top, right, bottom = (round(share * side) for share in _WINDOWS[name])
    return left, top, size[0] - left - right, size[1] - top - bottom


# --- drawing ---------------------------------------------------------------------------------------------------------


class _Sheet:
    """The frame being drawn: `box` and `shape` put black (0) or white (255) on it, over the picture."""

    def __init__(self, size: tuple[int, int], on_label: tuple[int, int]):
        self.size = size
        self.on_label = on_label  # (another size only on a poster)
        self.unit = min(size)
        self.ink, self.cover = Image.new("L", size, 255), Image.new("L", size, 0)

    def line(self) -> int:  # the thickness of a thin line: 2 dots on a whole label
        return max(1, round(self.unit / 110))

    def box(self, x: float, y: float, w: float, h: float, tone: int) -> None:
        at = (max(0, round(x)), max(0, round(y)), min(self.size[0], round(x + w)), min(self.size[1], round(y + h)))
        if at[2] > at[0] and at[3] > at[1]:
            self.ink.paste(tone, at)
            self.cover.paste(255, at)

    def shape(self, points, tone: int) -> None:
        self.stamp(fill(points, self.size), (0, 0), tone)

    def stamp(self, mask: Image.Image, at: tuple[int, int], tone: int) -> None:
        self.ink.paste(tone, at, mask)
        self.cover.paste(255, at, mask)

    def open(self, mask: Image.Image, at: tuple[int, int] = (0, 0)) -> None:
        """The picture shows inside `mask`; behind it is white, for a picture that is cut to a shape or see-through."""
        self.ink.paste(255, at, mask)
        self.cover.paste(0, at, mask)


def _draw_instant(s: _Sheet, at) -> None:
    (w, h), (x, y, pw, ph), line = s.size, at, s.line()
    s.box(0, 0, w, h, 0)
    s.box(line, line, w - 2 * line, h - 2 * line, 255)
    s.box(x - line, y - line, pw + 2 * line, ph + 2 * line, 0)  # a thin edge, so a pale photo still ends somewhere
    s.open(Image.new("L", (pw, ph), 255), (x, y))


def _draw_film(s: _Sheet, at) -> None:
    (w, h), (x, y, pw, ph) = s.size, at
    s.box(0, 0, w, h, 0)
    count = max(3, round(w / (0.14 * s.unit)))
    wide, high = 0.075 * s.unit, 0.09 * s.unit
    for i in range(count):
        left = (i + 0.5) * w / count - wide / 2
        for top in ((y - high) / 2, h - (y + high) / 2):
            s.shape(rounded_box(left, top, wide, high, 0.25), 255)
    s.open(Image.new("L", (pw, ph), 255), (x, y))


def _draw_tv(s: _Sheet, at) -> None:
    (w, h), (x, y, pw, ph), u, line = s.size, at, s.unit, s.line()
    top = 0.14 * u  # the cabinet starts here; the aerial is above it
    for tip in (-0.2, 0.2):  # the aerial: two rods from the middle, a knob on each
        cx, half = w / 2, 1.2 * line
        s.shape([(cx - half, top + line), (cx + tip * u - half, 0.03 * u), (cx + tip * u + half, 0.03 * u), (cx + half, top + line)], 0)
        s.shape(rounded_box(cx + tip * u - 0.022 * u, 0.005 * u, 0.044 * u, 0.044 * u, 0.5), 0)
    s.shape(rounded_box(0, top, w, h - top, 0.12), 0)
    s.shape(rounded_box(line, top + line, w - 2 * line, h - top - 2 * line, 0.11), 255)
    rim = 0.03 * u
    s.shape(rounded_box(x - rim, y - rim, pw + 2 * rim, ph + 2 * rim, 0.17), 0)
    screen = fill(rounded_box(x, y, pw, ph, 0.14), s.size)
    s.open(screen)
    step = max(4, round(u / 45))  # the screen's lines: white, so a dark picture shows them and its dots stay dots
    lines = Image.new("L", s.size, 0)
    for row in range(y, y + ph, step):
        lines.paste(255, (x, row, x + pw, row + max(1, step // 4)))
    s.stamp(ImageChops.darker(lines, screen), (0, 0), 255)
    strip = y + ph + rim  # under the screen: a speaker and two knobs
    middle, high = (strip + h - line) / 2, 0.05 * u
    for i in range(7):
        s.box(x + rim + i * 0.032 * u, middle - high / 2, max(1, 0.014 * u), high, 0)
    for i in range(2):
        s.shape(rounded_box(x + pw - rim - (0.07 + 0.09 * i) * u, middle - 0.03 * u, 0.06 * u, 0.06 * u, 0.5), 0)


# 5 x 7 letters, as on a video recorder's screen: each row's dots as five bits
_GLYPHS = {
    "P": (30, 17, 17, 30, 16, 16, 16), "L": (16, 16, 16, 16, 16, 16, 31), "A": (14, 17, 17, 31, 17, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4), "S": (15, 16, 16, 14, 1, 1, 30), "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14), "2": (14, 17, 1, 6, 8, 16, 31), "7": (31, 1, 2, 4, 8, 8, 8),
    ":": (0, 4, 0, 0, 0, 4, 0), " ": (0,) * 7, ">": (8, 12, 14, 15, 14, 12, 8),
}


def _write(s: _Sheet, words: str, x: int, y: int, scale: int, right: bool = False) -> None:
    """White letters with a black edge, readable over any picture."""
    small = Image.new("L", (6 * len(words) + 1, 9), 0)
    for i, letter in enumerate(words):
        for row, bits in enumerate(_GLYPHS[letter]):
            for column in range(5):
                if bits >> (4 - column) & 1:
                    small.putpixel((1 + 6 * i + column, 1 + row), 255)
    edge = small
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            moved = Image.new("L", small.size, 0)
            moved.paste(small, (dx, dy))
            edge = ImageChops.lighter(edge, moved)
    if right:
        x -= small.width * scale
    for mask, tone in ((edge, 0), (small, 255)):
        s.stamp(mask.resize((mask.width * scale, mask.height * scale), Image.Resampling.NEAREST), (x, y), tone)


def _draw_vhs(s: _Sheet, at) -> None:
    (w, h), u = s.size, s.unit
    rng = random.Random(1977)  # always the same noise
    thick = max(1, round(u / 110))
    for _ in range(round(70 * w / u)):  # the tracking noise: a band of torn lines
        x, y = rng.random() * w * 1.1 - 0.1 * w, h * (0.70 + 0.07 * rng.random())
        s.box(x, y, (0.03 + 0.16 * rng.random()) * u, thick, 0 if rng.random() < 0.35 else 255)
    scale, margin = max(1, round(u / 95)), round(0.05 * u)
    _write(s, "PLAY >", margin, margin, scale)
    counter = "SP 0:12:07"
    def fits(size: tuple[int, int]) -> bool:
        side = min(size)
        return (6 * len(counter) + 1) * max(1, round(side / 95)) + 2 * round(0.05 * side) <= size[0]
    if fits(s.on_label) and fits(s.size):
        _write(s, counter, w - margin, h - margin - 9 * scale, scale, right=True)


_DRAWN = {"instant": _draw_instant, "film": _draw_film, "tv": _draw_tv, "vhs": _draw_vhs}


@functools.lru_cache(maxsize=16)
def draw(name: str, size: tuple[int, int], on_label: tuple[int, int] | None = None) -> Art:
    """The frame `name` at `size` dots (only for a size `window` accepts). The images are shared: never modify them."""
    sheet, at = _Sheet(size, on_label or size), window(name, size, on_label)
    _DRAWN[name](sheet, at)
    solid = None
    if name == "tv":  # what is round the cabinet and its aerial is see-through
        solid = sheet.cover.copy()
        solid.paste(255, (at[0], at[1], at[0] + at[2], at[1] + at[3]))
    return Art(sheet.ink, sheet.cover, solid)
