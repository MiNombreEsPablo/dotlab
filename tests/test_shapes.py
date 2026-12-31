import pytest
from PIL import Image, ImageChops, ImageOps

from dotlab import core, form, frames, imaging, layers, render, shapes, spec

CUTS = [name for name in spec.SHAPES if name not in ("none", "drawn")]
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


# --- "drawn": the user's own line ----------------------------------------------------------------------------------------

LEFT_HALF = "0,0 500,0 500,1000 0,1000"


def _cut(path, box=(300, 200), cover=False, **props):
    return imaging.process_mask(layers.Layer("image", path=path, shape="drawn", **props).picture(), box, cover)


@pytest.mark.parametrize("text", ["", "1,1 900,900", "nonsense", "1,2 3 4,5", "-5,0 900,0 900,900", "1.5,2 900,0 900,900",
                                  "0,0 1000,0 500,3", "0,0 500,500 1000,1000", "0,0 498,502 1000,1000", "100,100 300,310 500,490 800,800", "5,5 5,5 5,5"])
def test_a_line_that_goes_round_nothing_leaves_the_picture_whole(black, text):
    assert shapes.points(text) == ()
    assert _cut(black, outline=text) is None


def test_a_drawn_line_is_kept_inside_the_picture_and_short():
    assert max(max(p) for p in shapes.points("0,0 99999,0 99999,99999")) == shapes.GRID
    assert len(shapes.points(" ".join(["0,0 900,0 900,900"] * 5000))) == shapes.MAX_POINTS


def test_only_what_is_inside_the_line_prints(black):
    base = render.render(core.LabelSpec(background="checker"))
    out = _drawn(black, "checker", x=40, y=12, w=300, h=200, shape="drawn", outline=LEFT_HALF)
    assert out.crop((40, 12, 190, 212)).getextrema() == (0, 0)
    assert out.crop((190, 12, 384, 212)).tobytes() == base.crop((190, 12, 384, 212)).tobytes()


@pytest.mark.parametrize("crop_x,kept", [(0, 75), (50, 50), (100, 25)])
def test_the_line_stays_on_the_picture_when_the_box_crops_it(black, crop_x, kept):
    """A 300 x 200 picture in a 100 x 100 box shows 200 of its 300 columns; the crop slider chooses which."""
    mask = _cut(black, (100, 100), True, crop_x=crop_x, outline=LEFT_HALF)
    assert mask.getbbox() == (0, 0, kept, 100)


@pytest.mark.parametrize("centre", [0, 30, 50, 100])
@pytest.mark.parametrize("box", [(100, 100), (384, 60), (40, 200), (300, 200)])
def test_the_part_a_crop_keeps_is_the_one_pillow_keeps(tmp_path, box, centre):
    """A picture that is black where the line goes comes out cut along its own edge."""
    img = Image.new("L", (300, 200), 255)
    img.paste(0, (90, 40, 210, 160))
    img.save(tmp_path / "square.png")
    line = "300,200 700,200 700,800 300,800"
    layer = layers.Layer("image", path=str(tmp_path / "square.png"), shape="drawn", outline=line, crop_x=centre, crop_y=centre)
    inside = imaging.process_mask(layer.picture(), box, True)
    dark = imaging.fitted(layer.picture(), box, True).point(lambda v: 255 if v < 128 else 0)
    wrong = ImageChops.difference(inside, dark).histogram()[255]
    assert wrong <= 2 * (box[0] + box[1])  # at most a dot along the edge
    assert bool(inside.getbbox()) == bool(dark.getbbox())  # (a crop may miss it altogether)


def test_the_line_turns_over_with_the_picture(black):
    plain = _cut(black, outline="0,0 400,0 0,700")
    assert _cut(black, outline="0,0 400,0 0,700", mirror=True).tobytes() == ImageOps.mirror(plain).tobytes()
    assert _cut(black, outline="0,0 400,0 0,700", flip=True).tobytes() == ImageOps.flip(plain).tobytes()


def test_a_frame_goes_round_a_drawn_cut(black):
    layer = layers.Layer("image", path=black, shape="drawn", outline=LEFT_HALF, frame="instant")
    out = imaging.process(layer.picture(), (300, 200))
    x, y, w, h = frames.window("instant", (300, 200))
    assert out.getpixel((x + 5, y + h // 2)) == 0 and out.getpixel((x + w - 5, y + h // 2)) == 255


def test_going_round_twice_leaves_no_hole():
    once = [(10.0, 10.0), (90.0, 10.0), (90.0, 90.0), (10.0, 90.0)]
    assert shapes.fill(once * 2, (100, 100)).tobytes() == shapes.fill(once, (100, 100)).tobytes()
    assert shapes.fill(once[::-1], (100, 100)).tobytes() == shapes.fill(once, (100, 100)).tobytes()


def test_the_line_is_stored_with_the_layer():
    layer = layers.Layer("image", shape="drawn", outline=LEFT_HALF)
    assert layers.parse(layers.encode([layer])) == (layer,)
    assert "outline" not in layers.encode([layers.Layer("image")])


def test_a_slanted_sliver_still_counts():
    assert len(shapes.points("0,0 900,900 860,940")) == 3
