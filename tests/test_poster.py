"""Poster mode: one picture across several stickers (poster.py)."""
import json
from dataclasses import replace

import pytest
from PIL import Image

from dotlab import api, layers, poster, protocol
from dotlab.spec import SH, W, LabelSpec


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "photo.png"
    img = Image.radial_gradient("L").resize((900, 600))
    img.paste(0, (0, 0, 200, 150))
    img.save(path)
    return str(path)


def _label(photo, **props):
    density = props.pop("density", -1)
    return LabelSpec(layers=layers.encode([layers.Layer("image", 10, 10, 100, 60, path=photo, **props)]), density=density)


def _images(pixels):
    side = W * SH
    return [Image.frombytes("L", (W, SH), pixels[i:i + side]) for i in range(0, len(pixels), side)]


def _assembled(images, cols, rows, shared):
    """The stickers stuck down in order, each over the last, as the instructions say."""
    out = Image.new("L", poster.size(cols, rows, shared > 0))
    for i, img in enumerate(images):
        out.paste(img, (i % cols * (W - shared), i // cols * (SH - shared)))
    return out


@pytest.mark.parametrize("marks", [True, False])
@pytest.mark.parametrize("props", [{}, {"rot": 90}, {"mirror": True, "crop_x": 0}, {"pixelate": 6}, {"tilt": 10}, {"invert": True}])
@pytest.mark.parametrize("cols, rows", [(2, 1), (1, 3), (3, 3)])
def test_the_stuck_down_stickers_are_the_whole_picture_and_hide_the_marks(photo, cols, rows, props, marks):
    """With a hard cutoff no dither depends on where a sticker starts, so the assembled poster must equal, dot for dot,
    one without marks and with the picture drawn in one go."""
    from dotlab import imaging
    from dotlab.render import _turn

    _, pixels = poster.tiles(_label(photo, threshold=120, **props), cols, rows, "cover", marks)
    built = _assembled(_images(pixels), cols, rows, poster.OVERLAP if marks else 0)
    if props.get("tilt"):  # (no one-go drawing to compare with: neighbours agreeing on the shared strip is the check)
        if marks:
            for left, right in zip(_images(pixels)[:cols], _images(pixels)[1:cols]):
                strip = (W - poster.OVERLAP, poster.TICK, W, SH - poster.OVERLAP)
                assert left.crop(strip).tobytes() == right.crop((0, strip[1], poster.OVERLAP, strip[3])).tobytes()
        return
    picture = layers.parse(_label(photo, threshold=120, **props).layers)[0]
    size = poster.size(cols, rows, marks)
    turned = picture.rot in (90, 270)
    whole = _turn(imaging.process(picture.picture(), size[::-1] if turned else size, cover=True), picture.rot)
    assert built.size == whole.size and built.tobytes() == whole.tobytes()


def test_the_marks_show_on_black_and_on_white(tmp_path):
    for tone in (0, 255):
        path = tmp_path / f"{tone}.png"
        Image.new("L", (400, 300), tone).save(path)
        first, last = [_images(poster.tiles(_label(str(path)), 2, 1)[1])[i] for i in (0, 1)]
        assert first.getextrema() == (0, 255)  # something else than the flat tone: the ticks
        assert last.getextrema() == (tone, tone)  # nothing to its right: no marks


def test_every_sticker_gets_the_same_darkness(photo):
    made, _ = poster.tiles(_label(photo), 2, 2)
    assert len({s.density for s in made}) == 1 and made[0].density >= 0
    assert {s.density for s in poster.tiles(_label(photo, density=9), 2, 2)[0]} == {9}


@pytest.mark.parametrize("tone", [170, 200, 230])
def test_an_even_picture_prints_as_dark_as_on_one_label(tmp_path, tone):
    path = tmp_path / "even.png"
    Image.new("L", (400, 300), tone).save(path)
    made, _ = poster.tiles(_label(str(path)), 2, 1, "cover", False)
    for sticker in made:
        assert protocol.tspl(sticker) == protocol.tspl(replace(sticker, density=-1))


@pytest.mark.parametrize("dither", ["floyd", "atkinson", "bayer8"])
def test_the_pixels_are_what_each_sticker_prints(photo, dither):
    raw, pixels = api.poster(_label(photo, dither=dither).__dict__, 3, 2)
    made = json.loads(raw)
    assert len(made) == 6 and len(pixels) == 6 * W * SH
    for sticker, shown in zip(made, _images(pixels)):
        assert api.preview_pixels(sticker)[:W * SH] == shown.tobytes()
        assert api.tspl_bytes(sticker).endswith(b"PRINT 1,1\r\n")


def test_the_whole_picture_fit_keeps_all_of_it(tmp_path):
    path = tmp_path / "tall.png"
    Image.new("L", (100, 400), 0).save(path)
    cover = _images(poster.tiles(_label(str(path)), 2, 1, "cover", False)[1])
    whole = _images(poster.tiles(_label(str(path)), 2, 1, "contain", False)[1])
    assert cover[0].getextrema() == (0, 0) and whole[0].getpixel((0, 0)) == 255


def test_only_the_top_visible_picture_is_used(photo, tmp_path):
    other = tmp_path / "other.png"
    Image.new("L", (50, 50)).save(other)
    text = layers.encode([layers.Layer("image", path=str(other)), layers.Layer("image", path=photo),
                          layers.Layer("image", path=str(other), hidden=True), layers.Layer("text", text="hi")])
    made, _ = poster.tiles(LabelSpec(layers=text, border=True), 2, 1)
    assert [l.path for l in layers.parse(made[0].layers)] == [photo] and not made[0].border


def test_refusals(photo):
    with pytest.raises(ValueError, match="Add a picture first"):
        poster.tiles(LabelSpec(text="hi"), 2, 2)
    for size in ((1, 1), (4, 1), (0, 2)):
        with pytest.raises(ValueError, match="up to 3"):
            poster.tiles(_label(photo), *size)


def test_the_choices_reach_the_page():
    options = json.loads(api.options())["poster"]
    assert options["default"] in [s[:2] for s in options["sizes"]] and len(options["sizes"]) == 8
    assert "4 stickers" in next(name for cols, rows, name in options["sizes"] if (cols, rows) == (2, 2))
