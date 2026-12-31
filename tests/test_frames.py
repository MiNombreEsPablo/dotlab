import pytest
from PIL import Image, ImageChops

from dotlab import core, form, frames, layers, render, shapes, spec

NAMES = [name for name in spec.FRAMES if name != "none"]


@pytest.fixture
def picture(tmp_path):
    def make(tone=0, size=(300, 200)):
        path = tmp_path / f"{tone}-{size}.png"
        Image.new("L", size, tone).save(path)
        return str(path)
    return make


def _drawn(path, background="none", **props):
    box = {**dict(x=60, y=30, w=240, h=160), **props}
    return render.render(core.LabelSpec(background=background, layers=layers.encode([layers.Layer("image", path=path, **box)])))


def test_every_frame_has_a_window_a_drawing_and_a_label():
    assert set(frames._WINDOWS) == set(frames._DRAWN) == set(NAMES)
    field = next(f for f in form.LAYER_FIELDS if f.name == "frame")
    assert [c[0] for c in field.choices] == list(spec.FRAMES)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("size", [(384, 224), (120, 200), (40, 40), (40, 224), (1152, 672)])
def test_a_frame_leaves_its_window_to_the_picture(name, size):
    x, y, w, h = frames.window(name, size)
    art = frames.draw(name, size)
    assert art.ink.size == art.cover.size == size and w > 0 and h > 0
    for img in (art.ink, art.cover):
        assert set(img.tobytes()) <= {0, 255}
    seen = art.cover.crop((x, y, x + w, y + h)).histogram()
    assert seen[0] > 0.6 * w * h  # most of the window is the picture


@pytest.mark.parametrize("name", NAMES)
def test_a_frame_stays_in_the_picture_s_box(picture, name):
    out = _drawn(picture(), frame=name).point(lambda v: 255 - v).getbbox()
    assert out[0] >= 60 and out[1] >= 30 and out[2] <= 300 and out[3] <= 190


def test_a_picture_too_small_for_a_frame_and_an_unknown_frame_draw_the_picture_alone(picture):
    for props in ({"w": 30, "h": 30, "frame": "tv"}, {"frame": "gold"}):
        assert _drawn(picture(), **props).tobytes() == _drawn(picture(), **{**props, "frame": "none"}).tobytes()


def test_only_the_tv_lets_the_paper_show_and_only_round_itself(picture):
    base = render.render(core.LabelSpec(background="checker")).crop((60, 30, 70, 40))
    for name in NAMES:
        corner = _drawn(picture(255), "checker", frame=name).crop((60, 30, 70, 40))
        assert (corner.tobytes() == base.tobytes()) == (name == "tv"), name


def test_a_shape_cuts_the_picture_inside_the_frame_on_white(picture):
    out = _drawn(picture(), "checker", frame="instant", shape="heart")
    x, y, w, h = frames.window("instant", (240, 160))
    inside = out.crop((60 + x, 30 + y, 60 + x + w, 30 + y + h))
    assert inside.tobytes() == shapes.mask("heart", (w, h)).point(lambda v: 255 - v).tobytes()


@pytest.mark.parametrize("name", NAMES)
def test_a_frame_turns_with_its_layer_but_does_not_mirror(picture, name):
    straight = _drawn(picture(), frame=name).crop((60, 30, 300, 190))
    assert _drawn(picture(), frame=name, mirror=True).crop((60, 30, 300, 190)).tobytes() == straight.tobytes()
    half = _drawn(picture(), frame=name, rot=180).crop((60, 30, 300, 190))
    assert half.tobytes() == straight.transpose(Image.Transpose.ROTATE_180).tobytes()


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_a_zoomed_picture_has_its_frame_too(picture, name, rot):
    """Bigger than the label, only the part that shows is made: the same dots as that part of the whole."""
    box = dict(x=-50, y=-60, w=600, h=400) if rot in (0, 180) else dict(x=-50, y=-60, w=400, h=600)
    out = _drawn(picture(), frame=name, rot=rot, **box).crop((0, 0, spec.W, spec.SH))
    whole = Image.new("L", (600, 400), 0)
    art = frames.draw(name, (600, 400))
    whole.paste(art.ink, (0, 0), art.cover)
    if art.solid is not None:
        whole.paste(255, (0, 0), ImageChops.invert(art.solid))
    label = Image.new("L", (spec.W, spec.SH), 255)
    label.paste(render._turn(whole, rot), (-50, -60))
    assert out.tobytes() == label.tobytes()


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("side", [38, 39, 40, 41, 55, 66, 67, 80])
def test_a_poster_has_a_frame_exactly_when_the_label_does(picture, name, side):
    def differs(props, k):
        """Does the picture with `props` print differently than the same one with what it is compared to?"""
        box = dict(x=20, y=20, w=side, h=side)
        labels = [core.LabelSpec(layers=layers.encode([layers.Layer("image", path=path, **box, **p)])) for p in props]
        a, b = (render.render(l) if k == 1 else render.render_large(l, k) for l in labels)
        return a.tobytes() != b.tobytes()
    path = picture(size=(200, 200))
    for k in (640 / spec.W, 2, 2.9):
        assert differs([{"frame": name}, {}], k) == differs([{"frame": name}, {}], 1) == (side >= 40), k


@pytest.mark.parametrize("side", [40, 60, 66, 67, 70, 90, 142, 150, 200])
def test_the_vhs_counter_is_on_a_poster_exactly_when_it_is_on_the_label(side):
    def counter(k):  # is there anything at the bottom right?
        size = round(side * k)
        return frames.draw("vhs", (size, size), k).cover.crop((size // 2, round(size * 0.82), size, size)).getbbox() is not None
    assert [counter(k) for k in (640 / spec.W, 2, 2.9)] == [counter(1)] * 3


def test_the_crop_controls_show_when_a_frame_cuts_the_picture():
    shown = {f.name: dict(f.show_when) for f in form.LAYER_FIELDS}
    for name in ("crop_x", "crop_y"):
        assert shown[name] == {"fit": ("cover",), "frame": ("instant", "film", "tv")}


@pytest.mark.parametrize("name", NAMES)
def test_a_tilted_frame_has_about_the_same_ink(picture, name):
    a, b = (_drawn(picture(), frame=name, tilt=t, x=100, y=60, w=150, h=100).histogram()[0] for t in (0, 15))
    assert abs(a - b) < 0.06 * a


@pytest.mark.parametrize("props", [{}, {"shape": "torn"}, {"shape": "arch"}, {"frame": "tv"}, {"cutout": 20}, {"tilt": 10}])
@pytest.mark.parametrize("size", [(1000, 4), (4, 1000)])
def test_a_very_thin_picture_still_draws(picture, props, size):
    _drawn(picture(size=size), w=100, h=8, **props)
    _drawn(picture(size=size), w=8, h=8, **props)
