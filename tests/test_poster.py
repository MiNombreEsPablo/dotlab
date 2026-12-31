"""Poster mode: the label enlarged across several stickers (poster.py)."""
import json
from dataclasses import replace

import pytest
from PIL import Image

from dotlab import api, imaging, layers, poster, protocol
from dotlab.layers import Layer
from dotlab.poster import LAYOUTS, OVERLAP
from dotlab.render import _turn, render, render_large, to_bitmap
from dotlab.spec import BACKGROUNDS, BORDER_STYLES, EFFECTS, SH, W, LabelSpec


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "photo.png"
    img = Image.radial_gradient("L").resize((900, 600))
    img.paste(0, (0, 0, 200, 150))
    img.save(path)
    return str(path)


def _label(*placed, **props):
    return LabelSpec(layers=layers.encode(placed), **props)


def _printed(sticker):
    """What comes out of the printer: the sticker's dots, from the bytes it is sent."""
    data = protocol.tspl(sticker).split(b"BITMAP 0,0,48,240,0,", 1)[1][:48 * SH]
    return Image.frombytes("1", (W, SH), data)


def _assembled(made, layout, marks=True):
    """The printed stickers stuck down in order, each over the last, as the instructions say."""
    plan, shared = LAYOUTS[layout], OVERLAP if marks else 0
    out = Image.new("1", plan.size(marks))
    for i, sticker in enumerate(made):
        img = _printed(sticker)
        if plan.sideways:
            img = img.transpose(Image.Transpose.ROTATE_90)  # a quarter turn to the left
        out.paste(img, (i % plan.cols * (plan.cell[0] - shared), i // plan.cols * (plan.cell[1] - shared)))
    return out


@pytest.mark.parametrize("marks", [True, False])
@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_printed_stickers_stuck_down_are_the_enlarged_label(photo, layout, marks):
    """Dot for dot, dithered picture included, and with every mark hidden."""
    label = _label(Layer("image", 200, 20, 150, 150, path=photo), Layer("text", 8, 8, 200, 200, text="Hi\nyou"),
                   background="bricks", border=True)
    made, _ = poster.stickers(label, layout, "label", "cover", marks)
    width, height = LAYOUTS[layout].size(marks)
    large = render_large(label, max(width / W, height / SH))
    sheet = Image.new("L", (width, height), 255)
    sheet.paste(large, ((width - large.width) // 2, (height - large.height) // 2))
    assert len(made) == LAYOUTS[layout].cols * LAYOUTS[layout].rows
    assert _assembled(made, layout, marks).tobytes() == to_bitmap(sheet).tobytes()


@pytest.mark.parametrize("props", [{}, {"rot": 90}, {"mirror": True, "crop_x": 0}, {"dither": "atkinson"}, {"invert": True}])
def test_a_poster_of_only_the_picture(photo, props):
    label = _label(Layer("text", text="not this"), Layer("image", 10, 10, 100, 60, path=photo, **props), border=True)
    size = LAYOUTS["row3"].size()
    made, _ = poster.stickers(label, "row3", "picture", "cover")
    picture = layers.parse(label.layers)[1]
    box = size[::-1] if picture.rot == 90 else size
    whole = _turn(imaging.process(picture.picture(), box, cover=True), picture.rot)
    assert _assembled(made, "row3").tobytes() == to_bitmap(whole).tobytes()


@pytest.mark.parametrize("props", [{"tilt": 10}, {"pixelate": 8}, {"cutout": 20}, {"shape": "heart"}, {"frame": "tv"}, {"frame": "vhs", "tilt": 10}])
def test_every_picture_look_makes_a_poster(photo, props):
    for content in poster.CONTENTS:
        made, _ = poster.stickers(_label(Layer("image", path=photo, **props)), "row2", content)
        assert _assembled(made, "row2").convert("L").getextrema() == (0, 255)


def test_the_marks_show_on_black_and_on_white(tmp_path):
    for tone in (0, 255):
        path = tmp_path / f"{tone}.png"
        Image.new("L", (400, 300), tone).save(path)
        for layout in ("row2", "1x2", "2x1"):
            _, (first, last) = poster.stickers(_label(Layer("image", path=str(path))), layout, "picture", "cover")
            assert first.convert("L").getextrema() == (0, 255)  # something else than the flat tone: the ticks
            assert last.convert("L").getextrema() == (tone, tone)  # nothing after it: no marks


def _box(img):
    return to_bitmap(img).convert("L").point(lambda v: 255 - v).getbbox()


@pytest.mark.parametrize("k", [640 / W, 2, 2.9])
def test_an_enlarged_label_keeps_its_layout(k):
    """Text (any effect), QR codes, stickers and frames end up where they were, k times as large."""
    looks = [_label(Layer("text", 20, 30, 250, 120, text="Two\nlines", effect=e, align="left", valign="top")) for e in EFFECTS]
    looks += [_label(Layer("text", 20, 30, 250, 120, text="small", size=18, rot=90)), _label(Layer("qr", 40, 40, 128, 128, data="hello")),
              _label(Layer("sticker", 100, 60, 48, 48, name="heart", scale=3)), LabelSpec(text="old", qr="label")]
    for label in looks:
        small, large = _box(render(label)), _box(render_large(label, k))
        assert all(abs(b - a * k) <= 7 * k for a, b in zip(small, large)), (label, small, large)


def test_every_background_and_border_can_be_enlarged():
    for background in BACKGROUNDS:
        share = [sum(im.histogram()[:128]) / (im.width * im.height) for im in (
            render(LabelSpec(background=background)).crop((0, 0, W, SH)), render_large(LabelSpec(background=background), 640 / W))]
        assert abs(share[0] - share[1]) < 0.06, (background, share)  # as dark as on the label
    for style in BORDER_STYLES:
        large = render_large(_label(Layer("text"), border=True, border_style=style, bars=True), 2)
        assert large.size == (2 * W, 2 * SH) and large.getpixel((0, large.height // 2)) in (0, 255) and _box(large) is not None


def test_the_doodle_and_its_white_ink_are_enlarged():
    from dotlab import doodle
    ink = Image.new("L", (W, SH), 0)
    ink.paste(doodle.BLACK, (100, 100, 150, 150))
    ink.paste(doodle.WHITE, (110, 110, 120, 120))
    large = render_large(LabelSpec(doodle=doodle.encode(ink)), 2)
    assert [large.getpixel(p) for p in ((205, 205), (225, 225), (260, 260), (310, 310))] == [0, 255, 0, 255]


def test_every_sticker_gets_the_same_darkness(photo):
    label = _label(Layer("image", path=photo))
    made, _ = poster.stickers(label, "2x2")
    assert len({s.density for s in made}) == 1 and made[0].density >= 0
    assert {s.density for s in poster.stickers(replace(label, density=9), "2x2")[0]} == {9}


@pytest.mark.parametrize("tone", [170, 200, 230])
def test_an_even_picture_prints_as_dark_as_on_one_label(tmp_path, tone):
    path = tmp_path / "even.png"
    Image.new("L", (400, 300), tone).save(path)
    made, _ = poster.stickers(_label(Layer("image", path=str(path))), "row3", "picture", "cover", False)
    for sticker in made:
        assert protocol.tspl(sticker) == protocol.tspl(replace(sticker, density=-1))


@pytest.mark.parametrize("layout", ["row3", "2x2"])
def test_the_api_shows_the_stickers_as_they_lie_in_the_poster(photo, layout):
    raw, pixels = api.poster(_label(Layer("image", path=photo)).__dict__, layout)
    made = json.loads(raw)
    size = made["width"], made["height"]
    assert size == LAYOUTS[layout].cell and len(pixels) == len(made["stickers"]) * W * SH
    for i, sticker in enumerate(made["stickers"]):
        shown = Image.frombytes("L", size, pixels[i * W * SH:(i + 1) * W * SH])
        if layout == "row3":
            shown = shown.transpose(Image.Transpose.ROTATE_270)
        assert api.preview_pixels(sticker)[:W * SH] == shown.tobytes()
        assert api.tspl_bytes(sticker).endswith(b"PRINT 1,1\r\n")


def test_only_joins_across_the_blank_strips_need_trimming():
    assert {key for key, plan in LAYOUTS.items() if not plan.trims} == {"row2", "row3", "row4", "1x2", "1x3"}


def test_refusals(photo):
    with pytest.raises(ValueError, match="no picture"):
        poster.stickers(_label(Layer("text", text="hi"), Layer("image", path=photo, hidden=True)), "row3", "picture")
    for wrong in (("4x4",), ("row3", "nothing"), ("row3", "label", "stretch")):
        with pytest.raises(ValueError, match="no such poster"):
            poster.stickers(_label(Layer("text", text="hi")), *wrong)


def test_the_choices_reach_the_page():
    options = json.loads(api.options())["poster"]
    names = {p["key"]: p["name"] for p in options["layouts"]}
    assert options["default"] in names and names["row3"] == "3 in a row, sideways (about 8 \u00d7 4.8 cm)"
