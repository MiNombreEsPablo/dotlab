import test from "node:test";
import assert from "node:assert/strict";
import { createOutlineDialog, fromText, simplify, thinned, toText, usable } from "../outline.js";

const circle = Array.from({ length: 700 }, (_, i) => [500 + 400 * Math.cos((i / 700) * 2 * Math.PI), 500 + 400 * Math.sin((i / 700) * 2 * Math.PI)]);

test("a drawn line is stored with far fewer points, and stays where it was drawn", () => {
  const thin = simplify(circle);
  assert.ok(thin.length < 80 && thin.length > 12, `${thin.length} points`);
  for (let i = 0; i < thin.length; i++) { // the middle of each stretch is still on the circle
    const [[ax, ay], [bx, by]] = [thin[i], thin[(i + 1) % thin.length]];
    assert.ok(Math.abs(Math.hypot((ax + bx) / 2 - 500, (ay + by) / 2 - 500) - 400) < 3);
  }
});

test("a line that ends where it began is not lost", () => {
  assert.equal(simplify([[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]).length, 5);
});

test("the text is whole thousandths, and reads back", () => {
  assert.equal(toText([[0.4, 999.6], [12, 34]]), "0,1000 12,34");
  assert.deepEqual(fromText("0,1000 12,34"), [[0, 1000], [12, 34]]);
  assert.deepEqual(fromText(""), []);
});

test("a very detailed line is thinned until the engine reads all of it", () => {
  const furry = Array.from({ length: 6000 }, (_, i) => { // 400 hairs, in whole pixels of a small window
    const a = (i / 6000) * 2 * Math.PI;
    const r = 0.35 + 0.08 * Math.sin(a * 400);
    return [Math.round((0.5 + r * Math.cos(a)) * 340) / 0.34, Math.round((0.5 + r * Math.sin(a)) * 227) / 0.227];
  });
  assert.ok(simplify(furry).length > 1000);
  const line = thinned(furry);
  assert.ok(line.length <= 500 && line.length > 50 && usable(line), `${line.length} points`);
  assert.deepEqual(thinned(circle), simplify(circle)); // (a simple one keeps all its detail)
});

test("a tap or a scratch goes round nothing", () => {
  assert.ok(usable(circle));
  assert.ok(!usable([]) && !usable([[5, 5], [6, 6], [5, 6]]) && !usable([[0, 0], [900, 0], [400, 5]]));
  assert.ok(!usable([[100, 100], [300, 310], [500, 490], [800, 800]]) && !usable([[0, 0], [900, 900], [5, 0]]));
  assert.ok(usable([[0, 0], [900, 900], [860, 940]])); // (thin, but it has an inside)
});

// The window with a page around it just real enough: what it stored, what it said, the pictures it freed, the loads it asked for
async function withWindow(run) {
  class Fake extends EventTarget { // just enough of an element
    open = false;
    textContent = "";
    showModal() { this.open = true; }
    close() { this.open = false; setTimeout(() => this.dispatchEvent(new Event("close")), 10); } // (late, as in a browser)
    click() { this.dispatchEvent(new Event("click")); }
    setAttribute() {}
    getContext() { return new Proxy({}, { get: () => () => {}, set: () => true }); }
  }
  const nodes = new Map();
  const node = (id) => nodes.get(id) || nodes.set(id, new Fake()).get(id);
  const saved = [globalThis.document, globalThis.createImageBitmap, globalThis.Path2D];
  globalThis.Path2D = class { lineTo() {} closePath() {} };
  globalThis.document = { getElementById: node, createElement: () => new Fake() };
  const closed = [];
  globalThis.createImageBitmap = async (blob) => ({ width: 30, height: 20, close: async () => closed.push(await blob.text()) });
  try {
    const [loads, said, stored] = [[], [], []];
    const engine = { pictureBytes: () => new Promise((resolve, reject) => loads.push({ resolve, reject })) };
    const layer = { path: "a.png", outline: "" };
    const at = { layer }; // what the label has now
    const control = createOutlineDialog({ engine, say: (text) => said.push(text) }).make({ name: "outline", tip: "" }, () => stored.push(layer.outline), () => at.layer);
    const canvas = node("outline-canvas");
    canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 100 });
    const pointer = (type, x, y) => canvas.dispatchEvent(Object.assign(new Event(type), { button: 0, pointerId: 1, clientX: x, clientY: y }));
    await run({
      loads, said, stored, closed, layer, at, press: () => control.root.click(), click: (id) => node(id).click(),
      dialog: node("outline"), status: () => node("outline-status").textContent,
      settle: (ms = 2) => new Promise((resolve) => setTimeout(resolve, ms)),
      stroke() { pointer("pointerdown", 10, 10); pointer("pointermove", 90, 10); pointer("pointermove", 90, 90); pointer("pointerup", 90, 90); },
    });
  } finally {
    [globalThis.document, globalThis.createImageBitmap, globalThis.Path2D] = saved;
  }
}

test("cancelling while the picture loads frees the button, and what arrives late is dropped", () => withWindow(async (w) => {
  for (let i = 0; i < 2; i++) { // cancelled twice, before anything has loaded
    w.press();
    assert.ok(w.dialog.open, `opening ${i + 1}`);
    w.click("outline-cancel");
    await w.settle(30);
  }
  w.press();
  w.loads[0].resolve("first");
  w.loads[1].reject(new Error("too late to matter"));
  await w.settle();
  assert.deepEqual([w.dialog.open, w.closed, w.said, w.status()], [true, ["first"], [], "Loading the picture…"]);
  w.loads[2].resolve("third");
  await w.settle();
  assert.deepEqual([w.dialog.open, w.status(), w.closed], [true, "", ["first"]]);
}));

for (const [how, shut] of [["Cancel", (w) => w.click("outline-cancel")], ["Escape", (w) => w.dialog.close()]]) {
  test(`opened again right after ${how}, before the browser says it closed, the new line is stored`, () => withWindow(async (w) => {
    w.press();
    shut(w);
    w.press();
    await w.settle(30); // the late "close" of the first opening
    assert.ok(w.dialog.open);
    w.loads[0].resolve("first");
    w.loads[1].resolve("second");
    await w.settle();
    w.stroke();
    w.click("outline-use");
    w.press(); // and again, before that one's "close"
    await w.settle(30);
    assert.deepEqual([w.stored, w.closed, w.dialog.open], [["100,100 900,100 900,900"], ["first", "second"], true]);
  }));
}

for (const [what, change, kept] of [
  ["nothing changed", () => {}, true],
  ["another picture took its place", (w) => { w.layer.path = "b.png"; }, false],
  ["its layer is gone", (w) => { w.at.layer = null; }, false],
]) {
  test(`cut out when ${what} behind the window: ${kept ? "stored" : "not stored, and said so"}`, () => withWindow(async (w) => {
    w.press();
    w.loads[0].resolve("picture");
    await w.settle();
    w.stroke();
    change(w);
    w.click("outline-use");
    await w.settle();
    assert.equal(w.layer.outline, kept ? "100,100 900,100 900,900" : "");
    assert.deepEqual([w.stored.length, w.said.length], kept ? [1, 0] : [0, 1]);
    w.at.layer = Object.assign(w.layer, { path: "a.png" });
    w.press(); // the same line again: nothing to store, but a changed picture is still told
    w.loads[1].resolve("picture");
    await w.settle();
    if (!kept) w.stroke();
    w.click("outline-use");
    await w.settle();
    assert.deepEqual([w.stored.length, w.said.length], kept ? [1, 0] : [1, 1]);
    w.press();
    w.loads[2].resolve("picture");
    await w.settle();
    change(w);
    w.click("outline-use");
    await w.settle();
    assert.deepEqual([w.stored.length, w.said.length], kept ? [1, 0] : [1, 2]);
  }));
}
