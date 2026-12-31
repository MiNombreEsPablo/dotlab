import test from "node:test";
import assert from "node:assert/strict";
import { fromText, simplify, toText, usable } from "../outline.js";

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

test("a tap or a scratch goes round nothing", () => {
  assert.ok(usable(circle));
  assert.ok(!usable([]) && !usable([[5, 5], [6, 6], [5, 6]]) && !usable([[0, 0], [900, 0], [400, 5]]));
});
