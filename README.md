<p align="center"><img src="src/dotlab/assets/icon-256.png" alt="Dotlab icon" width="96"></p>

# Dotlab

A label studio in your browser for cheap Bluetooth thermal label printers, with a live 1-bit preview of exactly what the
printer will burn. Text, QR codes and images, plus a pile of early-web and cyberpunk styling, and every font can print
Japanese (日本語) and Russian (русский). Nothing to install: open the page, design, print.

**→ <https://dotlab.bugueno.co/>**

<p align="center"><img src="docs/screenshots/dotlab.png" alt="Dotlab: the Layers panel beside a live 1-bit preview of a label with a synthwave background" width="720"></p>

The first (and so far only) supported printer is the **ORGBRO T003**. The name says "dot" because that is all the
printer has: 384 of them across a 58 mm sticker.

## What this is

A fun, Y2K-flavoured label studio: made by a hobbyist for the joy of it, and open to anyone who likes the same corner of
the internet. It aims to stay small and playful. A new feature should be **fun**, or **small and useful**; heavier
"serious label software" ideas (batch printing, databases, accounts) are tagged on the roadmap and only happen if they
stay simple and are fun to build. It's maintained as a hobby, best effort, and nothing here is a promise. Kind issues
and pull requests are welcome.

## Where it works

Printing is **Bluetooth only**, on purpose: it behaves the same everywhere, unlike USB, which needs a different driver
story on every system. In the browser that means Web Bluetooth (BLE), or on desktop also Web Serial over classic Bluetooth, which is what Linux uses.

| Device | Browser | Print from the page? |
|---|---|---|
| **Android** | Chrome or Edge, or the [Android app](https://github.com/bugbros/dotlab/releases/latest/download/dotlab.apk) | ✅ Works. Tested on a Pixel 7a with the real printer. |
| **Windows** | Chrome or Edge | ❔ Should work (Web Bluetooth, or Bluetooth serial after pairing). Not tested yet. |
| **macOS** | Chrome or Edge | ❔ Should work. Not tested yet. |
| **ChromeOS** | Chrome | ❔ Should work. Not tested. |
| **Linux** | Chrome, Chromium | ✅ Works, over Bluetooth serial. Pair the printer in your system's Bluetooth settings once; the browser then lists it. Tested with Chromium 156. |
| **iPhone, iPad** | any | ❌ iOS has no Web Bluetooth in Safari or Chrome. A third-party Web Bluetooth browser (e.g. Bluefy) may work; untested. |
| **Firefox, Safari** | any system | ❌ No Web Bluetooth. You can still design, and save the label as an image. |

Designing works in every modern browser; only the Print button needs Web Bluetooth or Web Serial. The page runs the label engine
(Python, via [Pyodide](https://pyodide.org)) in your browser: the first visit downloads the engine and takes a few
seconds (fonts load as you use them), and nothing you make leaves your device. A service worker keeps the runtime, so repeat visits start faster and the page loads without a network.

## Features

- **Live 1-bit preview** that is the same bitmap that gets printed (what you see is what you stick).
- **Text:** 34 bundled open-licence fonts in seven groups (Cyber, Pixel, Early web, Handwriting, Display, Gothic, Clean), bold/italic, size,
  left/centre/right and top/middle/bottom alignment. Emoji work in every font, drawn in one colour. Latin-only fonts borrow kana and kanji from Zen Kaku Gothic New;
  DotGothic16, Yusei Magic, Dela Gothic One and Stick have their own Japanese. For Russian, a font without Cyrillic
  borrows it from a font of its own style: Russo One for the cyber fonts, Press Start 2P for the pixel ones, hand-drawn
  Neucha for the early-web ones, Caveat for the handwriting ones, Dela Gothic One for the display ones and Old-Slavonic-style Ruslan Display for the
  gothic ones; those, Pacifico, Amatic SC, Stick, DotGothic16 and DejaVu have their own.
- **Effects:** dithered shadow, outline, 3D WordArt, glitch, neon glow, scanline text.
- **Backgrounds:** checker, dots, stripes, dithered gradient, stars, graph paper, scanlines, circuit board, hex grid,
  synthwave sun, vaporwave checkerboard floor, matrix rain, halftone, bricks, waves, zigzag, diamonds, rings, crosshatch, TV static. **Borders:** solid, double, dotted, checker, Win95 bevel, marquee lights,
  cyber panel, HUD brackets, ruler ticks. **Bars:** under-construction hazard stripes.
- **Layers:** text, pictures, QR codes and stickers are all layers, as many as you like (up to 48). Click one on the label to
  select it, drag to move (it snaps to the middle, the edges and the other layers; hold Ctrl to place it freely), drag the corner (or pinch) to resize, arrow keys nudge and Delete removes it; drag a layer's grip in the list to restack it; the same inspector edits any
  of them (position, size, rotate in quarter turns or tilt to any angle (twist two fingers on the label), mirror, flip upside down, order, show/hide, duplicate) plus what is specific to its kind. The **Paper** entry at the
  bottom of the list holds the background, border and bars. Copies, darkness and saved **presets** are next to the Print
  button.
- **Pictures:** add one with *+ Picture*, drag it onto the page or paste it (Ctrl+V); on a phone or tablet, *+ Photo*
  takes one with the camera. Its box takes the picture's shape and keeps it when resized (Shift stretches it). To crop,
  **pinch** the label (Ctrl+scroll with a mouse or trackpad) to zoom in, up to 3× the label, and drag to choose what
  shows: the label's edges do the cropping. *Fill the box* crops to the box instead, with *Crop across* and *Crop down*
  choosing the part (text over it gets a white halo). Phone photos keep their orientation; big ones are shrunk to
  1600 px when added.
- **Picture looks:** *Diffusion* (Floyd–Steinberg, for photos and greys), *Classic Mac* (Atkinson, crisp), *Pattern* coarse
  or fine (ordered Bayer crosshatch) or *Line art* (plain black and white, no dots); brightness, contrast, gamma,
  pixelate, mirror, flip and invert. **Transparent PNGs stay see-through**, so
  the paper and the layers below show through; **Remove background** does the same for a flat-colour background (a
  screenshot, a logo on white) with one slider.
- **Picture shapes:** draw round the part of a picture to keep, or cut it to a heart, star, sparkle, burst, oval, arch, hexagon, diamond, rounded corners or torn
  paper; the paper and the layers below show around it.
- **Picture frames:** an instant photo, a film strip, an old TV with an aerial, or a paused VHS tape. A shape and a frame
  go together: the shape cuts the picture inside the frame.
- **Posters:** *File → Print as poster…* prints the whole label, enlarged, across 2 to 9 stickers (or only its picture).
  Text, QR codes and pictures are drawn afresh at the bigger size, so they get sharper, not blockier. The printer leaves a
  blank strip at each sticker's left and right, so the layouts that join the long edges need no trimming there: stickers in a
  row turned sideways (three make about 8 × 4.8 cm, the shape of a label) or stacked upright. Grids up to 3 × 3 (about 14 ×
  8 cm) do need it. Neighbours overlap by 2 mm, with small ticks that disappear under the next sticker. If the paper runs
  out halfway, go on from that sticker, or print just one again.
- **Stickers:** 79 one-bit stickers in seven themed groups (signs, hearts and faces, treasure and magic…), most from
  Kenney's 1-Bit Pack, from 1× to 9×.
- **Doodle:** freehand ink on the label with brushes, spray, outlined or filled shapes, a paint bucket, 18 dither patterns to paint with (bricks, waves, plus signs, TV static…), Shift for straight lines, squares and circles, a snap-to-grid graph paper mode, with undo and redo (Ctrl+Z, Ctrl+Shift+Z or Ctrl+Y).
- **Templates:** *File → New from template…* has 18 labels to start from: name and gift tags, jam and spice jars, guest
  Wi-Fi with its QR code, moving boxes, a "wanted" poster for your photo… Everything in them can be changed.
- **Remembers your work:** reopen the page and the label you were designing is back, pictures included. *File → New
  label* starts over, and *Edit → Undo* (Ctrl+Z) takes back any change, a deleted layer or a new label included.
- **Save and share:** *Save* writes the label as a normal 1-bit **PNG** with the whole design stored inside it. Any
  image viewer or editor opens it as a picture; Dotlab opens it again for editing (*Open label*, or drop it on the
  page). *Copy image* puts the label on the clipboard, at printed size or enlarged 4×.
- **Installable:** *Help → Install app…* (or your browser's Install / Add to Home screen) gives Dotlab its own icon and a window without the browser bar. It is the same page, so it still updates itself and still works offline; installing is optional.
- **Android app:** [download the APK](https://github.com/bugbros/dotlab/releases/latest/download/dotlab.apk)
  (allow your browser to install unknown apps when Android asks). It opens the same page full screen, so it is always
  up to date; Google Play may come later.
- Looks: Y2K candy plastic in blue or pink, pastel Vaporwave, gunmetal with LCD-green text, a four-shade olive "handheld" look, the cream
  and thick ink outlines of [our studio's page](https://bugueno.co/studio/), or a plain, light look that ignores your OS theme.

## How it works

The T003 speaks TSPL. Dotlab renders a 384×224 dot label (58 mm paper, 203 dpi, 28 mm stickers), turns it into a TSPL
bitmap and sends it over Bluetooth: Web Bluetooth (GATT) or Web Serial (RFCOMM) from the page. The USB stick in the
box holds no label software, only a print driver that sends the same kind of TSPL bitmap
([what it tells us](docs/vendor-driver.md)). See [AGENTS.md](AGENTS.md) for the hardware facts and the code layout.

## From source

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'   # [dev] = pytest
python src/dotlab/web/dev_server.py                          # the page at http://localhost:8000 (Web Bluetooth needs localhost or https)
.venv/bin/pytest                                             # tests, no printer needed
```

On a phone, `adb reverse tcp:8000 tcp:8000` makes `http://localhost:8000` reach your computer's dev server.

## Roadmap

Ordered by priority, with no promised dates. Several ideas are inspired by 90s handheld cameras and their thermal
printers. Each item has tags: `fun` (it's about play), `useful` (it makes the app handier), `polish` (a small quality
fix), `infra` (builds, packaging, CI), `research` (needs hardware or a question answered first) and `big` (a lot of
work to build and to keep working).

**Next**
- [ ] `research` Check Print from Chrome/Edge on real Windows and macOS machines, and fix what turns up. Testers wanted.
- [ ] `polish` Try *Help → Install app…* on real devices (Chrome desktop, Android) and fix what turns up
- [ ] `useful` Open Recent (the page already remembers the label you were on, pictures included)
- [x] `fun` More stickers (79, in themed groups), and every element a movable, resizable layer
- [x] `fun` Poster mode: the label (or one large image) across several stickers, with alignment marks

**Later**
- [ ] `useful` `big` Batch-print from a CSV (`{column}` placeholders in the text and QR fields)
- [x] `useful` Undo/redo for the whole label (the Doodle tab keeps its own, per stroke)
- [ ] `useful` `big` An album: recent and saved labels as a thumbnail gallery
- [ ] `polish` Presets (kept in the browser) and label files overlap: merge them or make the difference obvious
- [x] `infra` An Android app (a Trusted Web Activity of the site, see [`android/`](android/README.md)), sideloaded from GitHub Releases for now
- [ ] `infra` `big` A Play Store listing for that app, for discovery: needs a developer account and a Play closed test first
- [ ] `fun` More themes: Win95/98 grey, and user-defined colour themes
- [ ] `useful` Zoomable preview with a ruler/grid overlay
- [ ] `fun` `big` Webcam capture on desktop: take a photo and print it (`getUserMedia`; phones and tablets already have *Camera*)
- [ ] `polish` Accessibility pass: name the remaining controls, try Orca and NVDA, and show a checkbox's state with a tick as well as colour
- [ ] `polish` A keyboard-shortcuts window (Ctrl+?)

**Needs hardware or research first**
- [ ] `research` Other label sizes and continuous paper: a plain roll prints, but the printer then shows "Label error" and ignores further jobs until restarted (see AGENTS.md); the vendor driver resets tear/peel/cutter and offset on every job, which we don't (`docs/vendor-driver.md`); untested, held until there is a spare roll to try it on; next probe: the full vendor header (`SET RIBBON OFF`, `SET TEAR/PEEL/CUTTER`) on sticker paper first, then on the roll
- [ ] `research` Printing from iOS through a Web Bluetooth browser such as Bluefy
- [ ] `research` Check Bluetooth serial on Windows and macOS Chrome (Web Bluetooth should work there too)
- [ ] `research` `fun` A "cat printer" (GB01, MX-series and similar 58 mm sticker printers) as a second printer: about the same 384 dots across, a documented protocol, and the same audience
- [ ] `research` Other cheap Bluetooth thermal printers (the page's printer code is mostly TSPL plus a few UUIDs)

## Support

Dotlab is free and will stay free, with no ads and no accounts. If it made you smile, you can
[buy me a coffee on Ko-fi](https://ko-fi.com/minombreespablo). Made by Pablo ([bugueno.co](https://bugueno.co)).

## Licence

MIT for the code (see [LICENSE](LICENSE)). The bundled fonts keep their own licences, mostly the SIL Open Font
License; all texts are in `src/dotlab/fonts/LICENSES/`. Most stickers are tiles from [Kenney's 1-Bit Pack](https://kenney.nl/assets/1-bit-pack) (CC0, public domain; text in `src/dotlab/assets/LICENSE.kenney-1-bit-pack.txt`).
