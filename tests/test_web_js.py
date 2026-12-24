"""The web UI's JavaScript that has no DOM (the doodle's drawing engine, undo, the printers, ...) is tested with Node's own test runner."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _node_major() -> int:
    node = shutil.which("node")
    if node is None:
        return 0
    out = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()  # "v24.18.0"
    return int(out.lstrip("v").split(".")[0] or 0)


@pytest.mark.skipif(_node_major() < 22, reason="needs Node.js 22 or newer (it runs ES modules without a build step)")
def test_the_javascript_passes_its_node_tests():
    result = subprocess.run(["node", "--test", "src/dotlab/web/test/*.test.js"], capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(_node_major() < 22, reason="needs Node.js 22 or newer (it runs ES modules without a build step)")
def test_the_test_printer_reads_back_exactly_what_the_engine_sends(tmp_path):
    """The test printer (web/printer/test.js) shows a job by parsing the engine's real TSPL bytes in JavaScript. If
    protocol.tspl changes its format, this fails instead of the test printer silently showing something else."""
    import json

    from dotlab import api
    from dotlab.render import render, to_bitmap
    from dotlab.spec import H, W

    label = {"text": "TEST\nPRINTER", "effect": "outline", "copies": 2, "density": 5}
    job = tmp_path / "job.bin"
    job.write_bytes(api.tspl_bytes(label))
    script = (
        "import { readFileSync } from 'node:fs';"
        f"import {{ parseTspl, inkDots }} from {json.dumps((ROOT / 'src/dotlab/web/printer/tspl.js').as_uri())};"
        f"const job = parseTspl(new Uint8Array(readFileSync({json.dumps(str(job))})));"
        "const { width, height, data } = job.bitmap;"
        "console.log(JSON.stringify({ width, height, copies: job.copies, density: job.density, ink: inkDots(job.bitmap),"
        " data: Buffer.from(data).toString('hex') }));"
    )
    result = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert result.returncode == 0, result.stderr
    seen = json.loads(result.stdout)
    sent = to_bitmap(render(api.label_from_json(label))).tobytes()  # 1 = white: what protocol.tspl packs into BITMAP
    assert (seen["width"], seen["height"], seen["copies"], seen["density"]) == (W, H, 2, 5)
    assert bytes.fromhex(seen["data"]) == sent
    assert 0 < seen["ink"] < W * H
