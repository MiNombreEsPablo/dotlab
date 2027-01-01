"""Emoji in text. They are drawn from one bundled one-colour font (Noto Emoji, made smaller by tools/make_emoji.py),
whatever the text's own font is, as Japanese and Russian letters are borrowed.

An emoji can be several characters: a mark that asks for the emoji look (U+FE0F), a skin tone, people joined into a family
(U+200D), two letters for a flag. `split` turns each into the one character that stands for its drawing.
"""
from __future__ import annotations

import functools

from .emoji_table import ALONE, COMBINED
from .fonts import FONT_DIR

FONT_PATH = str(FONT_DIR / "NotoEmoji-Dotlab[wght].ttf")
SCALE = 0.8  # of the text's size: as tall as a capital and a descender together, so lines of them don't touch

_LOOKS = "\ufe0e\ufe0f"  # "as text", "as an emoji"
_JOINER = "\u200d"


def _is_tone(ch: str) -> bool:
    return "\U0001f3fb" <= ch <= "\U0001f3ff"


def _is_tag(ch: str) -> bool:
    return "\U000e0020" <= ch <= "\U000e007f"  # spells the region in a flag such as Scotland's


@functools.cache
def _alone() -> frozenset[str]:
    codes: set[str] = set()
    for part in ALONE.split():
        first, _, last = part.partition("-")
        codes.update(map(chr, range(int(first, 16), int(last or first, 16) + 1)))
    return frozenset(codes)


@functools.cache
def _combined() -> dict[str, str]:
    pairs = (entry.split("=") for entry in COMBINED.split())
    return {"".join(chr(int(c, 16)) for c in row.split("+")): chr(int(one, 16)) for row, one in pairs}


def is_emoji(ch: str) -> bool:
    """Can the emoji font draw this character (on its own)?"""
    return ch in _alone()


def is_always_emoji(ch: str) -> bool:
    """The pictures, as opposed to the older signs (a heart, a sun, an arrow) that ordinary fonts have too. They come from
    the emoji font even when the text's own font has some of them (DejaVu Sans has the faces), so they match each other."""
    return ch >= "\U0001f000" and is_emoji(ch)


@functools.lru_cache(maxsize=256)  # the same lines are asked for at every size tried
def split(line: str) -> list[tuple[str, bool]]:
    """[(character to draw, must it come from the emoji font)] for a line of text."""
    if line.isascii():
        return [(ch, False) for ch in line]
    chars: list[str] = []
    asked: list[bool] = []  # asked for as an emoji
    for ch in line:
        after_emoji = bool(chars) and is_emoji(chars[-1])
        if ch in _LOOKS:
            if after_emoji and ch == "\ufe0f":
                asked[-1] = True
        elif _is_tone(ch) and after_emoji and not _is_tone(chars[-1]):  # says nothing in one colour
            asked[-1] = True
        else:
            chars.append(ch)
            asked.append(False)
    combined, longest = _combined(), max(map(len, _combined()))
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(chars):
        for n in range(min(longest, len(chars) - i), 1, -1):
            one = combined.get("".join(chars[i:i + n]))
            if one:
                out.append((one, True))
                i += n
                break
        else:
            if chars[i] != _JOINER and not _is_tag(chars[i]):  # a combination without a drawing: its parts, side by side
                out.append((chars[i], asked[i]))
            i += 1
    return out


def in_text(text: str) -> bool:
    """May drawing this text need the emoji font?"""
    return any(asked or is_emoji(ch) for ch, asked in split(text))
