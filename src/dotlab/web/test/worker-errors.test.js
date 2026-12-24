import test from "node:test";
import assert from "node:assert/strict";

const sent = [];
globalThis.self = { postMessage: (message) => sent.push(message) };
console.debug = () => {};
const { pythonMessage } = await import("../engine/worker.js");

const TRACEBACK = `Traceback (most recent call last):
  File "/pkg/dotlab/api.py", line 33, in preview_pixels
dotlab.render.PrinterError: That text is too long for a QR code; shorten it.
`;

test("a Python error is told by its sentence, not its traceback", () => {
  assert.equal(pythonMessage(new Error(TRACEBACK)), "That text is too long for a QR code; shorten it.");
  assert.equal(pythonMessage(new Error("engine/api.py: 404")), "engine/api.py: 404");
});

test("whatever a call to the engine throws reaches the page that way", async () => {
  globalThis.fetch = async () => { throw new Error(TRACEBACK); };
  await self.onmessage({ data: { id: 7, method: "init", args: { baseUrl: "" } } });
  assert.deepEqual(sent, [{ id: 7, error: "That text is too long for a QR code; shorten it." }]);
});
