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

test("cancelling while the picture loads frees the button at once, and the late picture is dropped", async () => {
  class Fake extends EventTarget { // just enough of an element
    open = false;
    returnValue = "";
    textContent = "";
    showModal() { this.open = true; }
    close(value) { this.open = false; this.returnValue = value; this.dispatchEvent(new Event("close")); }
    click() { this.dispatchEvent(new Event("click")); }
    setAttribute() {}
    getContext() { return new Proxy({}, { get: () => () => {}, set: () => true }); }
  }
  const nodes = new Map();
  const node = (id) => nodes.get(id) || nodes.set(id, new Fake()).get(id);
  const saved = [globalThis.document, globalThis.createImageBitmap];
  globalThis.document = { getElementById: node, createElement: () => new Fake() };
  const closed = [];
  globalThis.createImageBitmap = async (blob) => ({ width: 30, height: 20, close: async () => closed.push(await blob.text()) });
  try {
    const loads = [];
    const said = [];
    const engine = { pictureBytes: () => new Promise((resolve, reject) => loads.push({ resolve, reject })) };
    const settle = () => new Promise((resolve) => setTimeout(resolve, 5));
    const { root: button } = createOutlineDialog({ engine, say: (text) => said.push(text) }).make({ name: "outline", tip: "" }, () => {}, () => "a.png");
    for (let i = 0; i < 2; i++) { // cancelled twice, before anything has loaded
      button.click();
      assert.ok(node("outline").open, `opening ${i + 1}`);
      node("outline-cancel").click();
      await settle();
    }
    button.click();
    assert.ok(node("outline").open);
    loads[0].resolve("first");
    loads[1].reject(new Error("too late to matter"));
    await settle();
    assert.deepEqual([closed, said, node("outline-status").textContent], [["first"], [], "Loading the picture…"]);
    loads[2].resolve("third");
    await settle();
    assert.deepEqual([node("outline").open, node("outline-status").textContent, closed], [true, "", ["first"]]);
  } finally {
    [globalThis.document, globalThis.createImageBitmap] = saved;
  }
});
