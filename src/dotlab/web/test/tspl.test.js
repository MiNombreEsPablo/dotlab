import test from "node:test";
import assert from "node:assert/strict";
import { inkDots, parseTspl } from "../printer/tspl.js";
import { testPrinterState } from "../printer/test.js";

const encode = (text) => Uint8Array.from(text, (c) => c.charCodeAt(0));

// A job shaped like protocol.tspl's: header lines, BITMAP with raw rows (which may contain CR, LF and commas), PRINT.
function job(rows, widthBytes, { copies = 1, density = 7 } = {}) {
  const head = encode(`SIZE 72 mm,30 mm\r\nGAP 2 mm,0 mm\r\nDIRECTION 1,0\r\nDENSITY ${density}\r\nCLS\r\nBITMAP 0,0,${widthBytes},${rows.length},0,`);
  const tail = encode(`\r\nPRINT ${copies},1\r\n`);
  return Uint8Array.from([...head, ...rows.flat(), ...tail]);
}

test("the commands and the bitmap are read back from a job", () => {
  const parsed = parseTspl(job([[0xff, 0x00], [0x0f, 0xf0]], 2, { copies: 3, density: 4 }));
  assert.deepEqual(parsed.commands, ["SIZE 72 mm,30 mm", "GAP 2 mm,0 mm", "DIRECTION 1,0", "DENSITY 4", "CLS",
    "BITMAP 0,0,2,2,0 …4 bytes", "PRINT 3,1"]);
  assert.equal(parsed.copies, 3);
  assert.equal(parsed.density, 4);
  assert.deepEqual({ ...parsed.bitmap, data: [...parsed.bitmap.data] }, { x: 0, y: 0, width: 16, height: 2, mode: 0, data: [0xff, 0x00, 0x0f, 0xf0] });
  assert.equal(inkDots(parsed.bitmap), 8 + 4 + 4); // bit 0 = black
});

test("bitmap data that looks like a line end or a comma is still data", () => {
  const parsed = parseTspl(job([[13, 10], [44, 44]], 2));
  assert.deepEqual([...parsed.bitmap.data], [13, 10, 44, 44]);
  assert.equal(parsed.commands.at(-1), "PRINT 1,1");
});

test("a job cut short is refused, not guessed at", () => {
  const whole = job([[0, 0], [0, 0]], 2);
  const cut = whole.slice(0, whole.indexOf(0) + 1); // the header and one byte of data
  assert.throws(() => parseTspl(cut), /BITMAP needs 4 bytes/);
});

test("?printer=test turns the test printer on, with an optional state", () => {
  assert.equal(testPrinterState(""), null);
  assert.equal(testPrinterState("?printer=ble"), null);
  assert.equal(testPrinterState("?printer=testing"), null);
  assert.equal(testPrinterState("?printer=test"), "ready");
  assert.equal(testPrinterState("?x=1&printer=test:paper"), "paper");
  assert.equal(testPrinterState("?printer=test:offline"), "offline");
  assert.equal(testPrinterState("?printer=test:nonsense"), "ready");
});
