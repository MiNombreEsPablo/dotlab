import test from "node:test";
import assert from "node:assert/strict";
import { drawMissing, grouped } from "../templates.js";

test("templates are listed under their groups, in the order given", () => {
  const list = [{ key: "a", group: "One" }, { key: "b", group: "Two" }, { key: "c", group: "One" }];
  assert.deepEqual(grouped(list).map(([title, items]) => [title, items.map((t) => t.key)]), [["One", ["a", "c"]], ["Two", ["b"]]]);
});

test("thumbnails are drawn once, stop when the dialog closes, and go on the next time", async () => {
  const drawn = new Map();
  const asked = [];
  const painted = [];
  let open = true;
  const run = () => drawMissing(["a", "b", "c", "d"], drawn, {
    wanted: () => open,
    draw: async (key) => {
      asked.push(key);
      if (key === "b" && asked.length < 4) throw new Error("no network");
      if (key === "c") open = false;
      return key.toUpperCase();
    },
    painted: (key) => painted.push(key),
  });
  await run();
  assert.deepEqual([asked, painted], [["a", "b", "c"], ["a", "c"]]); // b failed and was skipped, d wasn't reached
  open = true;
  await run();
  assert.deepEqual([asked.slice(3), painted], [["b", "d"], ["a", "c", "b", "d"]]);
});
