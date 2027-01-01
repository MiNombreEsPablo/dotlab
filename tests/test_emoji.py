"""Emoji in text: several characters become one drawing, borrowed from the bundled emoji font."""
import pytest
from PIL import Image

from dotlab import api, core, emoji, fonts, layers, render


def one(text):
    """The single character `text` is drawn as; it must come from the emoji font."""
    (ch, asked), = emoji.split(text)
    assert asked and render.covers(emoji.FONT_PATH, ch)
    return ch


def test_the_font_has_everything_the_table_says():
    for ch in emoji._alone() | set(emoji._combined().values()):
        assert render.covers(emoji.FONT_PATH, ch), hex(ord(ch))
    assert (fonts.FONT_DIR / "LICENSES" / "LICENSE.noto-emoji").exists()


def test_plain_text_is_left_alone():
    assert emoji.split("Hi 5#") == [(c, False) for c in "Hi 5#"]
    assert emoji.split("año 日本 Ж") == [(c, False) for c in "año 日本 Ж"]
    assert not emoji.in_text("año 日本 Ж © 5#")


def test_marks_and_skin_tones_leave_the_plain_emoji():
    assert one("❤\ufe0f") == "❤"
    assert one("👍🏽") == "👍"
    assert emoji.split("🏽") == [("🏽", False)]  # a tone by itself is an emoji (a swatch)
    assert emoji.split("☀\ufe0e") == [("☀", False)]  # asked for as text


@pytest.mark.parametrize("text", ["👨\u200d👩\u200d👧", "🇨🇱", "1\ufe0f⃣", "👩🏽\u200d💻", "🏳\ufe0f\u200d🌈", "❤\ufe0f\u200d🔥",
                                  "🏴\U000e0067\U000e0062\U000e0073\U000e0063\U000e0074\U000e007f"])
def test_a_combination_is_one_drawing_of_its_own(text):
    assert ord(one(text)) >= 0xF0000


@pytest.mark.parametrize("text", ["🫱🏻\u200d🫲🏿", "🧑🏻\u200d❤\ufe0f\u200d🧑🏿", "👩🏻\u200d🤝\u200d👨🏿"])
def test_two_people_with_a_tone_each_are_still_one_drawing(text):
    one(text)


def test_people_facing_right_are_one_drawing():
    right = one("🏃\u200d➡\ufe0f")
    assert one("🏃\u200d♀\ufe0f\u200d➡\ufe0f") == one("🏃🏽\u200d♂\ufe0f\u200d➡\ufe0f") == right


def test_a_combination_without_a_drawing_shows_its_parts():
    assert [ch for ch, _ in emoji.split("🐙\u200d🚀")] == ["🐙", "🚀"]


def test_flags_next_to_each_other_stay_apart():
    assert len(emoji.split("🇨🇱🇩🇪")) == 2


@pytest.mark.parametrize("font", [f.family for f in fonts.BUNDLED])
def test_every_font_borrows_emoji(font):
    fs = render._FontSet(core.font_path(font, True)[0], 40, True)
    assert fs.pick("🎉") is fs.emoji() and fs.pick("😀") is fs.emoji()  # (DejaVu Sans has the second one: still borrowed)
    assert fs.pick("A") is fs.primary


def test_lines_of_emoji_do_not_touch():
    label = core.render(core.LabelSpec(text="🚀\n🚀", font="DejaVu Sans")).convert("L").crop((0, 0, core.W, core.SH))
    rows = [min(label.crop((0, y, core.W, y + 1)).tobytes()) < 128 for y in range(core.SH)]
    first, last = rows.index(True), len(rows) - rows[::-1].index(True)
    assert False in rows[first:last]


@pytest.mark.parametrize("effect", core.EFFECTS)
def test_emoji_with_every_effect(effect):
    img = core.render(core.LabelSpec(text="🎉 👍🏽\n🇨🇱", effect=effect))
    assert img.crop((0, 0, core.W, core.SH)).convert("L").getextrema()[0] == 0
    assert img.crop((0, core.SH, core.W, core.H)).convert("L").getextrema() == (255, 255)


def test_the_emoji_font_is_fetched_only_for_a_label_with_emoji():
    def needed(text):
        return api.fonts_needed({"layers": layers.encode([layers.Layer("text", text=text, font="Orbitron")])})

    name = "NotoEmoji-Dotlab[wght].ttf"
    assert name not in needed("Hi 日本 Привет ©")
    assert all(name in needed(text) for text in ("🎉", "❤", "1\ufe0f⃣", "🇨🇱"))


def test_the_same_emoji_prints_the_same_with_or_without_its_tone():
    def draw(text) -> Image.Image:
        return core.render(core.LabelSpec(text=text))

    assert draw("👍🏽").tobytes() == draw("👍").tobytes()
