"""Turn a picture file into the grayscale (or already 1-bit) image that gets pasted on the label.

Order: load (transparency over white, EXIF rotation) -> fit -> tone (gamma, brightness, contrast) -> dither.
The default dither, Floyd-Steinberg, is left to `to_bitmap` (which dithers the whole label); the other modes (Atkinson, ordered, cutoff) produce
pure black/white here, which `to_bitmap` then passes through untouched.
"""
from __future__ import annotations

import functools
import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageOps, UnidentifiedImageError

from . import frames, shapes
from .spec import SH, W, LabelSpec


def load_gray(path: str) -> Image.Image:
    """Open an image as 8-bit gray: upright per its EXIF orientation, transparent areas white (not black).

    Decoding is the slow part for a phone photo (about 70 ms of an 85 ms preview), and the preview re-renders on
    every slider step, so the result is cached per file (path, modification time and size, so an edited file is read
    again). The returned image is shared: never modify it in place.
    """
    stat = os.stat(path)  # raises FileNotFoundError for a missing file, exactly as opening it would
    return _decode(path, stat.st_mtime_ns, stat.st_size)


@functools.lru_cache(maxsize=8)  # a picture adopted here is at most MAX_SIDE on its long side (~2 MB decoded); a full-size
# picture from an older label file is bigger, but rare. With fewer slots than pictures every render missed every time.
def _decode(path: str, mtime_ns: int, size: int) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(path))
    if _has_alpha(img):
        rgba = img.convert("RGBA")
        flat = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(flat, rgba)
    return _eight_bit(img).convert("L")


def _eight_bit(img: Image.Image) -> Image.Image:
    """A 16-bit gray picture (a PNG from a scanner or a camera tool; Pillow's modes "I;16" and, in older versions, "I")
    scaled to 8 bits; any other as it is. Pillow's own convert("L") clips instead: nearly everything turns white."""
    if img.mode != "I" and not img.mode.startswith("I;16"):
        return img
    return img.convert("I").point(lambda v: v * (1 / 257) + 0.5).convert("L")


def upright_size(path: str) -> tuple[int, int]:
    """A picture's (width, height) as it is shown: turned by its EXIF orientation. Reads the header only."""
    with Image.open(path) as img:
        width, height = img.size
        turned = img.getexif().get(0x0112) in (5, 6, 7, 8)  # the orientations that are a quarter turn
    return (height, width) if turned else (width, height)


def load_alpha(path: str) -> Image.Image | None:
    """Where a picture is solid: an 8-bit mask (255 = opaque, 0 = see-through), or None when the file has no
    transparency at all. Cached like `load_gray`, and shared: never modify it in place."""
    stat = os.stat(path)
    return _decode_alpha(path, stat.st_mtime_ns, stat.st_size)


def _has_alpha(img: Image.Image) -> bool:
    # ("transparency" in a picture without an alpha channel: a PNG or GIF that names one colour as see-through)
    return img.mode in ("RGBA", "LA", "PA") or (img.mode in ("P", "1", "L", "RGB") and "transparency" in img.info)


@functools.lru_cache(maxsize=8)
def _decode_alpha(path: str, mtime_ns: int, size: int) -> Image.Image | None:
    img = Image.open(path)
    if not _has_alpha(img):  # known from the header: a JPEG photo is never decoded just to find it has no transparency
        return None
    img = ImageOps.exif_transpose(img)
    alpha = img.convert("RGBA").getchannel("A").point([0] * 128 + [255] * 128)  # the printer has no half-way: 50 %
    return alpha if alpha.getextrema()[0] == 0 else None  # fully opaque after all: nothing to cut out


def tone(img: Image.Image, gamma: float = 1.0, brightness: int = 0, contrast: int = 0) -> Image.Image:
    """gamma > 1 lightens the mid-tones; brightness and contrast are -100..100 (0 = unchanged)."""
    if gamma != 1.0:
        inverse = 1.0 / max(gamma, 0.01)
        img = img.point([round(255 * (v / 255) ** inverse) for v in range(256)])
    if brightness:
        img = ImageEnhance.Brightness(img).enhance(max(0.0, 1 + brightness / 100))
    if contrast:
        img = ImageEnhance.Contrast(img).enhance(max(0.0, 1 + contrast / 100))
    return img


def _bayer_matrix(n: int) -> list[list[int]]:
    m = [[0]]
    while len(m) < n:
        size = len(m)
        big = [[0] * (2 * size) for _ in range(2 * size)]
        for y in range(size):
            for x in range(size):
                v = 4 * m[y][x]
                big[y][x], big[y][x + size], big[y + size][x], big[y + size][x + size] = v, v + 2, v + 3, v + 1
        m = big
    return m


@functools.lru_cache(maxsize=8)
def _threshold_map(n: int, width: int, height: int) -> Image.Image:
    """An n x n Bayer matrix tiled over a width x height image, as per-pixel thresholds 0..254."""
    m = _bayer_matrix(n)
    cells = n * n
    levels = [[min(254, int((v + 0.5) * 255 / cells)) for v in row] for row in m]
    img = Image.new("L", (width, height))
    img.putdata([levels[y % n][x % n] for y in range(height) for x in range(width)])
    return img


def ordered_dither(img: Image.Image, n: int) -> Image.Image:
    """Ordered (Bayer) dithering: the regular crosshatch pattern of 90s handheld cameras and early games."""
    above = ImageChops.subtract(img, _threshold_map(n, *img.size))  # > 0 where the pixel beats its threshold
    return above.point(lambda v: 255 if v > 0 else 0)


@functools.lru_cache(maxsize=4)  # the preview re-renders on every slider step; this is the slow dither
def _atkinson(data: bytes, width: int, height: int) -> bytes:
    pad = 2  # room for the error that spills past the right edge, and a margin so no neighbour test is needed
    stride = width + 2 * pad
    work = [0] * (stride * (height + 2))
    for y in range(height):
        work[y * stride + pad:y * stride + pad + width] = data[y * width:(y + 1) * width]
    out = bytearray(width * height)
    for y in range(height):
        row = y * stride + pad
        for x in range(width):
            i = row + x
            old = work[i]
            new = 255 if old >= 128 else 0
            out[y * width + x] = new
            share = (old - new) // 8  # a quarter of the error is deliberately dropped: that is what makes it crisp
            if share:
                work[i + 1] += share
                work[i + 2] += share
                j = i + stride
                work[j - 1] += share
                work[j] += share
                work[j + 1] += share
                work[j + stride] += share
    return bytes(out)


def atkinson_dither(img: Image.Image) -> Image.Image:
    """Atkinson error diffusion (the original Macintosh's): only three quarters of each pixel's error is passed on, so
    highlights and shadows blow out to clean white and black and the mid-tones stay lively."""
    gray = img.convert("L")
    return Image.frombytes("L", gray.size, _atkinson(gray.tobytes(), *gray.size))


def _dither(img: Image.Image, spec: LabelSpec, *, final: bool) -> Image.Image:
    """Gray to dots per the spec. Floyd-Steinberg is left to `to_bitmap` unless the picture will be enlarged first."""
    if spec.threshold is not None:
        return img.point(lambda v: 255 if v >= spec.threshold else 0)
    if spec.dither == "atkinson":
        return atkinson_dither(img)
    if spec.dither == "bayer4":
        return ordered_dither(img, 4)
    if spec.dither == "bayer8":
        return ordered_dither(img, 8)
    return img if final else img.convert("1", dither=Image.Dither.FLOYDSTEINBERG).convert("L")


def crop_centre(spec) -> tuple[float, float]:
    """Which part of a picture "Fill the box" keeps: (0, 0) its top-left, (0.5, 0.5) the middle (the default), in the
    picture's own frame. `crop_x`/`crop_y` are 0-100; a label from before layers has neither."""
    return tuple(min(100, max(0, getattr(spec, name, 50))) / 100 for name in ("crop_x", "crop_y"))


def process(spec: LabelSpec, box: tuple[int, int] = (W, SH), cover: bool = False) -> Image.Image:
    """The picture for `spec`, fitted inside `box` (default: the whole sticker); `cover` fills the box and crops.

    With `pixelate` the tone and dither happen at the low resolution and the dots are then enlarged, so the pattern
    itself turns chunky (the look of 90s handheld cameras) instead of staying one dot wide inside each block.
    """
    img = finish(_fitted(spec, box, cover), spec)
    over = overlay(spec, img.size)
    if over is not None:
        img.paste(over[0], (0, 0), over[1])
    return img


@functools.lru_cache(maxsize=64)
def _contained(size: tuple[int, int], box: tuple[int, int]) -> tuple[int, int]:
    """The size `_contain` gives (asked of Pillow itself: its rounding changed between versions)."""
    return _contain(Image.new("1", size), box).size


def _contain(img: Image.Image, box: tuple[int, int]) -> Image.Image:
    """`ImageOps.contain`, but at least one dot each way: a very long, thin picture would round to none, and fail."""
    if img.height * box[0] < img.width:
        return img.resize((box[0], 1))
    if img.width * box[1] < img.height:
        return img.resize((1, box[1]))
    return ImageOps.contain(img, box)


def _frame(spec, size: tuple[int, int]) -> tuple[str, tuple[int, int], tuple[int, int]]:
    """What `frames` needs to know (a label from before layers has no frame). On a poster, `on_label` is the box the
    picture has on the label and whether it fills it: its size there is worked out as the label does, not scaled back."""
    box, cover = getattr(spec, "on_label", None) or (size, True)
    return getattr(spec, "frame", "none"), size, box if cover else _contained(load_gray(spec.image_path).size, box)


def _fitted(spec, box: tuple[int, int], cover: bool) -> Image.Image:
    """The picture fitted in `box`; in a frame, the size stays the same and the picture fills the frame's window (what is
    outside the window is only there so its edge is toned and dithered like the rest: `overlay` covers it)."""
    size = box if cover else _contained(load_gray(spec.image_path).size, box)
    window = frames.window(*_frame(spec, size))
    if window is None:
        return _plain(spec, box, cover)
    img = _plain(spec, window[2:], True)
    sheet = img.resize(size)
    sheet.paste(img, window[:2])
    return sheet


def overlay(spec, size: tuple[int, int]) -> tuple[Image.Image, Image.Image] | None:
    """The frame of a fitted picture of `size` dots, to paste over it once it is dots: (black and white, 255 where it
    covers). Where the picture itself is see-through or cut to a shape, the frame's white card shows. None without one."""
    window = frames.window(*_frame(spec, size))
    if window is None:
        return None
    art = frames.draw(*_frame(spec, size))
    solid = _picture_mask(spec, window[2:], True)
    if solid is None:
        return art.ink, art.cover
    cover = art.cover.copy()
    x, y, w, h = window
    cover.paste(ImageChops.lighter(cover.crop((x, y, x + w, y + h)), ImageChops.invert(solid)), (x, y))
    return art.ink, cover


def _plain(spec, box: tuple[int, int], cover: bool) -> Image.Image:
    gray = load_gray(spec.image_path)
    img = ImageOps.fit(gray, box, centering=crop_centre(spec)) if cover else _contain(gray, box)
    if spec.mirror:
        img = ImageOps.mirror(img)
    if spec.flip:
        img = ImageOps.flip(img)
    return img


MAX_BLOCK = 32  # the biggest pixelate block, in dots (the slider's end); a hand-edited label may ask for any number


def _block(spec) -> int:
    return min(getattr(spec, "max_block", MAX_BLOCK), max(1, spec.pixelate))  # (max_block: a poster's blocks are enlarged)


def aligned(rect: tuple[int, int, int, int], spec) -> tuple[int, int, int, int]:
    """`rect` of a fitted picture with its left and top moved back to a whole dither cell (8 dots, times the pixelate
    block), so a part made on its own has exactly the pattern the whole picture would have there."""
    cell = 8 * _block(spec)
    return (rect[0] // cell * cell, rect[1] // cell * cell, rect[2], rect[3])


fitted = _fitted  # the picture fitted in its box, mirrored and flipped (then `finish` makes it dots)


def finish(img: Image.Image, spec) -> Image.Image:
    """Pixelate, tone, invert and dither a fitted picture."""
    block = _block(spec)
    size = img.size
    if block > 1:
        img = img.resize((-(-size[0] // block), -(-size[1] // block)), Image.Resampling.BOX)
    img = tone(img, spec.gamma, spec.brightness, spec.contrast)
    if spec.invert:
        img = ImageOps.invert(img)
    img = _dither(img, spec, final=block == 1)
    if block > 1:
        img = img.resize((img.width * block, img.height * block), Image.Resampling.NEAREST).crop((0, 0, *size))
    return img


def _commonest_tone(tones: list[int]) -> int:
    """The tone most of `tones` are close to: the middle of the fullest stretch of 17 neighbouring tones, so a slightly
    noisy background counts as one."""
    counts = [0] * 256
    for v in tones:
        counts[v] += 1
    near = 8
    best = max(range(256), key=lambda v: sum(counts[max(0, v - near):v + near + 1]))
    group = sorted(v for v in tones if abs(v - best) <= near)
    return group[len(group) // 2]


def _flat_background(gray: Image.Image, tolerance: int) -> Image.Image:
    """255 where `gray` is the picture's flat background: the commonest tone along its edge, and every pixel within
    `tolerance` of it that can be reached from the edge without crossing anything else (so the holes inside an "O"
    stay), 0 elsewhere."""
    width, height = gray.size
    px = gray.load()
    edge = [(x, 0) for x in range(width)] + [(x, height - 1) for x in range(width)]
    edge += [(0, y) for y in range(1, height - 1)] + [(width - 1, y) for y in range(1, height - 1)]
    tone_at_edge = _commonest_tone([px[p] for p in edge])
    near = gray.point([255 if abs(v - tone_at_edge) <= tolerance else 0 for v in range(256)])
    marked = near.load()
    for point in edge:
        if marked[point] == 255:
            ImageDraw.floodfill(near, point, 128)  # (a seed already reached is skipped: its colour is no longer 255)
    return near.point([255 if v == 128 else 0 for v in range(256)])


def _kept_part(size: tuple[int, int], box: tuple[int, int], centre: tuple[float, float]) -> tuple[float, float, float, float]:
    """What `ImageOps.fit` keeps of a picture of `size` to fill `box`: (left, top, width, height), as shares of it."""
    ratio = (box[0] * size[1]) / (box[1] * size[0])  # how much wider the box is than the picture
    wide, high = min(1.0, ratio), min(1.0, 1 / ratio)
    return (1 - wide) * centre[0], (1 - high) * centre[1], wide, high


def _outline(spec, size: tuple[int, int], cover: bool) -> Image.Image | None:
    """What the picture is cut to, for a fitted picture of `size` dots (before it is mirrored); None when it is whole."""
    shape = getattr(spec, "shape", "none")  # (a label from before layers has none)
    if shape != "drawn":
        return shapes.mask(shape, size)
    part = _kept_part(load_gray(spec.image_path).size, size, crop_centre(spec)) if cover else (0.0, 0.0, 1.0, 1.0)
    return shapes.drawn(spec.outline, part, size)


def process_mask(spec: LabelSpec, box: tuple[int, int] = (W, SH), cover: bool = False) -> Image.Image | None:
    """Which dots of `process(spec, box, cover)` are drawn (255) and which leave what is underneath (0); None when all
    are. A framed picture is as see-through as its frame: a card is solid, whatever is in it."""
    size = box if cover else _contained(load_gray(spec.image_path).size, box)
    frame = _frame(spec, size)
    return _picture_mask(spec, box, cover) if frames.window(*frame) is None else frames.draw(*frame).solid


def _picture_mask(spec, box: tuple[int, int], cover: bool) -> Image.Image | None:
    """The see-through parts of the picture without its frame, laid out exactly like it (255 = draw the dot, 0 = leave
    what is underneath): the file's own transparency, plus the flat background when `cutout` (0 = off, 1-100 = how
    far from the edge colour still counts as background), plus what is outside its `shape`. None when nothing is
    see-through."""
    alpha, cut = load_alpha(spec.image_path), max(0, min(100, getattr(spec, "cutout", 0)))
    if alpha is None and not cut and _outline(spec, (1, 1), False) is None:
        return None
    def fit(img, size):
        return ImageOps.fit(img, size, centering=crop_centre(spec)) if cover else _contain(img, size)
    mask = fit(alpha, box) if alpha is not None else Image.new("L", fit(load_gray(spec.image_path), box).size, 255)
    if cut:
        gone = _flat_background(fit(load_gray(spec.image_path), box), round(cut * 1.2))
        mask = ImageChops.subtract(mask, gone)
    outline = _outline(spec, mask.size, cover)
    if outline is not None:  # before the mirror and flip: the shape turns over with the picture
        mask = ImageChops.darker(mask, outline)
    if spec.mirror:
        mask = ImageOps.mirror(mask)
    if spec.flip:
        mask = ImageOps.flip(mask)
    return mask


MAX_PICTURE_BYTES = 40 * 1024 * 1024  # a phone photo is a few MB; this keeps a mistake (a video, an archive) out
# A box is at most 384 x 224 dots, so a picture is kept at most this big on its long side (4x headroom for a crop). A
# 12 MP phone photo shrinks from ~140 ms to decode and ~30 ms to fit per render to a few ms, and a label file that
# embeds it from ~10 MB to a few hundred KB.
MAX_SIDE = 1600
_FORMAT_SUFFIX = {"PNG": ".png", "JPEG": ".jpg", "BMP": ".bmp", "GIF": ".gif", "WEBP": ".webp"}


def pictures_dir() -> Path:
    return Path(tempfile.gettempdir()) / "dotlab" / "images"


def adopt(source, name: str = "") -> str:
    """Give a picture a client has received (an upload, a paste, a drop) a stable home and return its path, ready for
    `LabelSpec.image_path`. The file is checked to be a picture we can read, and stored under a name made from its
    content, so choosing the same picture twice is one file. Raises ValueError with a sentence to show the user."""
    source = Path(source)
    label = name or "That file"
    size = source.stat().st_size
    if size > MAX_PICTURE_BYTES:
        raise ValueError(f"{label} is {size / 1e6:.0f} MB; pictures up to {MAX_PICTURE_BYTES // 2**20} MB are accepted.")
    try:
        with Image.open(source) as img:
            kind = img.format
            img.verify()  # a cheap integrity check that doesn't decode every pixel
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as e:
        raise ValueError(f"{label} isn't a picture I can read (PNG, JPEG, BMP, GIF or WebP).") from e
    suffix = _FORMAT_SUFFIX.get(kind)
    if suffix is None:
        raise ValueError(f"{label} is a {kind} picture; use PNG, JPEG, BMP, GIF or WebP.")
    data = source.read_bytes()
    smaller = shrunk_suffix(source)
    suffix = smaller or suffix
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "_", Path(name).stem).strip(" .")[:40]  # the name the user knows it by
    # (named after the bytes chosen, so choosing the same photo again finds the copy already shrunk)
    target = pictures_dir() / (f"{hashlib.sha256(data).hexdigest()[:16]}{'-' + stem if stem else ''}{suffix}")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        if smaller:
            write_smaller(source, partial)
        else:
            partial.write_bytes(data)
        partial.replace(target)  # never a half-written picture under its final name
    return str(target)


def shrunk_suffix(source) -> str | None:
    """None when the picture can be kept as it is; otherwise (it is big, or a WebP that says it is turned: browsers show
    that sideways, so the drawing window would too) the suffix `write_smaller` will give it."""
    try:
        with Image.open(source) as img:
            turned = img.format == "WEBP" and img.getexif().get(0x0112, 1) != 1  # (0x0112: orientation)
            return (".png" if _has_alpha(img) else ".jpg") if turned or max(img.size) > MAX_SIDE else None
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        return None  # (not a picture: whoever draws it says so)


def write_smaller(source, target) -> None:
    """`source` upright (its EXIF orientation applied) and shrunk to MAX_SIDE on its long side: a PNG when it has
    transparency, otherwise a JPEG of high quality (the printer's dots can't show the difference)."""
    with Image.open(source) as opened:
        alpha = _has_alpha(opened)
        img = ImageOps.exif_transpose(opened)
        img = _eight_bit(img)
        img = img.convert("RGBA" if alpha else ("L" if img.mode in ("1", "L", "F") else "RGB"))
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
        if alpha:
            img.save(target, format="PNG")
        else:
            img.save(target, format="JPEG", quality=92)
