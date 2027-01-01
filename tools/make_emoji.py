"""Make the bundled emoji font and its table from Google's Noto Emoji (one colour, OFL):

    python tools/make_emoji.py "NotoEmoji[wght].ttf"     (from https://github.com/google/fonts/tree/main/ofl/notoemoji)

An emoji made of several characters (a family, a flag, a keycap) is a ligature in that font, which only a shaping engine
can reach, and Dotlab's text layout is Pillow's BASIC one on purpose (see AGENTS.md). So each of those drawings gets a
code point of its own here, in a private area, and src/dotlab/emoji_table.py says which characters stand for which. What
Dotlab never draws (skin tones, vertical text, the ligature rules) is left out of the font.
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import cmap_format_12

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "dotlab"
PRIVATE = 0xF0000  # where the combined drawings go
TONES = range(0x1F3FB, 0x1F400)
JOINER = 0x200D
NOT_EMOJI = {0xA9, 0xAE, 0x200D, 0x20E3, 0xFE0E, 0xFE0F}  # (c) and (r) are every font's own; the rest only join or mark others


def as_typed(codes: list[int]) -> tuple[int, ...]:
    """A ligature's characters as `emoji.split` looks them up: without skin tones, and with every joiner (the font leaves
    some out, as in runner + woman + joiner + arrow, because another of its rules has taken them by then)."""
    codes = [c for c in codes if c not in TONES]
    typed = codes[:1]
    for code in codes[1:]:
        if JOINER in codes and JOINER not in (code, typed[-1]):
            typed.append(JOINER)
        typed.append(code)
    return tuple(typed)


def main(source: str) -> None:
    font = TTFont(source)
    cmap = font.getBestCmap()
    char_of = {}
    for code, glyph in sorted(cmap.items()):
        char_of.setdefault(glyph, code)
    alone = {c: g for c, g in cmap.items() if c > 0x7F and c not in NOT_EMOJI and not 0xE0000 <= c <= 0xE007F}
    combined, toned = {}, {}
    for lookup in font["GSUB"].table.LookupList.Lookup:
        for table in lookup.SubTable:
            table = getattr(table, "ExtSubTable", table)
            for first, ligatures in getattr(table, "ligatures", {}).items():
                for ligature in ligatures:
                    codes = [char_of[g] for g in [first, *ligature.Component]]
                    typed = as_typed(codes)
                    if len(typed) > 1 and ligature.LigGlyph != "unknownFlag":
                        (toned if any(c in TONES for c in codes) else combined).setdefault(typed, ligature.LigGlyph)
    combined = {**toned, **combined}  # (some, such as two hands shaking, the font only has with tones)

    own = {}  # drawing -> the character that stands for it
    for codes, glyph in sorted(combined.items()):
        if glyph not in own:
            own[glyph] = char_of[glyph] if char_of.get(glyph) in alone else PRIVATE + sum(c >= PRIVATE for c in own.values())
    characters = {**alone, **{code: glyph for glyph, code in own.items()}}

    options = subset.Options(layout_features=[], glyph_names=False, notdef_outline=True, hinting=False)
    options.drop_tables += ["GSUB", "VVAR", "vhea", "vmtx"]
    cutter = subset.Subsetter(options)
    wide = cmap_format_12(12)
    wide.platformID, wide.platEncID, wide.language, wide.format, wide.reserved, wide.length, wide.nGroups = 3, 10, 0, 12, 0, 0, 0
    wide.cmap = characters
    font["cmap"].tables = [wide]
    cutter.populate(unicodes=characters)
    cutter.subset(font)
    font.save(PACKAGE / "fonts" / "NotoEmoji-Dotlab[wght].ttf")

    ranges = []
    for code in sorted(alone):
        if ranges and code == ranges[-1][1] + 1:
            ranges[-1][1] = code
        else:
            ranges.append([code, code])
    alone_text = " ".join(f"{a:x}" if a == b else f"{a:x}-{b:x}" for a, b in ranges)
    combined_text = " ".join(f"{'+'.join(f'{c:x}' for c in codes)}={own[glyph]:x}" for codes, glyph in sorted(combined.items()))

    def block(text: str) -> str:
        return "\n".join(textwrap.wrap(text, 118, break_long_words=False, break_on_hyphens=False))

    (PACKAGE / "emoji_table.py").write_text(
        '"""What the bundled emoji font can draw. Made by tools/make_emoji.py: don\'t edit. Read by emoji.py."""\n\n'
        f'# code points, in hex\nALONE = """\n{block(alone_text)}\n"""\n\n'
        "# characters in a row = the one that stands for their drawing (without the U+FE0F marks; either way round, as in the font)\n"
        f'COMBINED = """\n{block(combined_text)}\n"""\n', encoding="utf-8")
    print(f"{len(alone)} emoji, {len(combined)} combinations, {sum(c >= PRIVATE for c in own.values())} drawings of their own")


if __name__ == "__main__":
    main(sys.argv[1])
