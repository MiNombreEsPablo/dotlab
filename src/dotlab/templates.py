"""Ready-made labels to start from: a name tag, a jam jar, a "wanted" poster...

Each is an ordinary label (`LabelSpec` with layers), so everything in it can be edited once it is on the page. To add one:
write it in `TEMPLATES`, with the layer people will want to change first on top (last in the list): it is the one selected
when the template opens. A picture layer without a picture is a place for the user's own (the thumbnail shows a sample
there).
"""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass, replace

from PIL import Image, ImageDraw

from . import imaging, layers
from .layers import Layer
from .spec import SH, LabelSpec, W


@dataclass(frozen=True)
class Template:
    key: str
    title: str
    group: str
    label: LabelSpec

    @property
    def wants_picture(self) -> bool:
        return any(layer.t == "image" for layer in layers.parse(self.label.layers))


def _text(x: int, y: int, w: int, h: int, text: str, font: str, **look) -> Layer:
    return Layer("text", x, y, w, h, text=text, font=font, **look)


def _sticker(name: str, cx: int, cy: int, scale: int, **look) -> Layer:
    return replace(layers.sticker_layer(name, cx, cy, scale), **look)


def _template(key: str, title: str, group: str, *placed: Layer, **paper) -> Template:
    return Template(key, title, group, LabelSpec(layers=layers.encode(placed), **paper))


NAMES, HOME, SIGNS, FUN, PHOTO = "Names & gifts", "Kitchen & home", "Signs & boxes", "Just for fun", "With your photo"

TEMPLATES = (
    _template(
        "hello", "Hello, my name is", NAMES,
        _text(16, 12, 352, 56, "HELLO", "Black Ops One"), _text(16, 76, 352, 26, "my name is", "Rajdhani"),
        _text(20, 106, 344, 104, "Your name", "Caveat"), border=True, border_style="double"),
    _template(
        "belongs", "This belongs to", NAMES,
        _text(20, 18, 344, 40, "This belongs to", "Cinzel"), _sticker("bird", 192, 188, 3),
        _text(20, 62, 344, 96, "Your name", "Dancing Script"), border=True, border_style="brackets"),
    _template(
        "gift", "Gift tag", NAMES,
        _sticker("heart", 330, 58, 5, tilt=12), _sticker("heart-line", 344, 164, 2, tilt=-14),
        _text(20, 118, 270, 84, "From: me", "Caveat", align="left"),
        _text(20, 22, 270, 84, "To: you", "Caveat", align="left"), border=True, border_style="dotted"),
    _template(
        "jam", "Jam jar", HOME,
        _text(20, 130, 344, 32, "HOMEMADE JAM", "Rajdhani"), _text(60, 172, 264, 36, "Summer 2026", "Caveat"),
        _sticker("heart", 40, 188, 2), _sticker("heart", 344, 188, 2),
        _text(20, 14, 344, 112, "Strawberry", "Pacifico"), border=True, border_style="double"),
    _template(
        "spice", "Spice jar", HOME,
        _text(24, 166, 336, 36, "sweet, smoked", "Caveat"),
        _text(24, 14, 336, 150, "Paprika", "Amatic SC"), border=True, border_style="chamfer"),
    _template(
        "leftovers", "Leftovers", HOME,
        _sticker("cheese", 326, 50, 4), _text(20, 158, 344, 46, "Eat by:", "Caveat", align="left"),
        _text(20, 106, 344, 46, "Cooked on:", "Caveat", align="left"),
        _text(20, 16, 260, 76, "Leftovers", "Pacifico", align="left"), border=True),
    _template(
        "plant", "Plant", HOME,
        _sticker("cactus", 72, 112, 7), _text(140, 142, 232, 58, "Water me\nevery Sunday", "Caveat"),
        _text(140, 24, 232, 112, "Spike", "Pacifico"), border=True, border_style="dotted"),
    _template(
        "wifi", "Guest Wi-Fi", HOME,
        _text(188, 146, 180, 44, "Scan to join", "Rajdhani"), _text(188, 28, 180, 108, "Free\nWi-Fi", "Righteous"),
        Layer("qr", 16, 32, 160, 160, data="WIFI:T:WPA;S:MyNetwork;P:my-password;;"),  # (the only place with the network's name)
        border=True, border_style="bevel"),
    _template(
        "fragile", "Fragile", SIGNS,
        _sticker("fragile", 56, 112, 4), _sticker("up", 338, 112, 3),
        _text(108, 126, 186, 54, "Handle\nwith care", "Rajdhani"),
        _text(108, 46, 186, 70, "FRAGILE", "Black Ops One"), bars=True),
    _template(
        "moving", "Moving box", SIGNS,
        _text(20, 160, 260, 44, "Box 1 of 12", "Rajdhani", align="left"), _sticker("up", 334, 176, 3),
        _text(20, 16, 344, 132, "KITCHEN", "Russo One"), border=True),
    _template(
        "hands-off", "Hands off", SIGNS,
        _sticker("forbidden", 74, 112, 7), _text(140, 142, 228, 44, "Yes, you too.", "Caveat"),
        _text(140, 34, 228, 96, "DO NOT\nTOUCH", "Black Ops One"), bars=True),
    _template(
        "cable", "What's this cable?", SIGNS,
        _sticker("bolt", 52, 112, 3), _text(100, 28, 264, 48, "This cable goes to", "Rajdhani"),
        _text(100, 80, 264, 116, "the printer", "Russo One"), border=True, border_style="ticks"),
    _template(
        "arcade", "Insert coin", FUN,
        _text(20, 18, 344, 30, "HIGH SCORE 999990", "Press Start 2P"), _sticker("gamepad", 192, 170, 4),
        _text(20, 58, 344, 70, "INSERT\nCOIN", "Press Start 2P"), border=True, border_style="marquee"),
    _template(
        "night-drive", "Night drive", FUN,
        _text(16, 8, 352, 88, "NIGHT DRIVE", "Audiowide", effect="outline"), background="synthwave"),
    _template(
        "mixtape", "Mixtape", FUN,
        _text(20, 164, 230, 40, "Side A", "VT323", align="left"), _sticker("note", 324, 170, 4),
        _text(20, 18, 344, 124, "Mixtape", "Righteous", effect="3d"), border=True, border_style="chamfer"),
    _template(
        "wanted", "Wanted", PHOTO,
        _text(196, 16, 172, 62, "WANTED", "Cinzel"), _text(196, 84, 172, 60, "for stealing\nsocks", "Pirata One"),
        _text(196, 150, 172, 54, "Reward: 1 cookie", "Pirata One"),
        Layer("image", 18, 18, 166, 188, fit="cover"), border=True, border_style="double"),
    _template(
        "instant", "Instant photo", PHOTO,
        _text(236, 58, 136, 108, "Best\nday\never", "Caveat"),
        Layer("image", 26, 20, 188, 184, fit="cover", frame="instant", tilt=-5)),
    _template(
        "on-air", "On air", PHOTO,
        _text(276, 40, 100, 70, "ON\nAIR", "Russo One"), _sticker("speaker", 326, 160, 4),
        Layer("image", 8, 8, 258, 208, fit="cover", frame="tv")),
)
_BY_KEY = {template.key: template for template in TEMPLATES}


def get(key: str) -> Template:
    return _BY_KEY[key]


@functools.lru_cache(maxsize=1)
def _sample() -> str:
    """The path of a small landscape, for the thumbnail of a template that wants a picture."""
    img = Image.linear_gradient("L").resize((320, 320)).point([110 + v // 2 for v in range(256)])  # the sky
    draw = ImageDraw.Draw(img)
    draw.ellipse((200, 50, 260, 110), fill=255)
    draw.polygon([(-40, 320), (110, 120), (260, 320)], fill=70)
    draw.polygon([(110, 120), (82, 158), (104, 150), (118, 166), (140, 160)], fill=245)
    draw.polygon([(120, 320), (240, 180), (380, 320)], fill=25)
    path = imaging.pictures_dir() / "template-sample.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return str(path)


def thumbnail(key: str) -> LabelSpec:
    """The template with a sample in the place of each picture it wants."""
    template = get(key)
    if not template.wants_picture:
        return template.label
    if not os.path.exists(_sample()):  # (a temporary folder may have been emptied since)
        _sample.cache_clear()
    placed = [replace(layer, path=_sample()) if layer.t == "image" else layer for layer in layers.parse(template.label.layers)]
    return replace(template.label, layers=layers.encode(placed))
