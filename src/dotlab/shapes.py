"""The shapes a picture can be cut to: a heart, a star, torn paper...

Each is an outline (a closed list of points) stretched over the picture, filled here dot by dot rather than by Pillow,
whose polygon edges changed between versions: the same dots everywhere, the browser included. To add one: name it in
`spec.SHAPES`, give it an outline in `_OUTLINES` and, if needed, a label in `form.LABELS`.
"""
from __future__ import annotations

import functools
import math
import random

from PIL import Image

CURVE = 96  # points along a whole curved outline


def _polar(count: int, radius=lambda i: 1.0) -> list[tuple[float, float]]:
    """`count` points round the centre, clockwise from the top, each `radius(i)` of the way out, in a 1 x 1 box."""
    turns = [(2 * math.pi * i / count, radius(i)) for i in range(count)]
    return [(0.5 + 0.5 * r * math.sin(a), 0.5 - 0.5 * r * math.cos(a)) for a, r in turns]


def _filling(points) -> list[tuple[float, float]]:
    """The points stretched so they touch all four sides of the 1 x 1 box (a five-pointed star doesn't by itself)."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    left, top, wide, high = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    return [((x - left) / wide, (y - top) / high) for x, y in points]


def _heart(w: int, h: int):
    turns = [2 * math.pi * i / CURVE for i in range(CURVE)]
    return _filling([(16 * math.sin(a) ** 3, -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)))
                     for a in turns])


def _rounded(w: int, h: int, corner: float = 0.16):
    r = corner * min(w, h)  # the corners are round, not oval, whatever the picture's shape
    points = []
    for quarter, (cx, cy) in enumerate(((w - r, r), (w - r, h - r), (r, h - r), (r, r))):  # clockwise from the top right
        for step in range(13):
            a = math.pi / 2 * (quarter + step / 12)
            points.append(((cx + r * math.sin(a)) / w, (cy - r * math.cos(a)) / h))
    return points


def rounded_box(x: float, y: float, w: float, h: float, corner: float) -> list[tuple[float, float]]:
    """The outline of a box with round corners (`corner`: their radius, as a share of the shorter side), in dots."""
    return [(x + px * w, y + py * h) for px, py in _rounded(w, h, corner)]


def _arch(w: int, h: int):
    rise = min(0.5, w / 2 / h)  # a half circle on top, flatter only when the picture is too wide for one
    curve = [math.pi * i / (CURVE // 2) for i in range(CURVE // 2 + 1)]
    return [(0.5 - 0.5 * math.cos(a), rise - rise * math.sin(a)) for a in curve] + [(1, 1), (0, 1)]


def _torn(w: int, h: int):
    rng = random.Random(83)  # always the same tear
    deep = 0.07 * min(w, h)

    def side(count: int) -> list[tuple[float, float]]:  # (how far along, how deep the tear is there), without the corner
        return [((i + 0.6 * rng.random()) / count, deep * rng.random()) for i in range(count)]
    return ([(at, d / h) for at, d in side(34)] + [(1 - d / w, at) for at, d in side(22)]
            + [(1 - at, 1 - d / h) for at, d in side(34)] + [(d / w, 1 - at) for at, d in side(22)])


_OUTLINES = {  # name -> the outline for a picture of w x h dots, in a 1 x 1 box
    "rounded": _rounded,
    "oval": lambda w, h: _polar(CURVE),
    "arch": _arch,
    "heart": _heart,
    "star": lambda w, h: _filling(_polar(10, lambda i: 0.45 if i % 2 else 1)),
    "sparkle": lambda w, h: _polar(8, lambda i: 0.3 if i % 2 else 1),
    "burst": lambda w, h: _polar(40, lambda i: 0.84 if i % 2 else 1),
    "hexagon": lambda w, h: [(0.25, 0), (0.75, 0), (1, 0.5), (0.75, 1), (0.25, 1), (0, 0.5)],
    "diamond": lambda w, h: _polar(4),
    "torn": _torn,
}


def fill(points, size: tuple[int, int]) -> Image.Image:
    """255 inside a closed outline (points in dots) and 0 outside: a dot is in when its middle is."""
    w, h = size
    crossings: list[list[float]] = [[] for _ in range(h)]  # per row of dots: where the outline crosses its middle
    for (xa, ya), (xb, yb) in zip(points, points[1:] + points[:1]):
        if ya > yb:
            xa, ya, xb, yb = xb, yb, xa, ya
        for row in range(max(0, math.ceil(ya - 0.5)), min(h, math.ceil(yb - 0.5))):
            crossings[row].append(xa + (row + 0.5 - ya) * (xb - xa) / (yb - ya))
    dots = bytearray(w * h)
    for row, found in enumerate(crossings):
        found.sort()
        for start, end in zip(found[::2], found[1::2]):
            a, b = (min(w, max(0, math.ceil(x - 0.5))) for x in (start, end))
            dots[row * w + a:row * w + b] = b"\xff" * (b - a)
    return Image.frombytes("L", size, bytes(dots))


@functools.lru_cache(maxsize=32)
def mask(name: str, size: tuple[int, int]) -> Image.Image | None:
    """255 inside the shape and 0 outside, `size` dots; None for "none" or a name that doesn't exist. The image is
    shared: never modify it."""
    if name not in _OUTLINES:
        return None
    w, h = size
    return fill([(x * w, y * h) for x, y in _OUTLINES[name](w, h)], size)
