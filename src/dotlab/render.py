"""Draw a LabelSpec onto a 384x240 grayscale canvas. Everything stays inside the top SH rows."""
from __future__ import annotations

import functools
from dataclasses import replace
import math
import random
import shutil
import subprocess

import qrcode
from fontTools.ttLib import TTFont
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, UnidentifiedImageError

from . import doodle, emoji, layers, stickers
from . import fonts as bundled_fonts
from . import imaging
from .spec import (
    ALIGNMENTS,
    BACKGROUNDS,
    BORDER_STYLES,
    EFFECTS,
    H,
    IMAGE_LAYOUTS,
    MARGIN,
    SH,
    VALIGNMENTS,
    W,
    LEGACY,
    LabelSpec,
)

FALLBACK_FONT_PATHS = (str(bundled_fonts.FONT_DIR / "DejaVuSans-Bold.ttf"),)
BACKGROUND_FONTS = {"matrix": "DejaVu Sans Mono"}  # backgrounds that draw text, with the (bundled) font they use
HAS_FONTCONFIG = shutil.which("fc-match") is not None  # Linux; Windows/macOS use only the bundled fonts
ITALIC_SHEAR = 0.25
BAR_H = 14
TILE_BACKGROUNDS = {  # backgrounds that are just a doodle ink tile repeated
    "bricks": "bricks", "waves": "waves", "zigzag": "zigzag", "diamonds": "diamonds", "rings": "rings",
    "crosshatch": "crosshatch",
}
MAX_FONT_SIZE = 120
# Space a border takes from the edge of the frame; text keeps this much distance plus a gap.
BORDER_INSET = {
    "solid": 3, "double": 9, "dotted": 6, "checker": 8, "bevel": 9, "marquee": 15,
    "chamfer": 10, "brackets": 7, "ticks": 9,
}


class PrinterError(Exception):
    pass


# --- fonts -------------------------------------------------------------------------------------------------------


@functools.cache
def font_path(family: str, bold: bool, italic: bool = False) -> tuple[str, bool]:
    """(file, has_native_slant): a bundled font if the family is one of ours, else fontconfig (which falls back
    for unknown names)."""
    bundled = bundled_fonts.bundled_font(family)
    if bundled:
        return bundled.pick(bold, italic)
    if not HAS_FONTCONFIG:
        return bundled_fonts.bundled_font("DejaVu Sans").pick(bold, italic)
    style = ("bold" if bold else "regular") + (":italic" if italic else "")
    try:
        out = subprocess.run(
            ["fc-match", "-f", "%{file}|%{slant}", f"{family}:{style}"],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip()
        path, _, slant = out.partition("|")
        if path:
            return path, slant.isdigit() and int(slant) > 0
    except (OSError, subprocess.SubprocessError):
        pass
    return bundled_fonts.bundled_font("DejaVu Sans").pick(bold, italic)


@functools.cache
def list_font_families() -> list[str]:
    """Installed font families that cover English, as fontconfig names them (what font_path resolves against)."""
    if not HAS_FONTCONFIG:
        return []
    try:
        out = subprocess.run(
            ["fc-list", ":lang=en", "family"], capture_output=True, text=True, timeout=15, check=True
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    families = {line.split(",")[0].strip() for line in out.splitlines()}
    # macOS lists hidden internal families (".SF NS", ".Aqua Kana"); users can't sensibly pick those
    return sorted((f for f in families if f and not f.startswith(".")), key=str.casefold)


def _apply_weight(font: ImageFont.FreeTypeFont, bold: bool) -> None:
    """Variable fonts load at their default instance, so the bold toggle must set the weight axis itself."""
    try:
        axes = font.get_variation_axes()
    except (OSError, AttributeError):  # static font
        return
    target = 700 if bold else 400
    values = []
    for axis in axes:
        name = axis["name"].decode(errors="ignore") if isinstance(axis["name"], bytes) else str(axis["name"])
        if name.lower() == "weight":
            values.append(min(max(target, axis["minimum"]), axis["maximum"]))
        else:
            values.append(axis["default"])
    try:
        font.set_variation_by_axes(values)
    except OSError:
        pass


def _font(path: str, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for candidate in (path, *FALLBACK_FONT_PATHS):
        try:
            # BASIC layout on purpose: Raqm (when this Pillow has it) kerns differently and draws some fonts heavier, so
            # labels would depend on how each machine's Pillow was built, and the web build (Pyodide: no Raqm) would
            # print differently from the desktop.
            font = ImageFont.truetype(candidate, size, layout_engine=ImageFont.Layout.BASIC)
        except OSError:
            continue
        _apply_weight(font, bold)
        return font
    raise PrinterError(f"cannot load font {path!r}")


@functools.cache
def _cmap(path: str) -> frozenset[int] | None:
    try:
        return frozenset(TTFont(path, lazy=True, fontNumber=0).getBestCmap() or ())
    except Exception:  # fontTools raises many types for odd files; unreadable means "assume covered"
        return None


def covers(path: str, ch: str) -> bool:
    """Does the font file have a glyph for this character?"""
    cmap = _cmap(path)
    return cmap is None or ord(ch) in cmap


class _FontSet:
    """A primary font plus fallbacks for the glyphs it lacks (Pillow has no per-glyph fallback): Cyrillic from a font of
    the primary's own style (`fonts.CYRILLIC_FALLBACK`), emoji from the emoji font, everything else (Japanese first of
    all) from FALLBACK_JA."""

    def __init__(self, path: str, size: int, bold: bool) -> None:
        self.path, self.size, self.bold = path, size, bold
        self.primary = _font(path, size, bold)
        self._fallback_path = bundled_fonts.FALLBACK_JA.pick(bold, False)[0]
        self._cyrillic_path = bundled_fonts.cyrillic_fallback(path, bold)
        self._loaded: dict[str, ImageFont.FreeTypeFont] = {}

    def _load(self, path: str, scale: float = 1) -> ImageFont.FreeTypeFont:
        if path not in self._loaded:
            self._loaded[path] = _font(path, max(1, round(self.size * scale)), self.bold)
        return self._loaded[path]

    def emoji(self) -> ImageFont.FreeTypeFont:
        return self._load(emoji.FONT_PATH, emoji.SCALE)

    def pick(self, ch: str) -> ImageFont.FreeTypeFont:
        if emoji.is_always_emoji(ch):
            return self.emoji()
        if self._cyrillic_path and bundled_fonts.is_cyrillic(ch) and covers(self._cyrillic_path, ch):
            return self._load(self._cyrillic_path)  # (before the primary's own: a font with part of it borrows all)
        if ch.isspace() or covers(self.path, ch):
            return self.primary
        if covers(self._fallback_path, ch):
            return self._load(self._fallback_path)
        if emoji.is_emoji(ch):
            return self.emoji()
        return self.primary  # nothing has it: let the primary draw its own missing-glyph box


# --- text --------------------------------------------------------------------------------------------------------


def _checker(w: int, h: int) -> Image.Image:
    even = bytes([255, 0] * (w // 2 + 1))[:w]
    odd = bytes([0, 255] * (w // 2 + 1))[:w]
    return Image.frombytes("L", (w, h), b"".join(even if y % 2 == 0 else odd for y in range(h)))


def _dots(w: int, h: int) -> Image.Image:
    """25% coverage: every other pixel on every other row (a light dither, used for glow)."""
    even = bytes([255, 0] * (w // 2 + 1))[:w]
    blank = bytes(w)
    return Image.frombytes("L", (w, h), b"".join(even if y % 2 == 0 else blank for y in range(h)))


def _runs(fs: _FontSet, line: str) -> list[list]:
    """Split a line into [text, font] runs so each glyph is drawn by a font that has it."""
    runs: list[list] = []
    for ch, as_emoji in emoji.split(line):
        font = fs.emoji() if as_emoji else fs.pick(ch)
        if runs and runs[-1][1] is font:
            runs[-1][0] += ch
        else:
            runs.append([ch, font])
    return runs


def _layout(probe: ImageDraw.ImageDraw, text: str, fs: _FontSet, align: str, spacing: int):
    """Place every run ourselves. Returns (placed, bbox, pitch, line_count), placed = [(run, font, x, baseline, line)].

    Pillow's multiline_text widens the line pitch by 2*stroke_width, so a stroked pass (outline, glow, halo)
    drifts further from the unstroked pass on every line. A fixed pitch keeps all passes registered, and
    baseline anchoring lets runs from different fonts sit on the same line.
    """
    primary = fs.primary
    pitch = probe.textbbox((0, 0), "A", font=primary)[3] + spacing
    ascent = primary.getmetrics()[0]
    lines = [_runs(fs, line) for line in text.split("\n")]
    widths = [sum(probe.textlength(run, font=f) for run, f in runs) for runs in lines]
    block = max(widths)
    placed, boxes = [], []
    for i, (runs, lw) in enumerate(zip(lines, widths)):
        x = {"left": 0, "center": (block - lw) / 2, "right": block - lw}[align]
        baseline = i * pitch + ascent
        for run, f in runs:
            placed.append((run, f, x, baseline, i))
            if run.strip():
                boxes.append(probe.textbbox((x, baseline), run, font=f, anchor="ls"))
            x += probe.textlength(run, font=f)
    if not boxes:
        return placed, (0, 0, 1, 1), pitch, len(lines)
    bbox = tuple(math.ceil(v) for v in (
        min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)))
    return placed, bbox, pitch, len(lines)


_BINARY = [0] * 128 + [255] * 128  # lookup table: 50 % threshold


def _text_layer(text, fs, align, effect, halo, shear, k=1):
    """Render text with its effect. Returns (value, alpha) cropped to the painted area:
    paste `value` through `alpha` to draw it (value holds the black/white pixels, alpha where they apply).
    `k`: how much the label is enlarged (a poster); the effects' fixed widths grow with it."""
    def dots(n):
        return round(n * k)

    spacing = fs.size // 5
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines, (l, t, r, b), pitch, n_lines = _layout(probe, text, fs, align, spacing)
    pad = dots(12)
    ox, oy = pad - min(l, 0), pad - min(t, 0)
    w, h = r + ox + pad, b + oy + pad
    value, alpha = Image.new("L", (w, h), 255), Image.new("L", (w, h), 0)
    draws = (ImageDraw.Draw(value), ImageDraw.Draw(alpha))

    def draw_lines(draw, off, fill, stroke):
        for run, font, x, y, _ in lines:
            draw.text(
                (ox + off[0] + x, oy + off[1] + y), run, font=font, fill=fill, anchor="ls",
                stroke_width=stroke, stroke_fill=fill,
            )

    def put(off, fill, stroke=0):
        for draw, f in zip(draws, (fill, 255)):
            draw_lines(draw, off, f, stroke)

    def glyph(off=(0, 0), stroke=0):
        """Mask of the plain (optionally thickened) text."""
        m = Image.new("L", (w, h), 0)
        draw_lines(ImageDraw.Draw(m), off, 255, stroke)
        return m

    def paint(mask, fill):
        value.paste(fill, mask=mask)
        alpha.paste(255, mask=mask)

    if effect == "outline":
        put((0, 0), 0, dots(3))
        put((0, 0), 255)
    elif effect == "3d":
        for i in range(dots(6), 0, -1):
            put((i, i), 0, dots(1))
        put((0, 0), 0, dots(2))
        put((0, 0), 255)
    elif effect == "shadow":
        if halo:
            put((dots(4), dots(4)), 255, dots(2))
            put((0, 0), 255, dots(2))
        shadow = glyph((dots(4), dots(4)))
        value.paste(255, mask=shadow)  # opaque white under the dither so the background doesn't show through
        value.paste(0, mask=ImageChops.multiply(shadow, _checker(w, h)))
        alpha.paste(255, mask=shadow)
        put((0, 0), 0)
    elif effect == "glitch":
        unit = max(0.15, fs.size / 60)  # displacements scale with the text so small labels stay legible
        base = glyph()
        sliced = base.copy()
        for i in range(n_lines):  # displaced horizontal slices on every line, like a bad VHS frame
            ly = i * pitch
            for frac, dx in ((0.22, 8), (0.58, -10)):
                y0 = min(h - 1, oy + ly + int(frac * pitch))
                y1 = min(h, y0 + max(2, fs.size // 10))
                shift = round((dx if i % 2 == 0 else -dx) * unit)
                band = base.crop((0, y0, w, y1))
                sliced.paste(0, (0, y0, w, y1))
                sliced.paste(band, (shift, y0))
        # the fringe copy and scanline gaps only read at larger sizes; small text keeps just the slice shifts
        ghost = Image.new("L", (w, h), 0)
        if fs.size >= 24 * k:
            ghost = ImageChops.multiply(glyph((-max(1, round(6 * unit)), 0)), _checker(w, h))  # dithered fringe copy
        union = ImageChops.lighter(ImageChops.lighter(sliced, ghost), base)
        if halo:
            paint(union.filter(ImageFilter.MaxFilter(2 * dots(3) + 1)), 255)
        paint(union, 255)
        value.paste(0, mask=ghost)
        value.paste(0, mask=sliced)
        if fs.size >= 30 * k:
            for y in range(oy, h, max(5, round(6 * unit))):  # thin white scanline gaps through the text
                value.paste(255, (0, y, w, y + dots(1)), mask=sliced.crop((0, y, w, y + dots(1))))
    elif effect == "neon":
        glow = glyph(stroke=dots(7))
        paint(glow, 255)
        value.paste(0, mask=ImageChops.multiply(glow, _dots(w, h)))  # dithered halo
        put((0, 0), 0, dots(3))
        put((0, 0), 255, dots(1))  # white tube gap between the outer line and the core
        put((0, 0), 0)
    elif effect == "scanlines":
        if halo:
            put((0, 0), 255, dots(3))
        put((0, 0), 0)
        period = max(4, fs.size // 9)
        gaps = Image.new("L", (w, h), 0)
        gd = ImageDraw.Draw(gaps)
        for y in range(oy, h, period):
            gd.rectangle([0, y, w, y + max(1, period // 3) - 1], fill=255)
        value.paste(255, mask=ImageChops.multiply(gaps, glyph()))
    else:
        if halo:
            put((0, 0), 255, dots(3))
        put((0, 0), 0)

    if shear:
        w2 = w + math.ceil(shear * h)
        coeffs = (1, shear, -shear * h, 0, 1, 0)
        value = value.transform((w2, h), Image.Transform.AFFINE, coeffs, fillcolor=255)
        alpha = alpha.transform((w2, h), Image.Transform.AFFINE, coeffs, fillcolor=0)
    # Anti-aliased edges would be turned into scattered dots by the Floyd-Steinberg pass over the whole label (ragged,
    # speckled letters). Binarising at 50 % coverage keeps the ink (about 97 % on average) and gives clean edges.
    value, alpha = value.point(_BINARY), alpha.point(_BINARY)
    box = alpha.getbbox() or (0, 0, 1, 1)
    return value.crop(box), alpha.crop(box)


def _fit_text_layer(text, path, bold, shear, align, effect, halo, box_w, box_h, max_size, k=1):
    """Largest font size (binary search) whose rendered layer fits the box. With `k` the box is that of the label and the
    result is the same text k times as large, drawn afresh (so it breaks and fills its box as on the label)."""
    sizes = list(range(8, max_size + 1, 2)) or [8]
    if sizes[-1] != max_size and max_size > 8:
        sizes.append(max_size)

    def build(size):
        return _text_layer(text, _FontSet(path, size, bold), align, effect, halo, shear)

    best, chosen, lo, hi = None, sizes[0], 0, len(sizes) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        layer = build(sizes[mid])
        if layer[0].width <= box_w and layer[0].height <= box_h:
            best, chosen, lo = layer, sizes[mid], mid + 1
        else:
            hi = mid - 1
    if k == 1:
        return best or build(sizes[0])
    size = round(chosen * k)
    while True:
        large = _text_layer(text, _FontSet(path, size, bold), align, effect, halo, shear, k)
        fits = large[0].width <= round(box_w * k) and large[0].height <= round(box_h * k)
        if fits or best is None or size <= chosen:  # (rounding can make it a dot or two too big; too big at 1x stays so)
            return large
        size -= 1


# --- decoration --------------------------------------------------------------------------------------------------

_BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


@functools.lru_cache(maxsize=32)
def _background(name: str, W: int = W, SH: int = SH) -> Image.Image:  # cached: some are slow and all are deterministic
    img = Image.new("L", (W, SH), 255)
    d = ImageDraw.Draw(img)
    if name == "checker":
        for y in range(0, SH, 8):
            for x in range(0, W, 8):
                if (x // 8 + y // 8) % 2 == 0:
                    d.rectangle([x, y, x + 7, y + 7], fill=0)
    elif name == "dots":
        for row, y in enumerate(range(3, SH, 8)):
            for x in range(3 + 4 * (row % 2), W, 8):
                d.rectangle([x, y, x + 1, y + 1], fill=0)
    elif name == "stripes":
        for k in range(-SH, W, 12):
            d.line([(k, SH), (k + SH, 0)], fill=0, width=3)
    elif name == "gradient":
        px = img.load()
        for y in range(SH):
            level = y / (SH - 1)  # white at the top fading to black at the bottom
            for x in range(W):
                if level > (_BAYER[y % 4][x % 4] + 0.5) / 16:
                    px[x, y] = 0
    elif name == "stars":
        for row, y in enumerate(range(10, SH, 28)):
            for x in range(10 + 14 * (row % 2), W, 28):
                d.line([(x - 4, y), (x + 4, y)], fill=0, width=1)
                d.line([(x, y - 4), (x, y + 4)], fill=0, width=1)
                d.line([(x - 3, y - 3), (x + 3, y + 3)], fill=0, width=1)
                d.line([(x - 3, y + 3), (x + 3, y - 3)], fill=0, width=1)
    elif name == "grid":
        for x in range(0, W, 16):
            d.line([(x, 0), (x, SH)], fill=0, width=1)
        for y in range(0, SH, 16):
            d.line([(0, y), (W, y)], fill=0, width=1)
    elif name == "scanlines":
        for y in range(0, SH, 4):
            d.line([(0, y), (W, y)], fill=0, width=1)
    elif name == "circuit":
        _circuit(d, W, SH)
    elif name == "hexgrid":
        r = 12
        for col in range(-1, int(W / (1.5 * r)) + 2):
            for row in range(-1, int(SH / (math.sqrt(3) * r)) + 2):
                cx = col * 1.5 * r
                cy = row * math.sqrt(3) * r + (math.sqrt(3) / 2 * r if col % 2 else 0)
                pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(0, 360, 60)]
                d.line(pts + [pts[0]], fill=0, width=1)
    elif name == "synthwave":
        _synthwave(img, W, SH)
    elif name == "vaporwave":
        _vaporwave(img, W, SH)
    elif name == "matrix":
        _matrix(d, W, SH)
    elif name == "static":
        _static(img, W, SH)
    elif name in TILE_BACKGROUNDS:  # the doodle's dither tiles, laid over the whole label
        rows = doodle.INKS[TILE_BACKGROUNDS[name]]
        n = len(rows)
        ink = Image.new("L", (n, n), 255)
        ink.putdata([0 if c == "#" else 255 for row in rows for c in row])
        for y in range(0, SH, n):
            for x in range(0, W, n):
                img.paste(ink, (x, y))
    elif name == "halftone":
        for row, y in enumerate(range(4, SH, 8)):
            radius = 0.5 + 3.4 * y / SH  # dots swell towards the bottom
            for x in range(4 + 4 * (row % 2), W, 8):
                d.ellipse([x - radius, y - radius, x + radius, y + radius], fill=0)
    return img


def _static(img: Image.Image, W: int, SH: int) -> None:
    """TV with no signal: random dots over the whole label (no tile to repeat), the density rolling slowly up and down,
    and a few bands where the dots smear sideways into streaks (seeded, so stable)."""
    rng = random.Random(13)
    bands = [(rng.randrange(0, SH - 12), rng.randrange(4, 12)) for _ in range(4)]
    px = img.load()
    for y in range(SH):
        streak = any(top <= y < top + height for top, height in bands)
        density = 0.2 + 0.08 * math.sin(y / 9) + (0.1 if streak else 0)
        dark = False
        for x in range(W):
            if not (streak and rng.random() < 0.75):  # inside a band most dots just continue the one before
                dark = rng.random() < density
            if dark:
                px[x, y] = 0


def _circuit(d: ImageDraw.ImageDraw, W: int, SH: int) -> None:
    """PCB traces: random walks along 45-degree directions ending in via rings (seeded, so stable)."""
    rng = random.Random(7)
    dirs = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))
    for _ in range(round(26 * W * SH / (384 * 224))):
        x, y = rng.randrange(0, W, 8), rng.randrange(0, SH, 8)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], outline=0, width=2)
        for _ in range(rng.randint(2, 4)):
            dx, dy = rng.choice(dirs)
            n = rng.randrange(2, 6) * 8
            nx, ny = x + dx * n, y + dy * n
            d.line([(x, y), (nx, ny)], fill=0, width=2)
            x, y = nx, ny
        d.ellipse([x - 3, y - 3, x + 3, y + 3], outline=0, fill=255, width=2)


def _synthwave(img: Image.Image, W: int, SH: int) -> None:
    """Striped dithered sun on the horizon over a perspective grid."""
    d = ImageDraw.Draw(img)
    k = SH / 224  # (a poster draws it larger)
    line = max(1, round(k))
    horizon, cx, radius = int(SH * 0.55), W // 2, round(62 * k)
    px = img.load()
    for y in range(horizon - radius, horizon):
        level = 0.3 + 0.55 * (y - (horizon - radius)) / radius  # denser towards the horizon
        half = math.sqrt(max(0, radius**2 - (y - horizon) ** 2))
        for x in range(int(cx - half), int(cx + half) + 1):
            if 0 <= x < W and level > (_BAYER[y % 4][x % 4] + 0.5) / 16:
                px[x, y] = 0
    for offset, thickness in ((6, 4), (16, 3), (27, 2), (40, 2), (55, 1)):  # slats get thicker near the horizon
        top = horizon - round(offset * k)
        d.rectangle([0, top, W, top + round(thickness * k) - 1], fill=255)
    d.rectangle([0, horizon, W, SH], fill=255)
    d.line([(0, horizon), (W, horizon)], fill=0, width=2 * line)
    for i in range(-14, 15):
        d.line([(cx, horizon), (cx + round(i * 44 * k), SH)], fill=0, width=line)
    for i in range(1, 8):
        y = horizon + int((i / 7) ** 2 * (SH - horizon))
        d.line([(0, y), (W, y)], fill=0, width=line)


def _vaporwave(img: Image.Image, W: int, SH: int) -> None:
    """A dithered dusk sky with a ringed planet over an endless checkerboard floor."""
    d = ImageDraw.Draw(img)
    px = img.load()
    k = SH / 224  # (a poster draws it larger)
    line = max(1, round(k))
    horizon, cx = int(SH * 0.52), W // 2
    for y in range(horizon):  # the sky is clear at the top and gets denser towards the horizon
        level = 0.55 * (y / horizon) ** 2
        for x in range(W):
            if level > (_BAYER[y % 4][x % 4] + 0.5) / 16:
                px[x, y] = 0
    px_c, py_c, r = int(W * 0.7), int(horizon * 0.5), round(20 * k)  # the planet: white disc, outline, a ring tilted across it
    wide, high = round(14 * k), round(5 * k)
    d.ellipse([px_c - r, py_c - r, px_c + r, py_c + r], fill=255, outline=0, width=2 * line)
    for y in range(py_c - r + round(3 * k), py_c + r - round(2 * k), round(4 * k)):  # a few bands on the planet
        half = int(math.sqrt(max(0, r * r - (y - py_c) ** 2))) - 2
        d.line([(px_c - half, y), (px_c + half, y)], fill=0, width=line)
    d.ellipse([px_c - r - wide, py_c - high, px_c + r + wide, py_c + high], outline=0, width=2 * line)
    d.arc([px_c - r - wide, py_c - high, px_c + r + wide, py_c + high], 180, 360, fill=255, width=2 * line)  # the far side hides behind the disc
    d.arc([px_c - r - wide, py_c - high, px_c + r + wide, py_c + high], 180, 360, fill=0, width=line)
    d.rectangle([0, horizon, W, SH], fill=255)
    for y in range(horizon + 2, SH):  # the floor: tiles shrink towards the vanishing point
        t = (y - horizon) / k if k != 1 else y - horizon
        row = int(48 / t * 6)  # equal steps in depth
        if t < 12:  # the tiles are smaller than a dot here: a haze instead of a moiré
            for x in range(W):
                if (x + y) % 2 == 0 and t > 4 or t <= 4 and (x + y) % 4 == 0:
                    px[x, y] = 0
            continue
        for x in range(W):
            col = math.floor((x - cx) / k / t * 0.9)
            if (row + col) % 2:
                px[x, y] = 0
    d.line([(0, horizon), (W, horizon)], fill=0, width=2 * line)


def _matrix(d: ImageDraw.ImageDraw, W: int, SH: int) -> None:
    """Falling columns of 0/1, dense at the head and thinning to a tail (seeded)."""
    rng = random.Random(11)
    font = _font(font_path(BACKGROUND_FONTS["matrix"], False)[0], 10)
    for x in range(2, W, 11):
        length, start = rng.randrange(4, 20), rng.randrange(-8, max(14, SH // 16))
        for i in range(length):
            if rng.random() < (i + 1) / length:
                d.text((x, (start + i) * 11), rng.choice("01"), font=font, fill=0)


def sorted_box(xa: int, ya: int, xb: int, yb: int) -> list[int]:
    return [min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)]


def _border(d: ImageDraw.ImageDraw, style: str, x0: int, y0: int, x1: int, y1: int) -> None:
    if style == "double":
        d.rectangle([x0, y0, x1, y1], outline=0, width=2)
        d.rectangle([x0 + 5, y0 + 5, x1 - 5, y1 - 5], outline=0, width=2)
    elif style == "dotted":
        for x in range(x0 + 1, x1 - 2, 8):
            d.rectangle([x, y0 + 1, x + 3, y0 + 4], fill=0)
            d.rectangle([x, y1 - 4, x + 3, y1 - 1], fill=0)
        for y in range(y0 + 1, y1 - 2, 8):
            d.rectangle([x0 + 1, y, x0 + 4, y + 3], fill=0)
            d.rectangle([x1 - 4, y, x1 - 1, y + 3], fill=0)
    elif style == "checker":
        cell = 6
        for i, x in enumerate(range(x0, x1 + 1, cell)):
            if i % 2 == 0:
                for y in (y0, y1 - cell + 1):
                    d.rectangle([x, y, min(x + cell - 1, x1), y + cell - 1], fill=0)
        for i, y in enumerate(range(y0, y1 + 1, cell)):
            if i % 2 == 0:
                for x in (x0, x1 - cell + 1):
                    d.rectangle([x, y, x + cell - 1, min(y + cell - 1, y1)], fill=0)
    elif style == "bevel":
        d.rectangle([x0, y0, x1, y1], outline=0, width=1)
        d.rectangle([x0 + 1, y1 - 3, x1 - 1, y1 - 1], fill=0)  # dark bottom and right edges read as a raised panel
        d.rectangle([x1 - 3, y0 + 1, x1 - 1, y1 - 1], fill=0)
        d.rectangle([x0 + 4, y0 + 4, x1 - 6, y1 - 6], outline=0, width=1)
    elif style == "marquee":
        r = 4
        bulbs = [(x, y0 + 7) for x in range(x0 + 7, x1 - 6, 14)]
        bulbs += [(x1 - 7, y) for y in range(y0 + 7 + 14, y1 - 6, 14)]
        bulbs += [(x, y1 - 7) for x in range(x1 - 7, x0 + 6, -14)]
        bulbs += [(x0 + 7, y) for y in range(y1 - 7 - 14, y0 + 7, -14)]
        for i, (cx, cy) in enumerate(bulbs):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=0, fill=0 if i % 2 == 0 else 255, width=1)
    elif style == "chamfer":
        c = 10  # cut corners plus little tabs, like a game-UI panel
        # the 3-wide line is centred on its path, so keep the path 1 dot inside the frame
        ax0, ay0, ax1, ay1 = x0 + 1, y0 + 1, x1 - 1, y1 - 1
        pts = [(ax0 + c, ay0), (ax1 - c, ay0), (ax1, ay0 + c), (ax1, ay1 - c), (ax1 - c, ay1), (ax0 + c, ay1), (ax0, ay1 - c), (ax0, ay0 + c)]
        d.line(pts + [pts[0]], fill=0, width=3, joint="curve")
        d.rectangle([x0 + c + 10, y0, x0 + c + 44, y0 + 6], fill=0)
        d.rectangle([x1 - c - 44, y1 - 6, x1 - c - 10, y1], fill=0)
    elif style == "brackets":
        arm, t = 28, 4  # HUD corner brackets around a hairline frame
        d.rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], outline=0, width=1)
        for cx, sx in ((x0, 1), (x1, -1)):
            for cy, sy in ((y0, 1), (y1, -1)):
                d.rectangle(sorted_box(cx, cy, cx + sx * arm, cy + sy * t), fill=0)
                d.rectangle(sorted_box(cx, cy, cx + sx * t, cy + sy * arm), fill=0)
    elif style == "ticks":
        d.rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], outline=0, width=1)  # ruler scale around a hairline frame
        for i, x in enumerate(range(x0 + 6, x1 - 5, 8)):
            n = 6 if i % 5 == 0 else 3
            d.line([(x, y0 + 6), (x, y0 + 6 - n)], fill=0)
            d.line([(x, y1 - 6), (x, y1 - 6 + n)], fill=0)
        for i, y in enumerate(range(y0 + 6, y1 - 5, 8)):
            n = 6 if i % 5 == 0 else 3
            d.line([(x0 + 6, y), (x0 + 6 - n, y)], fill=0)
            d.line([(x1 - 6, y), (x1 - 6 + n, y)], fill=0)
    else:  # solid
        d.rectangle([x0, y0, x1, y1], outline=0, width=3)


def _hazard_bar(img: Image.Image, y0: int) -> None:
    band = Image.new("L", (W, BAR_H), 255)
    bd = ImageDraw.Draw(band)
    for x in range(-BAR_H, W + BAR_H, 20):
        bd.polygon([(x, BAR_H), (x + 10, BAR_H), (x + 10 + BAR_H, 0), (x + BAR_H, 0)], fill=0)
    bd.rectangle([0, 0, W - 1, BAR_H - 1], outline=0, width=1)
    img.paste(band, (0, y0))


def _picture(spec: LabelSpec, *args, **kwargs) -> Image.Image:
    """`imaging.process` with failures turned into messages that say what to do about them."""
    try:
        return imaging.process(spec, *args, **kwargs)
    except FileNotFoundError:
        raise PrinterError(f"The image file is missing: {spec.image_path}") from None
    except UnidentifiedImageError:
        raise PrinterError(f"Couldn't read {spec.image_path}: it isn't a picture file this app can open.") from None
    except OSError as e:  # e.g. permission denied
        raise PrinterError(f"Couldn't read the image {spec.image_path}: {e.strerror or e}") from e


def _picture_mask(spec: LabelSpec, *args, **kwargs) -> Image.Image | None:
    try:
        return imaging.process_mask(spec, *args, **kwargs)
    except (OSError, UnidentifiedImageError):  # `_picture` has already said what is wrong with the file
        return None


def _qr_image(data: str, side: int) -> Image.Image:
    qr = qrcode.QRCode(border=0, box_size=1, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(data)
    try:
        qr.make(fit=True)
    except (ValueError, qrcode.exceptions.DataOverflowError):
        raise PrinterError("That text is too long for a QR code; shorten it.") from None
    matrix = qr.get_matrix()
    scale = max(1, side // len(matrix))
    img = Image.new("L", (len(matrix) * scale,) * 2, 255)
    draw = ImageDraw.Draw(img)
    for y, row in enumerate(matrix):
        for x, filled in enumerate(row):
            if filled:
                draw.rectangle([x * scale, y * scale, (x + 1) * scale - 1, (y + 1) * scale - 1], fill=0)
    return img


# --- render ------------------------------------------------------------------------------------------------------


def _pick(value: str, allowed: tuple[str, ...], default: str) -> str:
    return value if value in allowed else default


def render(spec: LabelSpec) -> Image.Image:
    """Grayscale W x H canvas; everything is drawn inside the top SH rows."""
    layered = bool(layers.parse(spec.layers))  # (a `layers` that holds no valid layer counts as none: the old fields draw)
    img = _compose_layers(spec) if layered else _compose(spec)
    placed = None if layered else stickers.layer(spec.stickers)  # (the legacy field: once there are layers it is ignored)
    if placed is not None:  # placed stickers go under the freehand ink
        img.paste(0, (0, 0), placed)
    ink = doodle.decode(spec.doodle)
    if ink is not None:  # the doodle is the top layer, over the picture, QR and text alike
        img.paste(0, (0, 0), ink)
    white = doodle.decode_white(spec.doodle)
    if white is not None:  # white ink: over everything, black doodle included (the stored doodle holds one colour per dot)
        img.paste(255, (0, 0), white)
    return img


def render_large(spec: LabelSpec, k: float) -> Image.Image:
    """The whole label drawn k times as large (W*k x SH*k, no gap rows), for a poster. The doodle keeps its square dots."""
    img = _compose_layers(migrate(spec), k)
    for mask, tone in ((doodle.decode(spec.doodle), 0), (doodle.decode_white(spec.doodle), 255)):
        if mask is not None:
            img.paste(tone, (0, 0), mask.resize(img.size, Image.Resampling.NEAREST))
    return img


def render_picture(layer: layers.Layer, wide: int, high: int, fit: str) -> Image.Image:
    """One picture layer alone, its box the whole of a wide x high canvas, which it fits as `fit` says (a poster of just the
    picture)."""
    img = Image.new("L", (wide, high), 255)
    own = _own_box(layer)
    layer = replace(layer, x=0, y=0, w=wide, h=high, fit=fit)
    paste = _paste_tilted_picture if layer.tilt else _paste_picture_part
    paste(img, layer, *((high, wide) if layer.rot in (90, 270) else (wide, high)), wide, high, max(1, min(wide / W, high / SH)), own)
    return img


def _turn(img: Image.Image, rot: int) -> Image.Image:
    """A quarter-turn multiple clockwise (exact: no resampling, so a dot stays a dot)."""
    if not rot:
        return img
    return img.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}[rot])


def _orient(img: Image.Image, layer: layers.Layer) -> Image.Image:
    """The layer's mirror and flip, then its turn."""
    if layer.mirror:
        img = ImageOps.mirror(img)
    if layer.flip:
        img = ImageOps.flip(img)
    return _turn(img, layer.rot)


def _zoomed(layer: layers.Layer, W: int = W, SH: int = SH) -> bool:
    """Is this a picture bigger than the label (zoomed in)? Then only the part that shows is made. Not when pixelated:
    its blocks are laid out over the whole picture (and it is cheap anyway: the work happens at the low resolution)."""
    return layer.t == "image" and bool(layer.path) and (layer.w > W or layer.h > SH) and layer.pixelate <= 1


def _own_box(layer: layers.Layer) -> tuple[tuple[int, int], bool]:
    """A layer's box as its content is laid out in it (unturned), and whether a picture fills it."""
    return (layer.h, layer.w) if layer.rot in (90, 270) else (layer.w, layer.h), layer.fit == "cover"


def _picture_spec(layer: layers.Layer, k: float, own: tuple[tuple[int, int], bool] | None = None):
    """The layer's picture settings; on a label enlarged k times its pixelate blocks are k times as big too.
    `own`: the layer's `_own_box` on the label itself, before a poster changed its size or fit."""
    spec = layer.picture()
    spec.on_label = own  # (whether a small picture has a frame is decided there)
    if k != 1 and spec.pixelate > 1:
        spec.pixelate = spec.max_block = round(min(imaging.MAX_BLOCK, spec.pixelate) * k)
    return spec


def _fitted_picture(spec, box: tuple[int, int], cover: bool) -> Image.Image:
    """`imaging.fitted` with failures turned into messages (as `_picture`)."""
    try:
        return imaging.fitted(spec, box, cover)
    except FileNotFoundError:
        raise PrinterError(f"The image file is missing: {spec.image_path}") from None
    except (OSError, UnidentifiedImageError):
        raise PrinterError(f"Couldn't read {spec.image_path}: it isn't a picture file this app can open.") from None


def _tilted(img: Image.Image, tilt: int, fill: int) -> Image.Image:
    """`img` turned `tilt` degrees clockwise about its centre, grown to hold it all, pure black and white again (smooth
    resampling then a 50 % cut: straighter edges than nearest-neighbour gives)."""
    return img.convert("L").rotate(-tilt, Image.Resampling.BICUBIC, expand=True, fillcolor=fill).point(_BINARY)


def _paste_tilted(img: Image.Image, value: Image.Image, alpha: Image.Image, at: tuple[int, int], tilt: int) -> None:
    """Paste `value` through `alpha` at `at`, turned `tilt` degrees about its own centre (which stays where it was)."""
    if not tilt:
        img.paste(value, at, alpha)
        return
    turned, mask = _tilted(value, tilt, 255), _tilted(alpha, tilt, 0)
    cx, cy = at[0] + value.width / 2, at[1] + value.height / 2
    img.paste(turned, (round(cx - turned.width / 2), round(cy - turned.height / 2)), mask)


def _paste_tilted_picture(img: Image.Image, layer: layers.Layer, cw: int, ch: int, W: int = W, SH: int = SH, k: float = 1,
                          own: tuple[tuple[int, int], bool] | None = None) -> None:
    """A tilted picture: its gray is turned before it is toned and dithered, so the dots are as clean as an upright
    picture's (turning dots afterwards would break the dither pattern up). Only the part that lands on the label is
    dithered, as with a zoomed one."""
    spec, cover = _picture_spec(layer, k, own), layer.fit == "cover"
    whole = _fitted_picture(spec, (cw, ch), cover)
    over = imaging.overlay(spec, whole.size)
    gray = _turn(whole, layer.rot)
    solid = _picture_mask(spec, (cw, ch), cover=cover)
    solid = _turn(solid, layer.rot) if solid is not None else Image.new("L", gray.size, 255)
    gray = gray.rotate(-layer.tilt, Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    solid = _tilted(solid, layer.tilt, 0)
    tx = round(layer.x + layer.w / 2 - gray.width / 2)
    ty = round(layer.y + layer.h / 2 - gray.height / 2)
    a, c, b, d = max(0, -tx), max(0, -ty), min(gray.width, W - tx), min(gray.height, SH - ty)
    if b <= a or d <= c:
        return
    rect = imaging.aligned((a, c, b, d), spec)
    img.paste(imaging.finish(gray.crop(rect), spec), (tx + rect[0], ty + rect[1]), solid.crop(rect))
    if over is not None:  # the frame, turned as the picture is (it is black and white already)
        ink, covers = (_tilted(_turn(part, layer.rot), layer.tilt, fill) for part, fill in zip(over, (255, 0)))
        img.paste(ink.crop(rect), (tx + rect[0], ty + rect[1]), covers.crop(rect))


def _paste_picture_part(img: Image.Image, layer: layers.Layer, cw: int, ch: int, W: int = W, SH: int = SH, k: float = 1,
                        own: tuple[tuple[int, int], bool] | None = None) -> None:
    """A picture layer bigger than the label: only the part of it that lands on the label is toned and dithered (a picture
    zoomed to 3x the label is 9x the dots, and the Atkinson dither is a Python loop). The dots are the ones the whole
    picture would give (tested): it is placed exactly as `_compose_layers` places a picture, the part is worked out in
    the picture's own (unturned) frame, and its corner is moved back to a whole dither cell. Atkinson is the exception:
    its error spreads from the picture's own corner, so the part starts it afresh at the label's edge (the same in the
    preview and the print, and not visible as a seam: the edge is the label's)."""
    x, y, w, h = layer.x, layer.y, layer.w, layer.h
    spec, cover = _picture_spec(layer, k, own), layer.fit == "cover"
    whole = _fitted_picture(spec, (cw, ch), cover)
    fw, fh = whole.size
    tw, th = (fh, fw) if layer.rot in (90, 270) else (fw, fh)  # its size once turned
    tx, ty = x + (w - tw) // 2, y + (h - th) // 2  # where it goes on the label (centred, as the usual path does)
    a, c, b, d = max(0, -tx), max(0, -ty), min(tw, W - tx), min(th, SH - ty)  # what shows, in the turned picture
    if b <= a or d <= c:
        return
    rect = {0: (a, c, b, d), 90: (c, fh - b, d, fh - a), 180: (fw - b, fh - d, fw - a, fh - c),
            270: (fw - d, a, fw - c, b)}[layer.rot]  # the same, before the quarter turn
    u0, v0, u1, v1 = rect = imaging.aligned(rect, spec)
    src = imaging.finish(whole.crop(rect), spec)
    over = imaging.overlay(spec, whole.size)
    if over is not None:
        src.paste(over[0].crop(rect), (0, 0), over[1].crop(rect))
    solid = _picture_mask(spec, (cw, ch), cover=cover)
    at = {0: (u0, v0), 90: (fh - v1, u0), 180: (fw - u1, fh - v1), 270: (v0, fw - u1)}[layer.rot]
    img.paste(_turn(src, layer.rot), (tx + at[0], ty + at[1]), None if solid is None else _turn(solid.crop(rect), layer.rot))


SCENES = ("gradient", "synthwave", "vaporwave")  # backgrounds that are one picture, not a pattern


def _background_for(name: str, wide: int, high: int, k: float) -> Image.Image:
    """The background of a label enlarged k times: a scene is drawn at that size; a pattern keeps whole, even dots, each
    a square of the nearest whole number of dots, and simply has a little more or less of itself."""
    if k == 1:
        return _background(name)
    if name in SCENES:
        return _background(name, wide, high)
    cell = max(1, round(k))
    small = _background(name, -(-wide // cell), -(-high // cell))
    return small.resize((small.width * cell, small.height * cell), Image.Resampling.NEAREST).crop((0, 0, wide, high))


def _enlarged(img: Image.Image, wide: int, high: int) -> Image.Image:
    """Black and white line art at another size, with clean edges."""
    return img.resize((wide, high), Image.Resampling.BICUBIC).point(_BINARY)


def _frame(spec: LabelSpec, img: Image.Image) -> None:
    """The hazard bars and the border, on a label-sized canvas."""
    if spec.bars:
        _hazard_bar(img, 0)
        _hazard_bar(img, SH - BAR_H)
    if spec.border:
        top, bottom = (BAR_H, SH - BAR_H) if spec.bars else (0, SH)
        _border(ImageDraw.Draw(img), _pick(spec.border_style, BORDER_STYLES, "solid"), 0, top, W - 1, bottom - 1)


def _compose_layers(spec: LabelSpec, k: float = 1) -> Image.Image:
    """Background, then each layer bottom to top. The frame (hazard bars and border) is drawn just before the first sticker
    layer, or after the last layer when there is none: so it is over pictures, QR codes and text, and under stickers.
    With `k` the label is drawn k times as large (for a poster; no gap rows): text, QR codes, pictures and the scenes are
    drawn afresh at that size, so they are sharper, not blockier; the frame is enlarged with smooth edges, and stickers
    keep their square pixels."""
    wide, high = round(W * k), round(SH * k)
    img = Image.new("L", (W, H) if k == 1 else (wide, high), 255)
    background = _pick(spec.background, BACKGROUNDS, "none")
    if background != "none":
        img.paste(_background_for(background, wide, high, k), (0, 0))
    backdrop = background != "none"  # something dark behind the text: it gets a white halo
    framed = False

    def frame() -> None:
        if k == 1:
            _frame(spec, img)
        elif spec.bars or spec.border:  # its dots over black and over white: where they agree is what the frame paints
            on_white, on_black = (Image.new("L", (W, SH), tone) for tone in (255, 0))
            _frame(spec, on_white)
            _frame(spec, on_black)
            painted = ImageChops.difference(on_white, on_black).point(lambda v: 255 - v)
            img.paste(_enlarged(on_white, wide, high), (0, 0), _enlarged(painted, wide, high))

    for layer in layers.parse(spec.layers):
        if layer.hidden:
            continue
        if layer.t == "sticker" and not framed:
            frame()
            framed = True
        own = _own_box(layer)
        lw, lh = own[0]  # (at the label's own size)
        if k != 1:
            layer = replace(layer, x=round(layer.x * k), y=round(layer.y * k), w=round(layer.w * k), h=round(layer.h * k))
        x, y, w, h = layer.x, layer.y, layer.w, layer.h
        cw, ch = (h, w) if layer.rot in (90, 270) else (w, h)  # the layer's own size, before it is turned
        if layer.t == "image" and layer.path and layer.tilt:  # turned before it is dithered
            _paste_tilted_picture(img, layer, cw, ch, wide, high, k, own)
            backdrop = backdrop or layer.fit == "cover"
        elif _zoomed(layer, wide, high):  # bigger than the label: only what shows is made
            _paste_picture_part(img, layer, cw, ch, wide, high, k, own)
            backdrop = backdrop or layer.fit == "cover"
        elif layer.t == "image" and layer.path:
            cover = layer.fit == "cover"
            picture = _picture_spec(layer, k, own)
            src = _turn(_picture(picture, (cw, ch), cover=cover), layer.rot)  # (mirror and flip happen inside, before dithering)
            solid = _picture_mask(picture, (cw, ch), cover=cover)  # a PNG's see-through parts keep what is below
            at = (x + (w - src.width) // 2, y + (h - src.height) // 2)
            img.paste(src, at, None if solid is None else _turn(solid, layer.rot))
            backdrop = backdrop or cover
        elif layer.t == "qr" and layer.data:
            qimg = _orient(_qr_image(layer.data, min(w, h)), layer)
            qx, qy = x + (w - qimg.width) // 2, y + (h - qimg.height) // 2
            quiet = round(4 * k)
            framed_qr = ImageOps.expand(qimg, quiet, fill=255)  # with its quiet zone
            _paste_tilted(img, framed_qr, Image.new("L", framed_qr.size, 255), (qx - quiet, qy - quiet), layer.tilt)
        elif layer.t == "text" and layer.text:
            align = _pick(layer.align, ALIGNMENTS, "center")
            valign = _pick(layer.valign, VALIGNMENTS, "middle")
            path, native_slant = font_path(layer.font, layer.bold, layer.italic)
            shear = ITALIC_SHEAR if layer.italic and not native_slant else 0
            max_size = min(MAX_FONT_SIZE, layer.size) if layer.size > 0 else MAX_FONT_SIZE
            value, alpha = _fit_text_layer(
                layer.text, path, layer.bold, shear, align,
                _pick(layer.effect, EFFECTS, "none"), backdrop, lw, lh, max_size, k)
            sheet = Image.new("L", (cw, ch), 255)  # the text laid out in its own frame (align and valign are in that frame) ...
            cover_alpha = Image.new("L", (cw, ch), 0)
            at = ({"left": 0, "center": (cw - value.width) // 2, "right": cw - value.width}[align],
                  {"top": 0, "middle": (ch - value.height) // 2, "bottom": ch - value.height}[valign])
            sheet.paste(ImageOps.invert(value) if layer.invert else value, at)  # invert: white letters (a halo turns black)
            cover_alpha.paste(alpha, at)
            _paste_tilted(img, _orient(sheet, layer), _orient(cover_alpha, layer), (x, y), layer.tilt)  # ... then mirrored, flipped and turned as a whole
        elif layer.t == "sticker" and layer.name:
            mask = stickers.mask(layer.name, layer.scale)
            if k != 1:
                mask = mask.resize((w, h), Image.Resampling.NEAREST)
            mask = _orient(mask, layer)
            _paste_tilted(img, Image.new("L", mask.size, 255 if layer.invert else 0), mask, (x, y), layer.tilt)
    if not framed:
        frame()
    return img


def legacy_layers(spec: LabelSpec) -> str:
    """The `layers` text that draws what the older fields (text, qr, image_*, stickers) describe, with the geometry the
    old fixed arrangement worked out. Same pixels (stickers too: the frame is under them, as it was). "Image only" kept its picture alone: its text and QR code come
    along as hidden layers, and the frame, which that layout used to skip, is drawn."""
    out: list[layers.Layer] = []
    layout = _pick(spec.image_layout, IMAGE_LAYOUTS, "only") if spec.image_path else ""
    picture = dict(path=spec.image_path, dither=spec.dither, threshold=spec.threshold, brightness=spec.brightness,
                   contrast=spec.contrast, gamma=spec.gamma, pixelate=spec.pixelate, mirror=spec.mirror,
                   flip=spec.flip, invert=spec.invert)
    top, bottom = (BAR_H, SH - BAR_H) if spec.bars else (0, SH)
    margin = MARGIN
    if spec.border:
        margin = max(MARGIN, BORDER_INSET[_pick(spec.border_style, BORDER_STYLES, "solid")] + 4)
    ax0, ax1, ay0, ay1 = margin, W - margin, top + margin, bottom - margin
    if layout == "only":
        out.append(layers.Layer("image", 0, 0, W, SH, **picture))
    elif layout == "behind":
        out.append(layers.Layer("image", 0, 0, W, SH, fit="cover", **picture))
    elif layout:
        share = min(80, max(20, spec.image_size)) / 100
        if layout in ("left", "right"):
            size = int((ax1 - ax0) * share)
            region = (ax0, ay0, ax0 + size, ay1) if layout == "left" else (ax1 - size, ay0, ax1, ay1)
            ax0, ax1 = (ax0 + size + MARGIN, ax1) if layout == "left" else (ax0, ax1 - size - MARGIN)
        else:
            size = int((ay1 - ay0) * share)
            region = (ax0, ay0, ax1, ay0 + size) if layout == "top" else (ax0, ay1 - size, ax1, ay1)
            ay0, ay1 = (ay0 + size + MARGIN, ay1) if layout == "top" else (ay0, ay1 - size - MARGIN)
        out.append(layers.Layer("image", region[0], region[1], region[2] - region[0], region[3] - region[1], **picture))
    hidden = layout == "only"  # "Image only" printed just the picture: the text and QR code are kept, but hidden, not lost
    text_w = ax1 - ax0
    if spec.qr:
        try:
            side = _qr_image(spec.qr, ay1 - ay0).width
        except PrinterError:  # too long for a QR code: keep it as a layer anyway; drawing it says so, as it always did
            side = ay1 - ay0
        qx = ax1 - side if spec.text else ax0 + (text_w - side) // 2
        out.append(layers.Layer("qr", qx, ay0 + (ay1 - ay0 - side) // 2, side, side, hidden=hidden, data=spec.qr))
        text_w = qx - MARGIN - ax0
    if spec.text and text_w > 0:
        out.append(layers.Layer(
            "text", ax0, ay0, text_w, ay1 - ay0, hidden=hidden, text=spec.text.replace("\\n", "\n"), font=spec.font, bold=spec.bold,
            italic=spec.italic, size=spec.size, align=spec.align, valign=spec.valign, effect=spec.effect))
    return layers.encode(out)


def migrate(label: LabelSpec) -> LabelSpec:
    """The label made of layers: what the older fields (text, QR, picture, stickers) describe becomes layers and those
    fields are emptied. A label that has layers already is returned as it is."""
    if layers.parse(label.layers):
        return label
    found = list(layers.parse(legacy_layers(label)))
    found += [layers.sticker_layer(*placed) for placed in stickers.parse(label.stickers)]
    defaults = LabelSpec()
    return replace(label, layers=layers.encode(found), **{name: getattr(defaults, name) for name in LEGACY})


def _compose(spec: LabelSpec) -> Image.Image:
    img = Image.new("L", (W, H), 255)

    layout = _pick(spec.image_layout, IMAGE_LAYOUTS, "only") if spec.image_path else ""
    if layout == "only":
        src = _picture(spec)
        img.paste(src, ((W - src.width) // 2, (SH - src.height) // 2))
        return img

    background = _pick(spec.background, BACKGROUNDS, "none")
    if layout == "behind":  # the picture is the backdrop; text over it gets the same halo as over a pattern
        img.paste(_picture(spec, (W, SH), cover=True), (0, 0))
    elif background != "none":
        img.paste(_background(background), (0, 0))
    backdrop = background != "none" or layout == "behind"
    draw = ImageDraw.Draw(img)

    top, bottom = 0, SH  # frame: what's left after the hazard bars
    if spec.bars:
        _hazard_bar(img, 0)
        _hazard_bar(img, SH - BAR_H)
        top, bottom = BAR_H, SH - BAR_H
    margin = MARGIN
    if spec.border:
        style = _pick(spec.border_style, BORDER_STYLES, "solid")
        _border(draw, style, 0, top, W - 1, bottom - 1)
        margin = max(MARGIN, BORDER_INSET[style] + 4)

    ax0, ax1, ay0, ay1 = margin, W - margin, top + margin, bottom - margin
    if layout in ("left", "right", "top", "bottom"):  # carve the picture's share out; QR and text use what is left
        share = min(80, max(20, spec.image_size)) / 100
        if layout in ("left", "right"):
            size = int((ax1 - ax0) * share)
            region = (ax0, ay0, ax0 + size, ay1) if layout == "left" else (ax1 - size, ay0, ax1, ay1)
            ax0, ax1 = (ax0 + size + MARGIN, ax1) if layout == "left" else (ax0, ax1 - size - MARGIN)
        else:
            size = int((ay1 - ay0) * share)
            region = (ax0, ay0, ax1, ay0 + size) if layout == "top" else (ax0, ay1 - size, ax1, ay1)
            ay0, ay1 = (ay0 + size + MARGIN, ay1) if layout == "top" else (ay0, ay1 - size - MARGIN)
        src = _picture(spec, (region[2] - region[0], region[3] - region[1]))
        img.paste(src, (region[0] + (region[2] - region[0] - src.width) // 2,
                        region[1] + (region[3] - region[1] - src.height) // 2))
    text_w = ax1 - ax0
    if spec.qr:
        qimg = _qr_image(spec.qr, ay1 - ay0)
        qx = ax1 - qimg.width if spec.text else ax0 + (text_w - qimg.width) // 2
        qy = ay0 + (ay1 - ay0 - qimg.height) // 2
        draw.rectangle([qx - 4, qy - 4, qx + qimg.width + 3, qy + qimg.height + 3], fill=255)  # quiet zone
        img.paste(qimg, (qx, qy))
        text_w = qx - MARGIN - ax0

    if spec.text and text_w > 0:
        align = _pick(spec.align, ALIGNMENTS, "center")
        valign = _pick(spec.valign, VALIGNMENTS, "middle")
        effect = _pick(spec.effect, EFFECTS, "none")
        path, native_slant = font_path(spec.font, spec.bold, spec.italic)
        shear = ITALIC_SHEAR if spec.italic and not native_slant else 0
        max_size = min(MAX_FONT_SIZE, spec.size) if spec.size > 0 else MAX_FONT_SIZE
        value, alpha = _fit_text_layer(
            spec.text.replace("\\n", "\n"), path, spec.bold, shear, align, effect, backdrop,
            text_w, ay1 - ay0, max_size,
        )
        x = ax0 + {"left": 0, "center": (text_w - value.width) // 2, "right": text_w - value.width}[align]
        y = ay0 + {"top": 0, "middle": (ay1 - ay0 - value.height) // 2, "bottom": ay1 - ay0 - value.height}[valign]
        img.paste(value, (x, y), alpha)
    return img


def label_bitmap(spec: LabelSpec, scale: int = 1) -> Image.Image:
    """The exact 1-bit image that prints: just the sticker (no gap rows), optionally enlarged.

    Enlarging is nearest-neighbour so every printed dot stays a crisp square.
    """
    bitmap = to_bitmap(render(spec)).crop((0, 0, W, SH))
    if scale > 1:
        bitmap = bitmap.resize((W * scale, SH * scale), Image.Resampling.NEAREST)
    return bitmap


def to_bitmap(img: Image.Image) -> Image.Image:
    """The exact 1-bit image the printer will burn (also used for the GUI preview)."""
    return img.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
