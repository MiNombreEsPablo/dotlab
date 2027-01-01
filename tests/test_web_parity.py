"""The browser's engine (Pyodide) must draw the same dots as the native one.

It needs Node and Pyodide's npm package, and the network (Pyodide fetches its wheels), so it only runs when
DOTLAB_PARITY_PYODIDE names a folder where `npm install pyodide@<the version the site uses>` was done (CI's web-parity job
does this). The cases are the ones checked bit for bit by hand: text in DejaVu Sans, every effect, border and
background, alignments, a QR code, a doodle; each as the old fields and as the layers the page makes of them, plus layers
that are turned, tilted, mirrored and inverted. The native qrcode must be the one the site ships. Not here, on purpose: the fonts whose glyphs sit a dot apart (FreeType
2.13 in Pyodide, a newer one natively) and pictures that need a non-square resize (a newer Pillow resamples differently).
Both are documented in AGENTS.md.
"""
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest
from PIL import Image

from dotlab import api, doodle, layers, spec, templates

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = "{package}"  # in a case: the folder of the dotlab package, which is another one in Pyodide
PYODIDE = os.environ.get("DOTLAB_PARITY_PYODIDE")

SHIFTED_FONTS = {"Orbitron", "Pixelify Sans", "Bungee", "Monoton", "Caveat", "Dancing Script", "Cinzel", "Russo One", "Pirata One",
                 "Ruslan Display"}  # (see the top of this file)

pytestmark = pytest.mark.skipif(not PYODIDE, reason="set DOTLAB_PARITY_PYODIDE to a folder with `npm install pyodide`")


def _cases() -> dict:
    cases = {"default": {"text": "Hello"}, "qr": {"qr": "https://example.com/x"}, "qr+text+bars": {"qr": "hi", "text": "scan me", "bars": True}}
    cases["multi italic"] = {"text": "line one\nline two\nthree", "italic": True, "bold": False, "size": 40, "align": "left", "valign": "top"}
    cases["emoji"] = {"text": "Hi 🎉 ❤\ufe0f 👍🏽\n👨\u200d👩\u200d👧 🇨🇱 1\ufe0f⃣"}
    for effect in spec.EFFECTS:
        cases[f"effect {effect}"] = {"text": "Glitch 99", "effect": effect}
    for style in spec.BORDER_STYLES:
        cases[f"border {style}"] = {"text": "Box", "border": True, "border_style": style}
    for background in spec.BACKGROUNDS:
        cases[f"background {background}"] = {"text": "BG", "background": background}
    for align in spec.ALIGNMENTS:
        for valign in spec.VALIGNMENTS:
            cases[f"align {align} {valign}"] = {"text": "a\nbb", "align": align, "valign": valign}
    ink = Image.new("L", (spec.W, spec.SH), 0)
    ink.paste(255, (30, 30, 200, 60))
    ink.paste(255, (250, 100, 270, 200))
    cases["doodle"] = {"text": "Hi", "doodle": doodle.encode(ink)}
    cases.update({f"{name}, as layers": json.loads(api.migrate(raw)) for name, raw in list(cases.items())})
    for name, look in {"rot 90": {"rot": 90}, "rot 180": {"rot": 180}, "rot 270": {"rot": 270}, "tilt": {"tilt": 20},
                       "mirror": {"mirror": True}, "flip": {"flip": True}}.items():
        cases[f"layers {name}"] = {"layers": layers.encode([
            layers.Layer("text", 8, 8, 200, 100, text="Turn me", **look), layers.Layer("qr", 230, 10, 120, 120, data="hi", **look),
            layers.Layer("sticker", 60, 130, name="cat", scale=4, **look)])}
    cases["layers inverted"] = {"background": "checker", "layers": layers.encode([
        layers.Layer("text", text="White", invert=True), layers.Layer("sticker", 10, 10, name="star", scale=3, invert=True)])}
    for shape in spec.SHAPES:  # a picture both engines have, at its own size (256 dots: no resize), cut to each shape
        cases[f"shape {shape}"] = {"layers": layers.encode([layers.Layer("image", 60, -16, 256, 256, path=f"{PACKAGE}/assets/icon-256.png", shape=shape)])}
    cases["shape drawn"] = {"layers": layers.encode([layers.Layer("image", 60, -16, 256, 256, path=f"{PACKAGE}/assets/icon-256.png", shape="drawn",
                                                                  outline="203,117 871,290 640,903 377,610 90,820 260,40")])}
    for frame in spec.FRAMES:  # black where the frame covers, all white inside: a window isn't always
        # square, and that resize differs between Pillow versions (see the top of this file), so the picture is left out
        cases[f"frame {frame}"] = {"layers": layers.encode([layers.Layer("image", 60, 4, 216, 216, path=f"{PACKAGE}/assets/icon-256.png",
                                                                         frame=frame, dither="threshold", threshold=0)])}
    cases.update({f"template {t.key}": asdict(t.label) for t in templates.TEMPLATES
                  if not SHIFTED_FONTS & {layer.font for layer in layers.parse(t.label.layers)}})
    return cases


def _qrcode_the_site_ships() -> str:
    web = str(ROOT / "src" / "dotlab" / "web")
    sys.path.insert(0, web)
    try:
        import build_site
    finally:
        sys.path.remove(web)
    return build_site.QRCODE_REQUIREMENT


def test_the_web_engine_draws_the_same_dots_as_the_native_one(tmp_path):
    shipped = _qrcode_the_site_ships()
    installed = f"qrcode=={importlib.metadata.version('qrcode')}"
    assert installed == shipped, f"this test compares with the site's {shipped}: pip install {shipped}"  # (another version may choose another QR mask)
    cases = _cases()
    (tmp_path / "cases.json").write_text(json.dumps(cases))
    node = subprocess.run(
        ["node", str(ROOT / "src" / "dotlab" / "web" / "test" / "parity.mjs"), str(tmp_path / "cases.json"), str(tmp_path / "out.json"),
         str(ROOT / "src" / "dotlab"), PYODIDE, shipped],
        capture_output=True, text=True, timeout=600)
    assert node.returncode == 0, node.stdout[-2000:] + node.stderr[-2000:]
    web = json.loads((tmp_path / "out.json").read_text())
    native = {name: hashlib.sha256(api.preview_pixels(json.dumps(raw).replace(PACKAGE, str(ROOT / "src" / "dotlab")))).hexdigest()[:16]
              for name, raw in cases.items()}
    assert set(web) == set(native)
    differing = sorted(name for name in native if native[name] != web[name])
    assert not differing, f"{len(differing)} of {len(native)} labels differ between Pyodide and the native engine: {differing}"
