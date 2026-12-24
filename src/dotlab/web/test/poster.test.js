import assert from "node:assert/strict";
import { test } from "node:test";

import { help, printRanges, printTiles } from "../poster.js";

const run = async (range, answers = {}, stopAfter = Infinity) => {
  const printed = [];
  let pauses = 0;
  const end = await printTiles(["a", "b", "c", "d"], range, {
    print: async (tile) => { printed.push(tile); return answers[tile] || { problems: [], error: null }; },
    say: () => {},
    stopped: () => printed.length >= stopAfter,
    pause: async () => { pauses++; },
  });
  return { ...end, printed: printed.join(""), pauses };
};

test("prints every sticker in order, with a pause between them", async () => {
  assert.deepEqual(await run({ from: 1, to: 4 }), { at: 4, problem: null, stopped: false, printed: "abcd", pauses: 3 });
  assert.equal((await run({ from: 3, to: 3 })).printed, "c");
});

test("stops at the first error or printer problem, and says where", async () => {
  assert.deepEqual(await run({ from: 1, to: 4 }, { b: { problems: ["out of paper"], error: null } }),
    { at: 2, problem: "out of paper", stopped: false, printed: "ab", pauses: 1 });
  assert.equal((await run({ from: 2, to: 4 }, { c: { problems: [], error: "Gone." } })).problem, "Gone.");
});

test("stops when asked to, before the next sticker", async () => {
  assert.deepEqual(await run({ from: 1, to: 4 }, {}, 2), { at: 3, problem: null, stopped: true, printed: "ab", pauses: 2 });
});

test("the ranges offer all, the rest from any sticker, and each alone, with no value twice", () => {
  assert.deepEqual(printRanges(2).map(([v]) => v), ["1-2", "1-1", "2-2"]);
  const values = printRanges(9).map(([v]) => v);
  assert.equal(new Set(values).size, values.length);
  for (let n = 1; n <= 9; n++) assert.ok(values.includes(`${n}-9`) && values.includes(`${n}-${n}`));
});

test("the instructions fit the layout", () => {
  const row = help({ cols: 3, sideways: true, trims: false }, true);
  assert.match(row, /quarter turn to the left/);
  assert.match(row, /ticks/);
  assert.doesNotMatch(row, /trim/);
  assert.match(help({ cols: 2, sideways: false, trims: true }, false), /trim the blank left end.*edge to edge/);
  assert.match(help({ cols: 1, sideways: false, trims: false }, true), /top to bottom/);
});
