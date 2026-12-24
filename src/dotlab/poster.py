"""Poster mode: the label, enlarged across several stickers.

The poster is drawn once, at its full size (`render.render_large`), turned into dots once, and cut into stickers, so
nothing changes at a seam. Each sticker is then an ordinary label whose doodle holds exactly those dots: a client prints
them one by one like any other label.

The printer leaves a blank strip at a sticker's left and right (48 mm printed on 58 mm paper) but none at its top and
bottom. So stickers joined along their long edges need no trimming there: upright ones stacked, or turned sideways in a
row, which is the shape of a label again. Grids have joins across the blank strips, and those have to be trimmed.

With marks, neighbours overlap: the last OVERLAP dots before a seam are printed on both stickers, and two ticks at the
seam say where the edge of the next sticker goes. The next one is stuck over that strip, which hides the ticks.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from PIL import Image, ImageChops, ImageDraw

from . import doodle, layers
from .protocol import auto_density
from .render import migrate, render_large, render_picture, to_bitmap
from .spec import H, SH, W, LabelSpec

OVERLAP = 16  # dots (2 mm) two neighbours share when there are marks
TICK = 10  # how long a mark is, in dots
DOTS_PER_MM = 8
CONTENTS = ("label", "picture")
FITS = ("contain", "cover")  # all of it, or filling the poster and cropped


@dataclass(frozen=True)
class Layout:
    cols: int
    rows: int
    sideways: bool = False  # the stickers are turned a quarter turn, their long edges side by side

    @property
    def cell(self) -> tuple[int, int]:
        """One sticker as it lies in the poster, in dots."""
        return (SH, W) if self.sideways else (W, SH)

    @property
    def trims(self) -> bool:
        """Do stickers meet across the blank strips the printer leaves?"""
        return not self.sideways and self.cols > 1

    def size(self, marks: bool = True) -> tuple[int, int]:
        """The assembled poster in dots."""
        shared, (width, height) = OVERLAP if marks else 0, self.cell
        return self.cols * width - (self.cols - 1) * shared, self.rows * height - (self.rows - 1) * shared

    def name(self) -> str:
        width, height = (f"{side / DOTS_PER_MM / 10:.1f}".replace(".0", "") for side in self.size())
        what = (f"{self.cols} in a row, sideways" if self.sideways else f"{self.rows} stacked" if self.cols == 1
                else f"{self.cols} \u00d7 {self.rows}")
        return f"{what} (about {width} \u00d7 {height} cm)"


LAYOUTS = {
    **{f"row{n}": Layout(n, 1, sideways=True) for n in (2, 3, 4)},
    **{f"1x{n}": Layout(1, n) for n in (2, 3)},
    **{f"{cols}x{rows}": Layout(cols, rows) for rows in (1, 2, 3) for cols in (2, 3)},
}
DEFAULT_LAYOUT = "row3"  # nearly the shape of a label, so the whole label fills it


def _draw(label: LabelSpec, content: str, fit: str, width: int, height: int) -> Image.Image:
    """The poster as gray, width x height."""
    if content == "picture":
        pictures = [p for p in layers.parse(migrate(label).layers) if p.t == "image" and p.path and not p.hidden]
        if not pictures:
            raise ValueError("There is no picture on the label.")
        return render_picture(replace(pictures[-1], fit=fit), width, height)
    large = render_large(label, (max if fit == "cover" else min)(width / W, height / SH))
    sheet = Image.new("L", (width, height), 255)
    sheet.paste(large, ((width - large.width) // 2, (height - large.height) // 2))
    return sheet


def _mark(part: Image.Image, right: bool, below: bool) -> None:
    """Ticks on a sticker with a neighbour to its right and/or below: black with white beside it, so they show on a dark
    picture. Every dot is inside the strip the neighbour covers."""
    draw = ImageDraw.Draw(part)
    width, height = part.size
    x, y = width - OVERLAP, height - OVERLAP
    for tone, at in ((0, 0), (255, 2)):  # each two dots wide
        if right:
            for top in (0, height - TICK):
                draw.rectangle((x + at, top, x + at + 1, top + TICK - 1), fill=tone)
        if below:
            for left in (0, width - TICK):
                draw.rectangle((left, y + at, left + TICK - 1, y + at + 1), fill=tone)


def stickers(label: LabelSpec, layout: str = DEFAULT_LAYOUT, content: str = "label", fit: str = "contain",
             marks: bool = True) -> tuple[list[LabelSpec], list[Image.Image]]:
    """The labels to print, row by row from the top left, and what each looks like as it lies in the poster (1-bit).
    ValueError for a layout or content that doesn't exist, or "picture" on a label without one."""
    if layout not in LAYOUTS or content not in CONTENTS or fit not in FITS:
        raise ValueError("There is no such poster.")
    plan, shared = LAYOUTS[layout], OVERLAP if marks else 0
    whole = to_bitmap(_draw(label, content, fit, *plan.size(marks)))
    width, height = plan.cell
    parts, printed = [], []
    for row in range(plan.rows):
        for col in range(plan.cols):
            left, top = col * (width - shared), row * (height - shared)
            part = whole.crop((left, top, left + width, top + height))
            if marks:
                _mark(part, col < plan.cols - 1, row < plan.rows - 1)
            parts.append(part)  # (turned clockwise to print: the seam with the next one is the sticker's bottom edge)
            printed.append(part.transpose(Image.Transpose.ROTATE_270) if plan.sideways else part)
    density = label.density
    if density < 0:  # one darkness for all: chosen per sticker, a dark part and a light part would not match
        gap = b"\xff" * (W // 8 * (H - SH))  # (the gap rows count, as in protocol.tspl)
        density = auto_density(b"".join(p.tobytes() + gap for p in printed))
    return [LabelSpec(doodle=doodle.encode(ImageChops.invert(p.convert("L"))), density=density) for p in printed], parts
