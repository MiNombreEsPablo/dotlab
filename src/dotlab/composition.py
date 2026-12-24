"""Label files: a whole label design saved to / loaded from one self-contained PNG. Window-free.

The file is the label as it prints (a normal 1-bit PNG any viewer or editor opens), with the design stored inside it in
a compressed text chunk (`KEY`), so Dotlab can open it again and keep editing. If another program re-saves the PNG and
drops the chunk, what is left is still a good picture of the label. The design is JSON (unknown fields are ignored, a
newer format is refused) and embeds its image, so the file still works on another machine. Unlike a preset (which lives in
the app's config and only stores a path), nothing in it points at the author's disk.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import re
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

from PIL import Image, PngImagePlugin

from . import doodle, imaging, layers, stickers
from .render import PrinterError, label_bitmap
from .spec import IMAGE_SUFFIXES, LabelSpec

FORMAT = "dotlab-label"
KEY = "dotlab"  # the name of the PNG text chunk
VERSION = 2  # 2: layers (a label file of version 1 still opens)
SUFFIX = ".png"
TOKEN = "embedded:"  # what a layer's picture path says in a label file: the key of the picture stored beside the design
# Pillow refuses text chunks over 1 MB by default; a design with a photo in it is bigger. The file is the user's own.
PngImagePlugin.MAX_TEXT_CHUNK = 64 * 1024 * 1024
PngImagePlugin.MAX_TEXT_MEMORY = 128 * 1024 * 1024


def dumps(spec: LabelSpec) -> bytes:
    """The PNG file's bytes: the printed sticker, with the design inside."""
    spec = replace(spec, doodle=doodle.canonical(spec.doodle), stickers=stickers.canonical(spec.stickers),
                   layers=layers.canonical(spec.layers))  # compact, whichever client drew it
    try:
        picture = label_bitmap(spec)  # rendered with the real image path, before it is replaced by the embedded bytes
    except PrinterError:  # the picture is gone from disk: still save the design, with a preview that lacks it
        picture = label_bitmap(replace(spec, image_path="", layers=layers.map_paths(spec.layers, lambda p: p if Path(p).is_file() else "")))
    data = {"format": FORMAT, "version": VERSION, "spec": asdict(spec)}
    source = Path(spec.image_path) if spec.image_path else None
    if source and source.is_file():
        data["image"] = {"name": source.name, "data": base64.b64encode(source.read_bytes()).decode("ascii")}
        data["spec"]["image_path"] = ""  # a path on this machine means nothing in the file; the bytes travel instead
    embedded: dict[str, str] = {}  # picture path -> the token that stands for it in the layers ("" when the file is gone)

    def token(path: str) -> str:
        if path not in embedded:
            embedded[path] = f"{TOKEN}{len(embedded)}" if Path(path).is_file() else ""  # a path on this machine means nothing in the file
        return embedded[path]

    if spec.layers:
        data["spec"]["layers"] = layers.map_paths(spec.layers, token)
    extra = {tok: {"name": Path(path).name, "data": base64.b64encode(Path(path).read_bytes()).decode("ascii")}
             for path, tok in embedded.items() if tok}  # once per picture, however many layers use it
    if extra:
        data["layer_images"] = extra
    info = PngImagePlugin.PngInfo()
    info.add_text(KEY, json.dumps(data, separators=(",", ":")), zip=True)
    out = io.BytesIO()
    picture.save(out, format="PNG", pnginfo=info)
    return out.getvalue()


def loads(blob: bytes, image_dir: Path | None = None) -> LabelSpec:
    """Read a label file. An embedded image is written under `image_dir` (default: a temp folder)."""
    try:
        picture = Image.open(io.BytesIO(blob))
        picture.load()  # text chunks that come after the pixels are only read now
    except Image.DecompressionBombError as e:  # far bigger than any label: refused before its pixels are decoded
        raise ValueError("not a label file (the picture is far too big to be one)") from e
    except (OSError, ValueError, SyntaxError) as e:  # Pillow's "cannot identify image file" is an OSError
        raise ValueError("not a label file (it isn't a PNG picture)") from e
    text = getattr(picture, "text", {}).get(KEY) if picture.format == "PNG" else None
    if not text:
        raise ValueError("this picture has no Dotlab label inside it (it is only an image)")
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as e:  # not JSON, or nested thousands deep
        raise ValueError(f"the label inside this picture is damaged ({getattr(e, 'msg', 'unreadable')})") from e
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("spec"), dict):
        raise ValueError("not a Dotlab label file")
    version = data.get("version")
    if not isinstance(version, int) or version > VERSION:
        raise ValueError("this file was made by a newer version of Dotlab")
    spec = LabelSpec.from_dict(data["spec"])
    image = data.get("image")
    if isinstance(image, dict):
        try:
            embedded = base64.b64decode(image.get("data", ""), validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError("the embedded image is damaged") from e
        spec.image_path = str(_store_image(str(image.get("name", "")), embedded, image_dir))
    extra = data.get("layer_images")
    if spec.layers:
        stored: dict[str, str] = {}
        for key, item in (extra.items() if isinstance(extra, dict) else ()):
            try:
                blob = base64.b64decode(item.get("data", ""), validate=True)
                stored[key] = str(_store_image(str(item.get("name", "")), blob, image_dir))
            except (AttributeError, TypeError, ValueError, binascii.Error) as e:
                raise ValueError("an embedded image is damaged") from e
        spec.layers = layers.map_paths(spec.layers, lambda path: stored.get(path, ""))  # a path that is not a picture of this file means nothing here
    return spec


def _store_image(name: str, blob: bytes, folder: Path | None) -> Path:
    folder = folder or Path(tempfile.gettempdir()) / "dotlab" / "compositions"
    folder.mkdir(parents=True, exist_ok=True)
    suffix = Path(name).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem)[:40] or "image"
    # The content hash in the name keeps it unique and stable, and nothing from the file picks the directory.
    smaller = imaging.shrunk_suffix(io.BytesIO(blob))  # a full-size photo from a file saved before pictures were shrunk
    suffix = smaller or (suffix if suffix in IMAGE_SUFFIXES else ".png")
    path = folder / f"{hashlib.sha256(blob).hexdigest()[:12]}-{stem}{suffix}"
    if not path.exists():
        if smaller:
            imaging.write_smaller(io.BytesIO(blob), path)
        else:
            path.write_bytes(blob)
    return path


def save(path: Path | str, spec: LabelSpec) -> None:
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(dumps(spec))
    tmp.replace(path)


def load(path: Path | str, image_dir: Path | None = None) -> LabelSpec:
    return loads(Path(path).read_bytes(), image_dir)
