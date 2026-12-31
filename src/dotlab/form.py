"""The label's controls, described as data, so every client builds them from one description.

A client (the web UI today) renders `describe()` instead of repeating the lists of fonts, effects, backgrounds, ranges
and labels. Adding a choice in `spec.py` therefore shows up everywhere; adding a new `LabelSpec` field fails
tests/test_form.py until it is described here (or listed in `PENDING`, the controls still to be built by hand).

Not described here: the printer. The picture chooser and the doodle are fields of kind "image" and "doodle": the
schema places them, the client draws them (the doodle's tools are described by `doodle.describe()`).
"""
from __future__ import annotations

from dataclasses import dataclass

from . import fonts, frames, imaging, layers, spec, stickers

LABELS = {  # how a choice is worded when `value.capitalize()` isn't enough
    "3d": "3D WordArt", "grid": "Graph paper", "dots": "Polka dots", "bevel": "Win95 bevel",
    "hexgrid": "Hex grid", "matrix": "Matrix rain", "circuit": "Circuit board", "chamfer": "Cyber panel",
    "brackets": "HUD brackets", "ticks": "Ruler ticks", "neon": "Neon glow",
    "floyd": "Diffusion (photos)", "atkinson": "Classic Mac (crisp)",
    "instant": "Instant photo", "film": "Film strip", "tv": "Old TV", "vhs": "VHS tape",
    "rounded": "Rounded corners", "torn": "Torn paper", "drawn": "Drawn by hand",
    "static": "TV static", "bayer4": "Pattern, coarse", "bayer8": "Pattern, fine",
    "threshold": "Line art (black & white)",
    "only": "Image only", "left": "Left of text", "right": "Right of text",
    "top": "Above text", "bottom": "Below text", "behind": "Behind text",
}

OUTPUT = "output"  # not a tab: shown next to the Print button, whatever tab is open

# LabelSpec fields without a control in the schema yet. 
PENDING = frozenset()  # LabelSpec fields still to be given a control


@dataclass(frozen=True)
class Tab:
    id: str
    label: str
    needs: str = ""  # a LabelSpec field that must be set for the tab's controls to apply (dimmed until then)
    needs_hint: str = ""  # what to say while it is dimmed
    reset: tuple = ()  # field names a "Reset" button on the tab puts back to their defaults

    def describe(self) -> dict:
        return {"id": self.id, "label": self.label, "needs": self.needs, "needs_hint": self.needs_hint,
                "reset": list(self.reset)}


@dataclass(frozen=True)
class Field:
    name: str  # the LabelSpec field it sets
    kind: str  # "text" | "textarea" | "choice" | "toggle" | "number" | "slider" | "image" | "doodle" | "layers" | "sticker" | "outline"
    label: str
    tab: str  # a tab id, or OUTPUT
    row: str = ""  # fields with the same row title sit side by side under it (Bold and Italic: "Style")
    choices: tuple = ()  # choice: ((value, label, group), ...); group is "" when there are none
    none_label: str = ""  # choice: a leading item meaning "off", which turns `toggle` off
    toggle: str = ""  # the bool LabelSpec field that is on whenever a real choice is picked (border / border_style)
    gate: str = ""  # choice: picking this value sends the field of that name (a slider) instead of the choice itself
    minimum: float = 0
    maximum: float = 0
    step: float = 1
    scale: str = "linear"  # slider: "log" spreads a range like 0.3-3 evenly around `neutral`
    neutral: float = 0
    default: float | None = None  # slider: its start value when the spec's own default is None (threshold)
    suffix: str = ""  # shown after a number: "%", " dots"
    zero_label: str = ""  # number/slider: what 0 means, shown when the box is empty ("Auto (fit)", "Off")
    show_when: tuple = ()  # ((field name, (values...)), ...): only shown while one of these choices has one of its values
    enable_when: tuple = ()  # (field name, (values...)): only enabled while that choice has one of those values
    tip: str = ""

    def describe(self) -> dict:
        return {
            "name": self.name, "kind": self.kind, "label": self.label, "tab": self.tab, "row": self.row,
            "choices": [list(c) for c in self.choices], "none_label": self.none_label, "toggle": self.toggle,
            "gate": self.gate, "minimum": self.minimum, "maximum": self.maximum, "step": self.step,
            "scale": self.scale, "neutral": self.neutral, "default": self.default, "suffix": self.suffix,
            "zero_label": self.zero_label, "show_when": [[name, list(values)] for name, values in self.show_when],
            "enable_when": [self.enable_when[0], list(self.enable_when[1])] if self.enable_when else [], "tip": self.tip,
        }


def _choices(values) -> tuple:
    return tuple((v, LABELS.get(v, v.capitalize()), "") for v in values)


def _font_choices() -> tuple:
    return tuple((family, family, category) for category, families in fonts.categories() for family in families)


PAPER = "paper"  # not a tab: the Paper entry at the bottom of the layer list, edited in the same inspector as a layer

LEGACY = spec.LEGACY  # LabelSpec fields from before layers: no client has a control for them; see spec.LEGACY and api.migrate

TABS = (
    Tab("layers", "Layers"),
    Tab("doodle", "Doodle"),
)

FIELDS = (
    Field("layers", "layers", "Layers", "layers"),  # the layer list and its inspector are the client's own widget
    Field("border_style", "choice", "Border", PAPER, choices=_choices(spec.BORDER_STYLES), none_label="None", toggle="border"),
    Field("background", "choice", "Background", PAPER, choices=_choices(spec.BACKGROUNDS)),
    Field("bars", "toggle", "Under-construction bars", PAPER),
    Field("doodle", "doodle", "Doodle", "doodle"),  # the drawing tools are the client's own; the schema places the tab
    Field("copies", "number", "Copies", OUTPUT, minimum=1, maximum=99),
    Field("density", "number", "Darkness", OUTPUT, minimum=-1, maximum=15, tip="-1 = automatic: lower for photos and other dark labels"),
)

# What the inspector shows for the selected layer: `tab` is the layer type (or "box" for every layer but a sticker), `name`
# a property of `layers.Layer`. Rules (show_when, enable_when, gate) work as in FIELDS, among the fields of one type.
BOX = "box"
CROPPED = (("fit", ("cover",)), ("frame", tuple(frames.CROPPING)))  # when a part of the picture is cut off: a frame's window isn't its shape
ORIENT = "orient"  # turn and mirror: every layer type has these
LAYER_FIELDS = (
    Field("rot", "choice", "Rotate", ORIENT, choices=(("0", "0°", ""), ("90", "90° clockwise", ""), ("180", "180°", ""), ("270", "90° anticlockwise", "")),
          tip="Turns the layer in quarter turns; its box turns with it"),
    Field("tilt", "slider", "Tilt", ORIENT, minimum=-45, maximum=45, suffix="°",
          tip="Turns it a little further, clockwise; on a phone, twist two fingers on the label"),
    Field("mirror", "toggle", "Mirror", ORIENT, row="Flip", tip="Left to right"),
    Field("flip", "toggle", "Upside down", ORIENT, row="Flip", tip="Top to bottom"),
    Field("x", "number", "Left", BOX, row="Position", minimum=-spec.W, maximum=spec.W),
    Field("y", "number", "Top", BOX, row="Position", minimum=-spec.SH, maximum=spec.SH),
    Field("w", "number", "Width", BOX, row="Size", minimum=layers.MIN_BOX, maximum=spec.W * layers.PICTURE_ZOOM),  # (a picture may be
    Field("h", "number", "Height", BOX, row="Size", minimum=layers.MIN_BOX, maximum=spec.SH * layers.PICTURE_ZOOM),  # bigger than the label)
    Field("text", "textarea", "Text", "text"),
    Field("font", "choice", "Font", "text", choices=_font_choices()),
    Field("bold", "toggle", "Bold", "text", row="Style"),
    Field("italic", "toggle", "Italic", "text", row="Style"),
    Field("invert", "toggle", "Invert", "text", row="Style", tip="White letters instead of black: for text over a dark picture"),
    Field("size", "number", "Size", "text", minimum=0, maximum=120, zero_label="Auto (fit)",
          tip="Largest text size in dots; Auto picks the biggest that fits the box"),
    Field("align", "choice", "Align", "text", choices=_choices(spec.ALIGNMENTS)),
    Field("valign", "choice", "Vertical", "text", choices=_choices(spec.VALIGNMENTS)),
    Field("effect", "choice", "Effect", "text", choices=_choices(spec.EFFECTS)),
    Field("path", "image", "Picture", "image",
          tip="Drop, paste or browse for a picture; it is fitted inside the layer's box"),
    Field("fit", "choice", "Fit", "image", choices=(("contain", "Whole picture", ""), ("cover", "Fill the box (crop)", "")),
          tip="'Fill the box' crops the picture to the box; text above it gets a white halo to stay readable"),
    Field("crop_x", "slider", "Crop across", "image", minimum=0, maximum=100, show_when=CROPPED,
          tip="Which part of the picture shows: 0 keeps its left edge, 100 its right edge"),
    Field("crop_y", "slider", "Crop down", "image", minimum=0, maximum=100, show_when=CROPPED,
          tip="Which part of the picture shows: 0 keeps its top, 100 its bottom"),
    Field("shape", "choice", "Shape", "image", choices=_choices(spec.SHAPES),
          tip="Cuts the picture to a shape; the paper and the layers below show around it"),
    Field("outline", "outline", "Outline", "image", show_when=(("shape", ("drawn",)),),
          tip="Draw round the part of the picture to keep"),  # the drawing window is the client's own
    Field("frame", "choice", "Frame", "image", choices=_choices(spec.FRAMES),
          tip="Puts the picture in a frame, inside its box; a shape then cuts the picture in the frame"),
    Field("dither", "choice", "Dither", "image", choices=_choices(spec.DITHERS + ("threshold",)), gate="threshold",
          tip="How greys become black and white dots. Diffusion (Floyd–Steinberg) is the smoothest:\n"
              "use it for photos and greys. Classic Mac (Atkinson) is crisper, with the punchy look of\n"
              "the first Macs. Pattern (ordered Bayer, 4×4 or 8×8) gives the regular crosshatch of 90s\n"
              "handheld cameras. Line art uses no dots: each pixel is black or white, set by Cutoff."),
    Field("threshold", "slider", "Cutoff", "image", minimum=0, maximum=255, default=160,
          show_when=(("dither", ("threshold",)),), tip="Pixels lighter than this print white, darker print black"),
    Field("brightness", "slider", "Brightness", "image", minimum=-100, maximum=100,
          tip="Drag, type a number, or double-click the slider to reset it"),
    Field("contrast", "slider", "Contrast", "image", minimum=-100, maximum=100,
          tip="Drag, type a number, or double-click the slider to reset it"),
    Field("gamma", "slider", "Gamma", "image", minimum=0.3, maximum=3.0, step=0.1, scale="log", neutral=1.0,
          tip="Above 1.0 lightens the mid-tones, below 1.0 darkens them. Double-click to reset."),
    Field("pixelate", "slider", "Pixelate", "image", minimum=0, maximum=imaging.MAX_BLOCK, zero_label="Off", suffix=" dots",
          tip="Chunky blocks, dithered at the low resolution: 3 gives the look of a 90s handheld camera"),
    Field("cutout", "slider", "Remove background", "image", minimum=0, maximum=100, zero_label="Off",
          tip="Makes the picture's flat background see-through, so the paper shows. Drag until the\n"
              "background is gone; further is looser (a gradient or a photo's sky needs more)."),
    Field("invert", "toggle", "Invert", "image", row="Options"),
    Field("data", "text", "QR", "qr", tip="Anything a phone can scan: a link, a Wi-Fi code, some words"),
    Field("name", "sticker", "Sticker", "sticker"),  # the picker is the client's own (api.options()["sticker_groups"])
    Field("scale", "slider", "Size", "sticker", minimum=1, maximum=stickers.MAX_SCALE, suffix="×"),
    Field("invert", "toggle", "Invert", "sticker", tip="Draw it white instead of black: for a sticker over a dark picture"),
)


def covered() -> set[str]:
    """The LabelSpec fields the schema sets (a toggle's bool, and the field a gate sends, count as set)."""
    return {f.name for f in FIELDS} | {f.toggle for f in FIELDS if f.toggle} | {f.gate for f in FIELDS if f.gate}


def describe() -> dict:
    return {"tabs": [t.describe() for t in TABS], "fields": [f.describe() for f in FIELDS],
            "layer_fields": [f.describe() for f in LAYER_FIELDS]}
