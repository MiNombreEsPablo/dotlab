// The real printer adapters against a pretend printer.
import test from "node:test";
import assert from "node:assert/strict";
import { createPrinter } from "../printer/ble.js";
import { createSerialPrinter } from "../printer/serial.js";

const QUERY = [27, 33, 63];
const LABEL = 1000;
const options = { bluetooth: {
  ble: { service: "s", write: "w", notify: "n", chunk: 180, gap_ms: 0 }, serial: { service: "x", chunk: 512, gap_ms: 0 },
  name_prefix: "T003", status_query: QUERY,
} };
const engine = { tspl: async () => new Uint8Array(LABEL), statusProblems: async (byte) => (byte === 4 ? ["out of paper"] : []) };
globalThis.window = { isSecureContext: true };
const browser = (value) => Object.defineProperty(globalThis, "navigator", { value: { userAgent: "Chrome/1", ...value }, configurable: true });
console.warn = () => {};

function blePrinter({ failAt = Infinity, failStatus = false, reachable = true, answer = 0 } = {}) {
  const seen = { asked: 0, connects: 0, bytes: 0 };
  let heard = () => {};
  const write = { properties: { writeWithoutResponse: true }, async writeValueWithoutResponse(part) {
    if (part.length === QUERY.length) {
      if (failStatus) throw new Error("GATT Server is disconnected.");
      return heard({ target: { value: { getUint8: () => answer } } });
    }
    if (seen.bytes >= failAt) throw new Error("GATT Server is disconnected.");
    seen.bytes += part.length;
  } };
  const notify = { addEventListener: (_, listener) => { heard = listener; }, startNotifications: async () => {} };
  const gatt = { connected: false, disconnect() { gatt.connected = false; }, async connect() {
    seen.connects += 1;
    if (!reachable) throw new Error("unreachable");
    gatt.connected = true;
    return { getPrimaryService: async () => ({ getCharacteristic: async (id) => (id === "w" ? write : notify) }) };
  } };
  browser({ bluetooth: { requestDevice: async () => { seen.asked += 1; return { gatt }; } } });
  return { printer: createPrinter(engine, options), seen };
}

test("BLE: a label prints, the printer's problem is told, and the connection is reused", async () => {
  const { printer, seen } = blePrinter({ answer: 4 });
  assert.deepEqual(await printer.print({}), { problems: ["out of paper"], error: null });
  await printer.print({});
  assert.deepEqual(seen, { asked: 1, connects: 1, bytes: 2 * LABEL });
});

test("BLE: a link lost after the label was sent is not a failed print; the next one reconnects", async () => {
  const { printer, seen } = blePrinter({ failStatus: true });
  assert.deepEqual(await printer.print({}), { problems: [], error: null });
  assert.equal(seen.bytes, LABEL);
  await printer.print({});
  assert.deepEqual([seen.asked, seen.connects], [1, 2]);
});

test("BLE: a link lost while the label is being sent is a failed print", async () => {
  const { printer } = blePrinter({ failAt: 360 });
  assert.match((await printer.print({})).error, /disconnected/);
});

test("BLE: after a printer that can't be reached, the next print asks again which one", async () => {
  const { printer, seen } = blePrinter({ reachable: false });
  assert.match((await printer.print({})).error, /unreachable/);
  await printer.print({});
  assert.equal(seen.asked, 2);
});

test("serial: a link lost after the label was sent is not a failed print; the next one reopens the port", async () => {
  let [bytes, opened] = [0, 0];
  const writer = { releaseLock() {}, async write(part) {
    if (part.length === QUERY.length) throw new Error("The device has been lost.");
    bytes += part.length;
  } };
  const port = { getInfo: () => ({ bluetoothServiceClassId: "x" }), open: async () => { opened += 1; }, close: async () => {}, writable: { getWriter: () => writer } };
  browser({ serial: { getPorts: async () => [port] } });
  const printer = createSerialPrinter(engine, options);
  assert.deepEqual(await printer.print({}), { problems: [], error: null });
  assert.equal(bytes, LABEL);
  await printer.print({});
  assert.equal(opened, 2);
});
