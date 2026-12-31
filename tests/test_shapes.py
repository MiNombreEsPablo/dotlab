import pytest
from PIL import Image, ImageChops, ImageOps

from dotlab import core, form, imaging, layers, render, shapes, spec

CUTS = [name for name in spec.SHAPES if name != "none"]
SIZES = [(384, 224), (90, 160), (100, 100)]


@pytest.fixture
def black(tmp_path):
    path = tmp_path / "black.png"
    Image.new("L", (300, 200), 0).save(path)
    return str(path)


def _drawn(path, background="none", **props):
    box = {**dict(x=60, y=30, w=240, h=160), **props}
    return render.render(core.LabelSpec(background=background, layers=layers.encode([layers.Layer("image", path=path, **box)])))


def test_every_shape_has_an_outline_and_a_label():
    assert set(shapes._OUTLINES) == set(CUTS)
    field = next(f for f in form.LAYER_FIELDS if f.name == "shape")
    assert [c[0] for c in field.choices] == list(spec.SHAPES)


@pytest.mark.parametrize("name", CUTS)
@pytest.mark.parametrize("size", SIZES)
def test_a_shape_fills_its_box_and_leaves_the_corners(name, size):
    mask = shapes.mask(name, size)
    w, h = size
    assert mask.size == size and mask.getpixel((w // 2, h // 2)) == 255
    assert set(mask.tobytes()) == {0, 255}  # no gray: the printer has none
    left, top, right, bottom = mask.getbbox()
    slack = 0.08
    assert left <= w * slack + 1 and top <= h * slack + 1 and right >= w * (1 - slack) - 1 and bottom >= h * (1 - slack) - 1
    assert mask.getpixel((0, 0)) == 0
    assert shapes.mask(name, (8, 8)).getbbox() is not None  # the smallest box still prints something


@pytest.mark.parametrize("name", ["rounded", "oval", "arch", "heart", "star", "sparkle", "burst", "hexagon", "diamond"])
def test_a_shape_is_the_same_on_both_sides(name):
    mask = shapes.mask(name, (201, 151))
    odd = ImageChops.difference(mask, ImageOps.mirror(mask))
    assert odd.histogram()[255] <= 8  # (a dot whose middle is right on the outline may fall either way)


def test_no_shape_or_an_unknown_one_leaves_the_picture_whole(black):
    assert shapes.mask("none", (50, 50)) is None
    whole = _drawn(black)
    assert _drawn(black, shape="none").tobytes() == whole.tobytes() == _drawn(black, shape="blob").tobytes()


def test_the_paper_shows_around_the_shape(black):
    base = render.render(core.LabelSpec(background="checker"))
    out = _drawn(black, "checker", shape="heart")
    assert all(out.getpixel((x, y)) == base.getpixel((x, y)) for x in range(60, 80) for y in range(170, 190))  # a corner
    assert out.getpixel((180, 110)) == 0  # the middle prints


def test_a_shape_turns_over_and_round_with_its_picture(black):
    ink = {k: _drawn(black, shape="heart", **p).point(lambda v: 255 - v).crop((60, 30, 300, 190))
           for k, p in {"up": {}, "down": {"flip": True}, "half": {"rot": 180}}.items()}
    assert ink["down"].tobytes() == ImageOps.flip(ink["up"]).tobytes()
    assert ink["half"].tobytes() == ink["up"].transpose(Image.Transpose.ROTATE_180).tobytes()


def test_a_zoomed_picture_is_cut_as_a_whole(black):
    """The heart belongs to the whole picture, also when only part of it is on the label."""
    box = dict(x=-100, y=-60, w=600, h=400)
    whole = Image.new("L", (spec.W, spec.SH), 0)
    whole.paste(shapes.mask("heart", (600, 400)), (-100, -60))
    out = _drawn(black, shape="heart", **box).crop((0, 0, spec.W, spec.SH))
    assert out.tobytes() == whole.point(lambda v: 255 - v).tobytes()


def test_a_tilted_picture_keeps_its_shape(black):
    ink = [_drawn(black, shape="star", tilt=t).histogram()[0] for t in (0, 20)]
    assert abs(ink[0] - ink[1]) < 0.03 * ink[0]


def test_a_shape_and_a_removed_background_work_together(tmp_path):
    path = tmp_path / "dot.png"
    art = Image.new("L", (100, 100), 255)
    art.paste(0, (20, 0, 80, 100))
    art.save(path)
    box = layers.Layer("image", 0, 0, 100, 100, path=str(path), shape="diamond", cutout=30)
    mask = imaging.process_mask(box.picture(), (100, 100))
    assert mask.getpixel((50, 50)) == 255
    assert mask.getpixel((10, 50)) == 0  # inside the diamond, but background
    assert mask.getpixel((25, 5)) == 0  # subject, but outside the diamond
