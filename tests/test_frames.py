import pytest
from PIL import Image, ImageChops

from dotlab import core, form, frames, layers, poster, render, shapes, spec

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


FACTORS = sorted({min(w / spec.W, h / spec.SH) for layout in poster.LAYOUTS.values() for marks in (True, False)
                  for w, h in [layout.size(marks)]})  # how many times a poster enlarges the label
SHAPES_AND_BOXES = [((800, 600), (53, 40)), ((600, 800), (40, 53)), ((400, 200), (79, 40)), ((1600, 900), (70, 40)), ((1600, 900), (71, 40)),
                    ((600, 800), (67, 89)), ((200, 200), (39, 39)), ((200, 200), (40, 40)), ((200, 200), (66, 66)), ((200, 200), (67, 67)),
                    ((300, 200), (100, 39)), ((300, 200), (100, 40))]


@pytest.mark.parametrize("fit", ["contain", "cover"])
@pytest.mark.parametrize("look", [{}, {"rot": 90}, {"tilt": 10}])
@pytest.mark.parametrize("size,box", SHAPES_AND_BOXES)
def test_a_poster_has_a_frame_exactly_when_the_label_does(picture, size, box, look, fit):
    w, h = box[::-1] if look.get("rot") else box
    path = picture(size=size)

    def framed(name, k):
        plain, with_it = (core.LabelSpec(layers=layers.encode([layers.Layer("image", 60, 60, w, h, path=path, fit=fit, frame=f, **look)]))
                          for f in ("none", name))
        draw = render.render if k == 1 else lambda label: render.render_large(label, k)
        return draw(plain).tobytes() != draw(with_it).tobytes()
    for name in ("film", "vhs"):
        on_label = framed(name, 1)
        assert [k for k in FACTORS if framed(name, k) != on_label] == []


@pytest.mark.parametrize("w", range(56, 160, 3))
@pytest.mark.parametrize("h", [44, 67, 89, 142, 150])
def test_the_vhs_counter_is_on_a_poster_exactly_when_it_is_on_the_label(w, h):
    def counter(k):  # is there anything at the bottom right?
        wide, high = round(w * k), round(h * k)
        return frames.draw("vhs", (wide, high), (w, h)).cover.crop((wide // 2, round(high * 0.8), wide, high)).getbbox() is not None
    assert [k for k in FACTORS if counter(k) != counter(1)] == []


@pytest.mark.parametrize("name", NAMES)
def test_a_poster_of_only_the_picture_keeps_the_label_s_frame(picture, name):
    path = picture(size=(1200, 100))  # zoomed on the label, where it is 96 dots high; on the smallest poster it is 32
    for layout in poster.LAYOUTS:
        made = [poster.stickers(core.LabelSpec(layers=layers.encode([layers.Layer("image", -384, -224, 1152, 672, path=path, frame=f)])),
                                layout, "picture")[1] for f in ("none", name)]
        assert [p.tobytes() for p in made[0]] != [p.tobytes() for p in made[1]], layout


@pytest.mark.parametrize("poster_fit", ["contain", "cover"])
@pytest.mark.parametrize("size,box,fit,framed", [
    ((1600, 900), (60, 60), "cover", True), ((800, 600), (50, 50), "cover", True), ((1200, 100), (384, 224), "cover", True),
    ((1600, 900), (60, 60), "contain", False), ((800, 600), (60, 60), "contain", True), ((300, 200), (39, 39), "cover", False)])
def test_a_poster_of_only_the_picture_goes_by_the_layer_s_own_fit(picture, size, box, fit, framed, poster_fit):
    path = picture(size=size)
    label = [core.LabelSpec(layers=layers.encode([layers.Layer("image", 9, 9, *box, path=path, fit=fit, frame=f)])) for f in ("none", "film")]
    assert (render.render(label[0]).tobytes() != render.render(label[1]).tobytes()) == framed
    for layout in ("1x2", "row3", "3x3"):  # (the smallest, the default and the biggest)
        made = [[p.tobytes() for p in poster.stickers(l, layout, "picture", poster_fit)[1]] for l in label]
        assert (made[0] != made[1]) == framed, layout


@pytest.mark.parametrize("name", NAMES)
def test_a_frame_on_a_very_thin_poster_picture_does_not_fail(picture, name):
    for size in ((1200, 4), (1200, 20), (1200, 40), (20, 1200)):
        label = core.LabelSpec(layers=layers.encode([layers.Layer("image", path=picture(size=size), fit="cover", frame=name)]))
        for layout in ("1x2", "row3", "3x3"):  # (the smallest, the default and the biggest)
            poster.stickers(label, layout, "picture", "contain")
    for side in range(frames.THINNEST, 40):
        frames.draw(name, (side, side), (40, 40))
        frames.draw(name, (384, side), (384, 40))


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
