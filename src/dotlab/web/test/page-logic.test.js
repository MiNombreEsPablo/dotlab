import test from "node:test";
import assert from "node:assert/strict";
import { latestOnly } from "../latest.js";
import { createHistory } from "../history.js";
import { hasContent, mapPictures, picturePaths, withoutPictures } from "../layers.js";

const tick = () => new Promise((resolve) => setImmediate(resolve));

test("requests made during a run become one more run, of the newest label", async () => {
  let label = "a";
  const drawn = [];
  const refresh = latestOnly(async () => { const now = label; await tick(); drawn.push(now); });
  const first = refresh();
  for (label of ["b", "c", "d"]) refresh();
  assert.equal(refresh.busy(), true);
  await first;
  assert.deepEqual(drawn, ["a", "d"]);
  assert.equal(refresh.busy(), false);
});

test("a run that fails still lets the waiting one through, and only the last outcome is told", async () => {
  let label = "too long";
  const drawn = [];
  const told = [];
  const refresh = latestOnly(async () => {
    const now = label;
    await tick();
    if (now === "too long") throw new Error(now);
    drawn.push(now);
  }, (error) => told.push(error && error.message));
  const first = refresh();
  label = "short";
  refresh();
  await first;
  assert.deepEqual([drawn, told], [["short"], [null]]);
  label = "too long";
  await refresh();
  assert.deepEqual(told, [null, "too long"]);
  assert.equal(refresh.busy(), false);
});

test("an old error goes when the label draws; one that came during the drawing stays", async () => {
  let shown = "old";
  const refresh = latestOnly(tick, (_, before) => { if (before && before === shown) shown = ""; }, () => shown);
  await refresh();
  assert.equal(shown, "");
  const first = refresh();
  refresh(); // (one more run waits behind it)
  shown = "came meanwhile";
  await first;
  assert.equal(shown, "came meanwhile");
  await refresh(); // the next change takes it away
  assert.equal(shown, "");
  const second = refresh();
  shown = "came meanwhile";
  refresh(); // also when that change comes before the drawing is over
  await second;
  assert.equal(shown, "");
});

function history(options = {}) {
  const page = { label: { n: 0 }, said: [] };
  page.history = createHistory({ read: () => page.label, write: (label) => { page.label = label; }, say: (text) => page.said.push(text), ...options });
  page.set = (n) => { page.label = { n }; page.history.changed(); };
  return page;
}

test("undo and redo walk the settled labels; a new change drops the redo steps", async () => {
  const page = history();
  page.history.start();
  for (const n of [1, 2]) { page.set(n); assert.equal(page.history.canUndo(), true); } // (asking settles the step)
  await page.history.undo();
  assert.equal(page.label.n, 1);
  await page.history.undo();
  assert.equal(page.label.n, 0);
  await page.history.undo();
  assert.equal(page.said.at(-1), "Nothing to undo.");
  await page.history.redo();
  assert.equal(page.label.n, 1);
  page.set(9);
  assert.equal(page.history.canRedo(), false);
  await page.history.undo();
  assert.equal(page.label.n, 1);
});

test("a drag is one step, nothing counts before start, and the oldest steps go first", async () => {
  const page = history({ limit: 2 });
  page.set(5);
  assert.equal(page.history.canUndo(), false);
  page.history.start();
  for (const n of [6, 7, 8]) page.set(n);
  await page.history.undo();
  assert.equal(page.label.n, 5);
  for (const n of [1, 2, 3]) { page.set(n); page.history.canUndo(); }
  for (let i = 0; i < 5; i++) await page.history.undo();
  assert.equal(page.label.n, 1);
});

test("the layers text: its pictures, and whether it says anything", () => {
  const text = JSON.stringify([{ t: "image", path: "/a" }, { t: "image", path: "/b" }, { t: "image", path: "/a" }, { t: "text", text: "x" }]);
  assert.deepEqual(picturePaths(text), ["/a", "/b"]);
  assert.deepEqual(picturePaths(mapPictures(text, (path) => `${path}2`)), ["/a2", "/b2"]);
  assert.deepEqual([withoutPictures(text).had, picturePaths(withoutPictures(text).text)], [true, []]);
  assert.equal(hasContent(text), true);
  for (const nothing of ["", "[]", "{broken", '[{"t":"text","text":"  "}]', '[{"t":"text","text":"x","hidden":true}]']) assert.equal(hasContent(nothing), false);
  assert.deepEqual(picturePaths("{broken"), []);
});
