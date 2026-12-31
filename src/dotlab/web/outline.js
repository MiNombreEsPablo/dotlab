// Shape "Drawn by hand": a window with the layer's picture, to draw round the part to keep. The line is stored in the
// layer's `outline` as "x,y x,y ...", in thousandths of the picture (dotlab/shapes.py cuts along it).
//   const outline = createOutlineDialog({ engine, say })
//   outline.make(field, stored(), layer()) -> a control for form.js   (the dialog itself is in index.html)
// layer() is the layer the control belongs to, or null once it is gone; stored() is called when its outline has changed.

const $ = (id) => document.getElementById(id);
const GRID = 1000; // as shapes.GRID
const SMALLEST = 20; // as shapes.SMALLEST
const TOLERANCE = 1.5; // how far, in thousandths, the stored line may be from the drawn one
const MOST = 500; // points stored: well under shapes.MAX_POINTS, where the engine stops reading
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

// The line as it is stored: as true to the drawn one as `most` points allow.
export function thinned(points, most = MOST) {
  let tolerance = TOLERANCE;
  let line = simplify(points, tolerance);
  while (line.length > most) line = simplify(points, (tolerance *= 1.3));
  return line;
}

export const toText = (points) => points.map(([x, y]) => `${Math.round(x)},${Math.round(y)}`).join(" ");
export const fromText = (text) => (text ? text.split(" ").map((pair) => pair.split(",").map(Number)) : []);

// Does it go round something? (as shapes.points: a tap or a scratch, however slanted, has no width across its direction)
export function usable(points) {
  if (points.length < 3) return false;
  const [mx, my] = [0, 1].map((axis) => points.reduce((sum, p) => sum + p[axis], 0) / points.length);
  let [xx, yy, xy] = [0, 0, 0];
  for (const [x, y] of points) {
    xx += (x - mx) ** 2;
    yy += (y - my) ** 2;
    xy += (x - mx) * (y - my);
  }
  const angle = Math.atan2(2 * xy, xx - yy) / 2;
  const across = points.map(([x, y]) => (y - my) * Math.cos(angle) - (x - mx) * Math.sin(angle));
  return Math.max(...across) - Math.min(...across) >= SMALLEST;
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
    const drawn = fromText(toText(thinned(line))); // (just what will be stored, so the window shows the real cut)
    const good = event.type === "pointerup" && usable(drawn);
    line = good ? drawn : before;
    if (!good && event.type === "pointerup") $("outline-status").textContent = "Draw all the way round the part to keep.";
    show();
  };
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);
  // An opening ends here, at once. The browser's own "close" event comes a little later, when the window may already be
  // open again: it only counts when the window is closed (Escape), or it would end the new opening.
  function finish(text) {
    if (!done) return;
    const tell = done;
    done = null;
    drawing = null;
    if (picture) picture.close();
    picture = null;
    if (dialog.open) dialog.close();
    tell(text);
  }
  use.addEventListener("click", () => finish(toText(line)));
  $("outline-cancel").addEventListener("click", () => finish(null));
  dialog.addEventListener("close", () => { if (!dialog.open) finish(null); });

  // -> the new line's text, or null when nothing should change
  function draw(path, text) {
    finish(null); // (closed with Escape a moment ago, and its "close" event is still to come)
    line = [];
    context.clearRect(0, 0, canvas.width, canvas.height);
    use.disabled = true;
    $("outline-status").textContent = "Loading the picture…";
    let closed = false;
    const answer = new Promise((resolve) => { done = (result) => { closed = true; resolve(result); }; });
    dialog.showModal(); // before loading, so nothing behind it can change meanwhile (another layer selected, say)
    load(path, text, () => closed);
    return answer; // (which doesn't wait for the picture: it can be cancelled before)
  }
  async function load(path, text, closed) {
    try {
      const loaded = await createImageBitmap(new Blob([await engine.pictureBytes(path)]), { imageOrientation: "from-image" });
      if (closed()) loaded.close(); // (cancelled while it loaded)
      else {
        picture = loaded;
        const scale = LONG_SIDE / Math.max(picture.width, picture.height);
        canvas.width = Math.max(1, Math.round(picture.width * scale));
        canvas.height = Math.max(1, Math.round(picture.height * scale));
        line = fromText(text);
        if (!usable(line)) line = [];
        $("outline-status").textContent = "";
        show();
      }
    } catch (e) {
      if (closed()) return;
      finish(null);
      say(`Couldn't show that picture: ${e.message}`, true);
    }
  }

  function make(field, stored, layer) {
    let value = "";
    const button = Object.assign(document.createElement("button"), { type: "button", id: `f-${field.name}`, className: "gel", title: field.tip });
    const name = () => {
      button.textContent = value ? "Draw again…" : "Draw…";
      button.setAttribute("aria-label", value ? "Draw the outline again" : "Draw the outline");
    };
    button.addEventListener("click", async () => {
      const path = layer() && layer().path;
      if (!path) return say("Add a picture first, then draw round the part to keep.");
      const text = await draw(path, value);
      if (text === null) return;
      const target = layer(); // (a picture that was still being added may have come in behind the window)
      if (!target || target.path !== path) return say("The picture changed while you were drawing, so the outline wasn't used. Draw round the new one.", true);
      if (text === value) return;
      target.outline = value = text; // (into the layer itself: another one may be selected by now, with its own controls)
      name();
      stored();
    });
    name();
    return { root: button, get: () => value, set: (v) => { value = v; name(); }, disable: (off) => { button.disabled = off; } };
  }
  return { make };
}
