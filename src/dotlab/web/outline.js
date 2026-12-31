// Shape "Drawn by hand": a window with the layer's picture, to draw round the part to keep. The line is stored in the
// layer's `outline` as "x,y x,y ...", in thousandths of the picture (dotlab/shapes.py cuts along it).
//   const outline = createOutlineDialog({ engine, say })
//   outline.make(field, notify, path()) -> a control for form.js   (the dialog itself is in index.html)

const $ = (id) => document.getElementById(id);
const GRID = 1000; // as shapes.GRID
const SMALLEST = 20; // as shapes.SMALLEST
const TOLERANCE = 1.5; // how far, in thousandths, the stored line may be from the drawn one
const LONG_SIDE = 900; // of the canvas, whatever size the picture is

// The same line with fewer points: none further than `tolerance` from the one drawn (Ramer-Douglas-Peucker).
export function simplify(points, tolerance = TOLERANCE) {
  if (points.length < 3) return points;
  const keep = new Set([0, points.length - 1]);
  const spans = [[0, points.length - 1]];
  while (spans.length) {
    const [from, to] = spans.pop();
    const [[ax, ay], [bx, by]] = [points[from], points[to]];
    const [dx, dy] = [bx - ax, by - ay];
    const length = dx * dx + dy * dy;
    let [far, at] = [tolerance, -1];
    for (let i = from + 1; i < to; i++) {
      const [px, py] = points[i];
      const t = length ? Math.min(1, Math.max(0, ((px - ax) * dx + (py - ay) * dy) / length)) : 0;
      const distance = Math.hypot(px - ax - t * dx, py - ay - t * dy);
      if (distance > far) [far, at] = [distance, i];
    }
    if (at > 0) {
      keep.add(at);
      spans.push([from, at], [at, to]);
    }
  }
  return points.filter((_, i) => keep.has(i));
}

export const toText = (points) => points.map(([x, y]) => `${Math.round(x)},${Math.round(y)}`).join(" ");
export const fromText = (text) => (text ? text.split(" ").map((pair) => pair.split(",").map(Number)) : []);

// Does it go round something? (as shapes.points: a tap or a scratch doesn't)
export function usable(points) {
  if (points.length < 3) return false;
  return [0, 1].every((axis) => {
    const side = points.map((p) => p[axis]);
    return Math.max(...side) - Math.min(...side) >= SMALLEST;
  });
}

export function createOutlineDialog({ engine, say }) {
  const [dialog, canvas, use] = [$("outline"), $("outline-canvas"), $("outline-use")];
  const context = canvas.getContext("2d");
  let picture = null;
  let line = []; // what is on the picture now, in thousandths
  let drawing = null; // {pointer, before: the line it replaces}
  let done = null; // told the line's text, or null when cancelled

  function show() {
    const { width, height } = canvas;
    const paint = () => {
      context.fillStyle = "white"; // (under a see-through picture)
      context.fillRect(0, 0, width, height);
      context.drawImage(picture, 0, 0, width, height);
    };
    paint();
    use.disabled = !!drawing || !usable(line);
    if (line.length < 2) return;
    const path = new Path2D();
    for (const [x, y] of line) path.lineTo((x / GRID) * width, (y / GRID) * height);
    if (!drawing) { // finished: what will be cut away goes dark
      path.closePath();
      context.fillStyle = "rgba(0, 0, 0, 0.65)";
      context.fillRect(0, 0, width, height);
      context.save();
      context.clip(path);
      paint();
      context.restore();
    }
    const thin = (2 * width) / (canvas.clientWidth || width); // two pixels on the screen
    context.lineJoin = context.lineCap = "round";
    for (const [style, wide] of [["black", 2.5 * thin], ["white", thin]]) { // (seen on light and dark pictures alike)
      Object.assign(context, { strokeStyle: style, lineWidth: wide });
      context.stroke(path);
    }
  }

  const at = (event) => {
    const box = canvas.getBoundingClientRect();
    const share = (v, size) => Math.min(GRID, Math.max(0, (v / size) * GRID)); // (a line that leaves the picture follows its edge)
    return [share(event.clientX - box.left, box.width), share(event.clientY - box.top, box.height)];
  };
  canvas.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || drawing || !picture) return;
    event.preventDefault();
    try { canvas.setPointerCapture(event.pointerId); } catch (_) { /* a synthetic event */ }
    drawing = { pointer: event.pointerId, before: line };
    line = [at(event)];
    $("outline-status").textContent = "";
    show();
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!drawing || event.pointerId !== drawing.pointer) return;
    const steps = event.getCoalescedEvents ? event.getCoalescedEvents() : [];
    line.push(...(steps.length ? steps : [event]).map(at));
    show();
  });
  const lift = (event) => {
    if (!drawing || event.pointerId !== drawing.pointer) return;
    const { before } = drawing;
    drawing = null;
    const drawn = simplify(line);
    const good = event.type === "pointerup" && usable(drawn);
    line = good ? drawn : before;
    if (!good && event.type === "pointerup") $("outline-status").textContent = "Draw all the way round the part to keep.";
    show();
  };
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);
  use.addEventListener("click", () => dialog.close("use"));
  $("outline-cancel").addEventListener("click", () => dialog.close(""));
  dialog.addEventListener("cancel", () => { dialog.returnValue = ""; }); // (Escape)
  dialog.addEventListener("close", () => {
    const text = dialog.returnValue === "use" ? toText(line) : null;
    drawing = null;
    if (picture) picture.close();
    picture = null;
    if (done) done(text);
    done = null;
  });

  // -> the new line's text, or null when nothing should change
  async function draw(path, text) {
    try {
      picture = await createImageBitmap(new Blob([await engine.pictureBytes(path)]), { imageOrientation: "from-image" });
    } catch (e) {
      say(`Couldn't show that picture: ${e.message}`, true);
      return null;
    }
    const scale = LONG_SIDE / Math.max(picture.width, picture.height);
    canvas.width = Math.max(1, Math.round(picture.width * scale));
    canvas.height = Math.max(1, Math.round(picture.height * scale));
    line = fromText(text);
    if (!usable(line)) line = [];
    $("outline-status").textContent = "";
    dialog.returnValue = "";
    const answer = new Promise((resolve) => { done = resolve; });
    dialog.showModal();
    show();
    return answer;
  }

  function make(field, notify, path) {
    let value = "";
    let busy = false;
    const button = Object.assign(document.createElement("button"), { type: "button", id: `f-${field.name}`, className: "gel", title: field.tip });
    const name = () => {
      button.textContent = value ? "Draw again…" : "Draw…";
      button.setAttribute("aria-label", value ? "Draw the outline again" : "Draw the outline");
    };
    button.addEventListener("click", async () => {
      if (busy) return;
      if (!path()) return say("Add a picture first, then draw round the part to keep.");
      busy = true;
      const text = await draw(path(), value);
      busy = false;
      if (text === null || text === value) return;
      value = text;
      name();
      notify();
    });
    name();
    return { root: button, get: () => value, set: (v) => { value = v; name(); }, disable: (off) => { button.disabled = off; } };
  }
  return { make };
}
