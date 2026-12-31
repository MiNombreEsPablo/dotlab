import test from "node:test";
import assert from "node:assert/strict";
import { extent, snapMove } from "../snap.js";

const LABEL = { w: 384, h: 224 };
const ROOM = { x: 8, y: 8, w: 368, h: 208 };
const box = (x, y, w = 40, h = 30, tilt = 0) => ({ x, y, w, h, tilt });
const snap = (b, others = [], reach = 5, axes) => snapMove(b, others, LABEL, ROOM, reach, axes);

test("a layer lands on the label's middle, edges and margin, and a guide says which", () => {
  assert.deepEqual(snap(box(169, 100)), { x: 172, y: 97, guides: [{ axis: "x", at: 192 }, { axis: "y", at: 112 }] });
  assert.equal(snap(box(-2, 60)).x, 0);
  assert.equal(snap(box(7, 60)).x, 8);
  assert.equal(snap(box(342, 60)).x, 344); // its right edge on the label's
});

test("away from every line it stays where the pointer put it", () => {
  assert.deepEqual(snap(box(90, 40)), { x: 90, y: 40, guides: [] });
  assert.equal(snap(box(178, 100)).x, 178); // just past the reach
});

test("it lines up with another layer: edges and middles", () => {
  const other = box(100, 20, 60, 60);
  assert.deepEqual(snap(box(103, 130), [other]).guides, [{ axis: "x", at: 100 }]);
  assert.equal(snap(box(163, 40), [other]).x, 160); // side by side, touching
  assert.equal(snap(box(108, 130), [other]).x, 110); // the same middle
});

test("between two layers it lands in the middle, with both gaps shown", () => {
  const found = snap(box(133, 40), [box(20, 30, 60, 50), box(230, 30, 60, 50)], 5, { x: true, y: false });
  assert.equal(found.x, 135);
  assert.deepEqual(found.guides, [{ axis: "x", from: 80, to: 135, across: 55 }, { axis: "x", from: 175, to: 230, across: 55 }]);
});

test("a layer that isn't beside it doesn't make a gap", () => {
  assert.deepEqual(snap(box(133, 40), [box(20, 150, 60, 50), box(230, 150, 60, 50)], 5, { x: true, y: false }).guides, []);
});

test("no equal gaps while it lies over a layer in between", () => {
  const others = [box(20, 30, 60, 50), box(100, 30, 50, 50), box(230, 30, 60, 50)];
  assert.ok(snap(box(135, 40), others, 5, { x: true, y: false }).guides.every((g) => g.from === undefined));
});

test("a background under everything doesn't take the equal gaps away", () => {
  const others = [box(20, 30, 60, 50), box(230, 30, 60, 50)];
  const alone = snap(box(133, 40), others, 4, { x: true, y: false });
  assert.equal(alone.guides.length, 2);
  for (const under of [box(8, 8, 368, 208), box(-100, -80, 600, 400)]) {
    assert.deepEqual(snap(box(133, 40), [under, ...others], 4, { x: true, y: false }), alone);
  }
  assert.equal(snap(box(281, 40), [box(8, 8, 368, 208), box(150, 30, 60, 50)], 4, { x: true, y: false }).x, 277); // and to the label's edge
});

test("a tilted layer snaps by what it covers", () => {
  const e = extent(box(100, 100, 40, 40, 45));
  assert.ok(Math.abs(e.x1 - e.x0 - 40 * Math.SQRT2) < 1e-9);
  assert.equal(snap(box(9, 60, 40, 40, 45)).x, 8); // its corner (not its box) on the label's edge
});

test("only the directions asked for snap, and the result is whole dots", () => {
  assert.deepEqual(snap(box(169, 100), [], 5, { x: false, y: true }), { x: 169, y: 97, guides: [{ axis: "y", at: 112 }] });
  const odd = snap(box(170, 100, 41, 31));
  assert.ok(Number.isInteger(odd.x) && Number.isInteger(odd.y));
});
