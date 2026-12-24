// Poster mode: the label's picture across several stickers. The engine makes the stickers (dotlab/poster.py), each an
// ordinary label, so the printer seam prints them one by one and needs to know nothing about posters.
//   const poster = createPosterDialog({ options, engine, printer, store, spec, mode, colors, say });   poster.open()
// (the dialog itself is in index.html)

import { latestOnly } from "./latest.js";

const $ = (id) => document.getElementById(id);
const PAUSE = 1500; // ms between stickers, so the printer isn't sent a third while it still prints the first

// What the Stickers list offers for `count` stickers: [value, name], a value being "from-to" (counted from 1).
export function printRanges(count) {
  const numbers = Array.from({ length: count }, (_, i) => i + 1);
  return [
    [`1-${count}`, `All ${count}`],
    ...numbers.slice(1, -1).map((n) => [`${n}-${count}`, `From ${n} on`]),
    ...numbers.map((n) => [`${n}-${n}`, `Only ${n}`]),
  ];
}

// Prints tiles[from-1 .. to-1] in order and stops at the first trouble, or when stopped() says so.
//   -> {at: the sticker it ended on, problem: string|null, stopped: bool}
export async function printTiles(tiles, { from, to }, { print, say, stopped, pause }) {
  for (let at = from; at <= to; at++) {
    if (at > from) await pause();
    if (stopped()) return { at, problem: null, stopped: true };
    say(at);
    const { problems, error } = await print(tiles[at - 1]);
    if (error || problems.length) return { at, problem: error || problems.join(", "), stopped: false };
  }
  return { at: to, problem: null, stopped: false };
}

export function createPosterDialog({ options, engine, printer, store, spec, mode, colors, say }) {
  const { width, sticker_height: height } = options.geometry;
  const dialog = $("poster");
  const controls = [$("poster-size"), $("poster-fit"), $("poster-marks"), $("poster-range")];
  let label = null; // the label as it was when the dialog opened
  let tiles = [];
  let printing = false;
  let stop = false;

  const status = (text, isError = false) => {
    $("poster-status").textContent = text;
    $("poster-status").classList.toggle("error", isError);
  };
  for (const [cols, rows, name] of options.poster.sizes) $("poster-size").append(new Option(name, `${cols}x${rows}`));

  function draw(pixels, cols) {
    const { ink, paper } = colors();
    const sheet = $("poster-sheet");
    sheet.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
    sheet.replaceChildren(...tiles.map((_, index) => {
      const canvas = Object.assign(document.createElement("canvas"), { width, height });
      canvas.setAttribute("role", "img");
      canvas.setAttribute("aria-label", `Sticker ${index + 1}`);
      const context = canvas.getContext("2d");
      const image = context.createImageData(width, height);
      const start = index * width * height;
      for (let i = 0; i < width * height; i++) {
        image.data.set(pixels[start + i] < 128 ? ink : paper, i * 4);
        image.data[i * 4 + 3] = 255;
      }
      context.putImageData(image, 0, 0);
      return canvas;
    }));
  }

  const refresh = latestOnly(async () => {
    $("poster-print").disabled = true;
    tiles = [];
    const [cols, rows] = $("poster-size").value.split("x").map(Number);
    const marks = $("poster-marks").checked;
    const made = await engine.poster(label, { cols, rows, fit: $("poster-fit").value, marks });
    tiles = made.tiles;
    draw(made.pixels, cols);
    $("poster-range").replaceChildren(...printRanges(tiles.length).map(([value, name]) => new Option(name, value)));
    $("poster-help").textContent = marks
      ? "Stick them down in order. Trim the blank left and top edges of each next sticker, then stick it over the strip its neighbour ends with: its edge goes on the ticks, and hides them."
      : "Trim the blank edges and stick them side by side, edge to edge.";
  }, (error) => {
    if (!error) status("");
    else {
      $("poster-sheet").replaceChildren();
      status(`Couldn't make the poster: ${error.message}`, true);
    }
    $("poster-print").disabled = !tiles.length;
  });

  for (const control of controls.slice(0, 3)) {
    control.addEventListener("input", () => {
      store.set("poster", { size: $("poster-size").value, fit: $("poster-fit").value, marks: $("poster-marks").checked });
      refresh();
    });
  }

  async function print() {
    if (printing || !tiles.length) return;
    printing = true;
    stop = false;
    for (const control of [...controls, $("poster-print")]) control.disabled = true;
    $("poster-close").textContent = "Stop";
    const count = tiles.length;
    const [from, to] = $("poster-range").value.split("-").map(Number);
    let end;
    try {
      end = await printTiles(tiles, { from, to }, {
        print: (tile) => printer.print(tile, { mode: mode() }),
        say: (at) => status(`Printing sticker ${at} of ${count}…`),
        stopped: () => stop,
        pause: () => new Promise((resolve) => setTimeout(resolve, PAUSE)),
      });
    } finally {
      printing = false;
      for (const control of [...controls, $("poster-print")]) control.disabled = false;
      $("poster-close").textContent = "Close";
    }
    if (end.problem || end.stopped) { // ready to go on from where it ended
      const rest = [`${end.at}-${to}`, `${end.at}-${count}`].find((value) => [...$("poster-range").options].some((o) => o.value === value));
      if (rest) $("poster-range").value = rest;
    }
    if (end.problem) status(`Stopped at sticker ${end.at} of ${count}: ${end.problem.replace(/\.$/, "")}. Print goes on from there; choose another under Stickers if it did come out.`, true);
    else if (end.stopped) status(`Stopped before sticker ${end.at}. Print goes on from there.`);
    else status(from === to ? `Sent sticker ${to}.` : `Sent. Stickers ${from} to ${to} are on their way.`);
  }
  $("poster-print").addEventListener("click", print);

  const requestStop = () => {
    stop = true;
    status("Stopping after this sticker…");
  };
  $("poster-close").addEventListener("click", () => (printing ? requestStop() : dialog.close()));
  dialog.addEventListener("cancel", (event) => { // Escape
    if (!printing) return;
    event.preventDefault();
    requestStop();
  });
  // (a browser may close a dialog on a second Escape whatever `cancel` says: still stop, so no sticker prints unseen)
  dialog.addEventListener("close", () => { if (printing) requestStop(); });

  return {
    async open() {
      if (printing) return dialog.open || dialog.showModal(); // closed while a sticker was on its way: show how it ends
      label = spec();
      const layers = JSON.parse(label.layers || "[]");
      if (!layers.some((l) => l.t === "image" && l.path && !l.hidden)) {
        return say("Add a picture first: a poster is one picture across several stickers.");
      }
      const saved = await store.get("poster", {});
      const sizes = [...$("poster-size").options].map((o) => o.value);
      $("poster-size").value = sizes.includes(saved.size) ? saved.size : options.poster.default.join("x");
      $("poster-fit").value = saved.fit === "contain" ? "contain" : "cover";
      $("poster-marks").checked = saved.marks !== false;
      $("poster-sheet").replaceChildren();
      status("Making the poster…");
      if (!dialog.open) dialog.showModal();
      await refresh();
    },
  };
}
