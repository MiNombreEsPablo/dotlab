// Printer seam, test adapter: prints nothing. It takes the very bytes a real printer would be sent (engine.tspl), reads
// them back (printer/tspl.js) and shows the label and the commands in a dialog, so the whole print path can be tried
// without a printer or a sticker. Turned on with ?printer=test in the page's address; ?printer=test:<state> makes it
// answer like a printer in trouble, through the same messages a real one causes:
//   paper | head | jam | error   the status byte for that problem (protocol.STATUS_FLAGS)
//   silent                       no status answer (a real printer sometimes doesn't: that is not an error)
//   offline                      the connection fails
//   slow                         takes 3 s, to see the page while a print is under way
//   modes: string[]   print(spec) -> {problems: string[], error: string|null}

import { inkDots, parseTspl } from "./tspl.js";

const STATUS = { ready: 0x00, head: 0x01, jam: 0x02, paper: 0x04, error: 0x80 };
export const TEST_STATES = [...Object.keys(STATUS), "silent", "offline", "slow"];

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// "test" or "test:<state>" from ?printer=…, else null (an unknown state is "ready", and says so in the dialog).
export function testPrinterState(search) {
  const value = new URLSearchParams(search).get("printer") || "";
  if (value !== "test" && !value.startsWith("test:")) return null;
  const state = value.slice(5) || "ready";
  return TEST_STATES.includes(state) ? state : "ready";
}

export function createTestPrinter(engine, options, state = "ready") {
  const { ble } = options.bluetooth;
  let busy = Promise.resolve();

  function show(job, bytes) {
    let dialog = document.getElementById("test-print");
    if (!dialog) { // made on first use, so the page itself has none of this
      const make = (tag, props = {}) => Object.assign(document.createElement(tag), props);
      const close = make("form", { method: "dialog" });
      close.append(make("button", { className: "gel", autofocus: true, textContent: "Close" }));
      dialog = make("dialog", { id: "test-print" });
      dialog.setAttribute("aria-labelledby", "test-print-title");
      dialog.append(make("h2", { id: "test-print-title", textContent: "Test printer" }), make("p", { id: "test-print-note" }),
        make("canvas", { id: "test-print-label" }), make("pre", { id: "test-print-commands" }), close);
      dialog.querySelector("canvas").setAttribute("aria-label", "The label as the printer would have received it");
      document.body.append(dialog);
    }
    const { bitmap } = job;
    const canvas = dialog.querySelector("#test-print-label");
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const context = canvas.getContext("2d");
    const image = context.createImageData(bitmap.width, bitmap.height);
    for (let i = 0; i < bitmap.width * bitmap.height; i++) {
      const white = bitmap.data[i >> 3] & (0x80 >> (i & 7));
      image.data.fill(white ? 255 : 0, i * 4, i * 4 + 3);
      image.data[i * 4 + 3] = 255;
    }
    context.putImageData(image, 0, 0);
    const seconds = (Math.ceil(bytes.length / ble.chunk) * ble.gap_ms) / 1000;
    dialog.querySelector("#test-print-note").textContent = `Nothing was printed (state: ${state}). `
      + `${bytes.length} bytes, ${inkDots(bitmap)} dots of ink, ${job.copies} cop${job.copies === 1 ? "y" : "ies"}; `
      + `at least ${seconds.toFixed(1)} s to send over Bluetooth (BLE: ${ble.chunk}-byte chunks, ${ble.gap_ms} ms apart).`;
    dialog.querySelector("#test-print-commands").textContent = job.commands.join("\n");
    if (!dialog.open) dialog.showModal();
  }

  async function printNow(spec) {
    const bytes = await engine.tspl(spec);
    if (state === "offline") throw new Error("Couldn't connect to the printer (test printer: offline). Switch it on and print again.");
    if (state === "slow") await sleep(3000);
    const job = parseTspl(bytes);
    if (!job.bitmap) throw new Error("Test printer: the job has no BITMAP (a bug in the engine's protocol.tspl).");
    show(job, bytes);
    if (state === "silent") return { problems: [], error: null };
    return { problems: await engine.statusProblems(STATUS[state] ?? 0), error: null };
  }

  return {
    modes: ["Test printer (prints nothing)"],
    print(spec) {
      const run = busy.then(() => printNow(spec)).catch((e) => ({ problems: [], error: e.message || String(e) }));
      busy = run;
      return run;
    },
  };
}
