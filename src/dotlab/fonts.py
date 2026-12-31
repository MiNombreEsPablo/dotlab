"""Fonts shipped with the app, so labels print the same on any machine (and so nothing depends on system fonts or
fontconfig, which Windows and macOS lack).

All are SIL OFL (DejaVu: its own free licence) (licence texts in fonts/LICENSES). Latin-only display fonts borrow Japanese glyphs from
FALLBACK_JA at render time, and the `ja` ones cover Japanese themselves. Russian works the same way, except that the
letters a font lacks come from a font in its own style (`CYRILLIC_FALLBACK`, one per category: a pixel font borrows
pixel Cyrillic, a blackletter one Old-Slavonic-style Cyrillic), and the `ru` ones cover Cyrillic themselves.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FONT_DIR = Path(__file__).with_name("fonts")


@dataclass(frozen=True)
class BundledFont:
    family: str
    category: str
    files: dict[str, str]  # "regular" | "bold" | "italic" | "bolditalic" -> file in FONT_DIR
    ja: bool = False  # covers kana and kanji itself
    ru: bool = False  # covers the Russian alphabet itself
    note: str = ""
    license: str = ""  # file in FONT_DIR/LICENSES; default LICENSE.<family slug>

    @property
    def license_file(self) -> str:
        return self.license or f"LICENSE.{self.family.lower().replace(' ', '-')}"

    def pick(self, bold: bool, italic: bool) -> tuple[str, bool]:
        """(path, has_native_slant), degrading gracefully when a style isn't shipped."""
        chain = {
            (True, True): ("bolditalic", "bold", "italic", "regular"),
            (True, False): ("bold", "regular"),
            (False, True): ("italic", "regular"),
            (False, False): ("regular",),
        }[(bold, italic)]
        key = next(k for k in chain if k in self.files)
        return str(FONT_DIR / self.files[key]), "italic" in key


CYBER, PIXEL, WEB, HAND, DISPLAY, GOTHIC, CLEAN = (
    "Cyber / sci-fi", "Pixel / arcade", "Early web", "Handwriting", "Display", "Gothic", "Clean")

BUNDLED = (
    BundledFont("Orbitron", CYBER, {"regular": "Orbitron[wght].ttf"}, note="variable weight"),
    BundledFont("Audiowide", CYBER, {"regular": "Audiowide-Regular.ttf"}),
    BundledFont("Oxanium", CYBER, {"regular": "Oxanium[wght].ttf"}, note="variable weight"),
    BundledFont("Share Tech Mono", CYBER, {"regular": "ShareTechMono-Regular.ttf"}),
    BundledFont("Rajdhani", CYBER, {"regular": "Rajdhani-Regular.ttf", "bold": "Rajdhani-Bold.ttf"}),
    BundledFont("Russo One", CYBER, {"regular": "RussoOne-Regular.ttf"}, ru=True),
    BundledFont("Press Start 2P", PIXEL, {"regular": "PressStart2P-Regular.ttf"}, ru=True),
    BundledFont("VT323", PIXEL, {"regular": "VT323-Regular.ttf"}),
    BundledFont("Silkscreen", PIXEL, {"regular": "Silkscreen-Regular.ttf", "bold": "Silkscreen-Bold.ttf"}),
    BundledFont("Pixelify Sans", PIXEL, {"regular": "PixelifySans[wght].ttf"}, note="variable weight"),
    BundledFont("DotGothic16", PIXEL, {"regular": "DotGothic16-Regular.ttf"}, ja=True, ru=True),
    BundledFont(
        "Comic Neue", WEB,
        {"regular": "ComicNeue-Regular.ttf", "bold": "ComicNeue-Bold.ttf",
         "italic": "ComicNeue-Italic.ttf", "bolditalic": "ComicNeue-BoldItalic.ttf"},
    ),
    BundledFont("Bangers", WEB, {"regular": "Bangers-Regular.ttf"}),
    BundledFont("Righteous", WEB, {"regular": "Righteous-Regular.ttf"}),
    BundledFont("Yusei Magic", WEB, {"regular": "YuseiMagic-Regular.ttf"}, ja=True, note="marker"),
    BundledFont("Neucha", WEB, {"regular": "Neucha.ttf"}, ru=True, note="hand-drawn"),
    BundledFont("Caveat", HAND, {"regular": "Caveat[wght].ttf"}, ru=True, note="variable weight"),
    BundledFont("Pacifico", HAND, {"regular": "Pacifico-Regular.ttf"}, ru=True),
    BundledFont("Dancing Script", HAND, {"regular": "DancingScript[wght].ttf"}, note="variable weight"),
    BundledFont("Amatic SC", HAND, {"regular": "AmaticSC-Bold.ttf"}, ru=True, note="its bold only: the regular is very thin"),
    BundledFont("Fredoka", DISPLAY, {"regular": "Fredoka[wdth,wght].ttf"}, note="rounded, variable weight; the Bug Brothers look uses it too"),
    BundledFont("Bungee", DISPLAY, {"regular": "Bungee-Regular.ttf"}),
    BundledFont("Black Ops One", DISPLAY, {"regular": "BlackOpsOne-Regular.ttf"}),
    BundledFont("Monoton", DISPLAY, {"regular": "Monoton-Regular.ttf"}),
    BundledFont("Major Mono Display", DISPLAY, {"regular": "MajorMonoDisplay-Regular.ttf"}),
    BundledFont("Dela Gothic One", DISPLAY, {"regular": "DelaGothicOne-Regular.ttf"}, ja=True, ru=True),
    BundledFont("Stick", DISPLAY, {"regular": "Stick-Regular.ttf"}, ja=True, ru=True),
    BundledFont("Cinzel", GOTHIC, {"regular": "Cinzel[wght].ttf"}, note="variable weight"),
    BundledFont("UnifrakturMaguntia", GOTHIC, {"regular": "UnifrakturMaguntia-Book.ttf"}),
    BundledFont("Pirata One", GOTHIC, {"regular": "PirataOne-Regular.ttf"}),
    BundledFont("Ruslan Display", GOTHIC, {"regular": "RuslanDisplay-Regular.ttf"}, ru=True, note="Old Slavonic"),
    BundledFont(
        "DejaVu Sans", CLEAN,
        {"regular": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf",
         "italic": "DejaVuSans-Oblique.ttf", "bolditalic": "DejaVuSans-BoldOblique.ttf"},
        license="LICENSE.dejavu", ru=True,
    ),
    BundledFont(
        "DejaVu Sans Mono", CLEAN, {"regular": "DejaVuSansMono.ttf", "bold": "DejaVuSansMono-Bold.ttf"},
        license="LICENSE.dejavu", ru=True,
    ),
    BundledFont(
        "Zen Kaku Gothic New", CLEAN,
        {"regular": "ZenKakuGothicNew-Regular.ttf", "bold": "ZenKakuGothicNew-Bold.ttf"}, ja=True, ru=True,
    ),
)

FALLBACK_JA = next(f for f in BUNDLED if f.family == "Zen Kaku Gothic New")
_BY_FAMILY = {f.family.casefold(): f for f in BUNDLED}
# Where a font without Russian borrows its Cyrillic: a font of its own style (a font with `ru` keeps its own)
CYRILLIC_FALLBACK = {CYBER: "Russo One", PIXEL: "Press Start 2P", WEB: "Neucha", HAND: "Caveat", DISPLAY: "Dela Gothic One",
                     GOTHIC: "Ruslan Display", CLEAN: "DejaVu Sans"}
_BY_FILE = {name: f for f in BUNDLED for name in f.files.values()}


def is_cyrillic(ch: str) -> bool:
    return "\u0400" <= ch <= "\u052f"  # Cyrillic and its supplement


def cyrillic_fallback(path: str, bold: bool) -> str | None:
    """The file a bundled font at `path` borrows Cyrillic from (in its own style), or None (it has the whole Russian
    alphabet, or isn't bundled). A font with only part of it (Pixelify Sans lacks О and П) borrows all of it, so one
    word never mixes two fonts."""
    owner = _BY_FILE.get(Path(path).name) if Path(path).parent == FONT_DIR else None
    if owner is None or owner.ru:
        return None
    return _BY_FAMILY[CYRILLIC_FALLBACK[owner.category].casefold()].pick(bold, False)[0]


def bundled_font(family: str) -> BundledFont | None:
    return _BY_FAMILY.get(family.casefold())


def categories() -> list[tuple[str, list[str]]]:
    """[(category, [family, ...])] in display order, for the GUI picker."""
    order = (CYBER, PIXEL, WEB, HAND, DISPLAY, GOTHIC, CLEAN)
    return [(cat, [f.family for f in BUNDLED if f.category == cat]) for cat in order]
