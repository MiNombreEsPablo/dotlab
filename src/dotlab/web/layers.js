// The layers widget (the schema's "layers" field): the list of everything on the label (text, pictures, QR codes,
// stickers), one inspector for whichever is selected, and the selection box over the preview (drag to move, the corner
// handle resizes, arrows nudge, Delete removes). The Paper (background, border, bars) is the last entry of the list and is
// edited in the same inspector. The controls of each layer type come from api.options()["form"]["layer_fields"].
//   createLayersWidget(options, { image(field, notify) -> control, outline(field, stored, layer) -> control, choosePicture(camera), fonts(select) -> destroy,
//   say(text, isError), paper() -> the label's border, border_style and bars }) ->
//     { make(field, notify) -> control, overlay, setPaper(rows), setActive(on), usePicture(path, name, replace, size) -> bool,
//       syncPaper() (after the label was written), keepSelection() (the next label written keeps the selected layer), paperChanged() (the border or bars changed: layers that fill the old
//       usable area follow it) }
// The control's value is the label's `layers` text: JSON, bottom to top, only what differs from the defaults (see layers.py).

import { makeControl, valueOf, startValueOf, layoutFields, shows } from "./form.js";
import { friendlyName, CAN_CAPTURE } from "./image.js";
import { snapMove } from "./snap.js";

const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
// [x, y] turned `degrees` clockwise (on the label, where y goes down) about `centre`
const turnAbout = ([x, y], [cx, cy], degrees) => {
  if (!degrees) return [x, y];
  const [c, s] = [Math.cos((degrees * Math.PI) / 180), Math.sin((degrees * Math.PI) / 180)];
  return [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c];
};
const PAPER = -2;
const NONE = -1;
const KINDS = { text: "Text", image: "Picture", qr: "QR code", sticker: "Sticker" };

// Does any visible layer say something? (as layers.has_content)
export function hasContent(text) {
  try {
    const list = JSON.parse(text || "[]");
    return Array.isArray(list) && list.some((l) => l && !l.hidden && ((l.text || "").trim() || (l.data || "").trim() || l.path || l.name));
  } catch (_) {
    return false;
  }
}

// The layers text without the pictures' paths (a path points into the engine's memory, which a reload empties), and
// whether there were any.
export function withoutPictures(text) {
  try {
    const list = JSON.parse(text || "[]");
    let had = false;
    for (const l of list) if (l && l.path) { had = true; l.path = ""; }
    return { text: had ? JSON.stringify(list) : text, had };
  } catch (_) {
    return { text, had: false };
  }
}

// The picture paths the layers use, each once (`visible`: only those of layers that show), and the layers with every
// picture path replaced by change(path).
export function picturePaths(text, visible = false) {
  try {
    const list = JSON.parse(text || "[]");
    return Array.isArray(list) ? [...new Set(list.filter((l) => l && l.path && !(visible && l.hidden)).map((l) => l.path))] : [];
  } catch (_) {
    return [];
  }
}
export function mapPictures(text, change) {
  try {
    const list = JSON.parse(text || "[]");
    for (const l of list) if (l && l.path) l.path = change(l.path);
    return JSON.stringify(list);
  } catch (_) {
    return text;
  }
}

export function createLayersWidget(options, hooks) {
  const { types, max, min_box: minBox, defaults } = options.layers;
  const { width: W, sticker_height: SH, margin: MARGIN } = options.geometry;
  const layerFields = options.form.layer_fields;
  const stickerSide = (item) => (options.stickers[item.name] ? options.stickers[item.name].rows.length * item.scale : 24 * item.scale);
  const ZOOM = options.layers.picture_zoom || 1; // a picture's box may be this many times the label: the label's edges crop it
  const maxSize = (item) => (item.t === "image" ? [W * ZOOM, SH * ZOOM] : [W, SH]);
  const sizeOf = (item) => (item.t === "sticker" ? [stickerSide(item), stickerSide(item)] : [item.w, item.h]);

  let items = []; // bottom to top; each has every property of its type (defaults filled in)
  let selected = NONE;
  let keepNext = false; // the next label written keeps the selection (an undo), instead of selecting the top layer
  let notifyForm = () => {};
  let paperRows = [];
  let active = false;
  let inspectorControls = null; // {group, controls, nodes}: what the inspector shows now

  const { bar_height: barHeight, border_insets: insets } = options.geometry;
  const area = () => { // what is left inside the hazard bars and the border (as render.py laid the old arrangement out)
    let paper = {};
    try { paper = hooks.paper(); } catch (_) { /* the form is still being built: the plain label */ }
    const top = paper.bars ? barHeight : 0;
    const bottom = paper.bars ? SH - barHeight : SH;
    const margin = paper.border ? Math.max(MARGIN, (insets[paper.border_style] ?? 0) + 4) : MARGIN;
    return { x: margin, y: top + margin, w: W - 2 * margin, h: bottom - top - 2 * margin };
  };
  let seenArea = null;

  const full = (raw) => {
    const type = types.includes(raw && raw.t) ? raw.t : "text";
    const item = { ...defaults[type], ...raw, t: type };
    if (type === "sticker") [item.w, item.h] = sizeOf(item);
    return item;
  };
  const toText = () => {
    if (!items.length) return "";
    return JSON.stringify(items.map((item) => {
      const base = defaults[item.t];
      const out = { t: item.t };
      for (const key of Object.keys(item)) {
        if (key !== "t" && (["x", "y", "w", "h"].includes(key) || item[key] !== base[key])) out[key] = item[key];
      }
      return out;
    }));
  };

  // --- the list ---------------------------------------------------------------------------------------------------------
  const addBar = el("div", { className: "layer-add" });
  const list = el("ol", { className: "layer-list" });
  const inspector = el("div", { className: "inspector" });
  const root = el("div", { className: "layers" }, addBar, list, inspector);

  const nameOf = (item) => {
    if (item.t === "text") return (item.text.trim().split("\n")[0] || "(empty text)").slice(0, 28);
    if (item.t === "image") return item.path ? friendlyName(item.path) : "(no picture yet)";
    if (item.t === "qr") return item.data.trim().slice(0, 28) || "(empty QR code)";
    return (options.stickers[item.name] && options.stickers[item.name].label) || "Sticker";
  };

  function renderList() {
    list.replaceChildren();
    for (let i = items.length - 1; i >= 0; i--) list.append(row(i, items[i]));
    list.append(el("li", { className: "layer paper-entry" }, rowButton(PAPER, "Paper", "Background, border, bars")));
    for (const button of addButtons) button.disabled = items.length >= max;
  }
  function rowButton(index, title, subtitle) {
    const button = el("button", { type: "button", className: "layer-row" },
      el("span", { className: "layer-kind" }, title), el("span", { className: "layer-name" }, subtitle));
    button.setAttribute("aria-pressed", String(selected === index));
    button.addEventListener("click", () => select(index));
    return button;
  }
  function row(index, item) {
    const shown = el("input", { type: "checkbox", checked: !item.hidden, className: "layer-show" });
    shown.title = "Show or hide this layer";
    shown.setAttribute("aria-label", `Show ${KINDS[item.t]} layer`);
    shown.addEventListener("input", () => { // (the list is not rebuilt: that would take the keyboard focus away from this box)
      item.hidden = !shown.checked;
      emitLight();
    });
    const grip = el("span", { className: "layer-grip", title: "Drag up or down to put this layer above or below others" }, "⠿");
    grip.setAttribute("aria-hidden", "true"); // (the keyboard has Forward and Back in the inspector)
    grip.addEventListener("pointerdown", (event) => startReorder(event, index));
    return el("li", { className: "layer" }, grip, shown, rowButton(index, KINDS[item.t], nameOf(item)));
  }

  // dragging a row's grip restacks the layers: a line shows where it will land; the list is top layer first
  let reorder = null;
  function startReorder(event, index) {
    if (event.button !== 0) return;
    event.preventDefault();
    const li = event.currentTarget.parentElement;
    try { event.currentTarget.setPointerCapture(event.pointerId); } catch (_) { /* a synthetic event */ }
    reorder = { index, li, slot: null };
    li.classList.add("dragging");
  }
  function reorderSlot(clientY) { // where among the other rows (0 = the top) the dragged one would go
    const rows = [...list.querySelectorAll("li.layer:not(.paper-entry)")].filter((li) => li !== reorder.li);
    const slot = rows.filter((li) => { const r = li.getBoundingClientRect(); return clientY > r.top + r.height / 2; }).length;
    return { rows, slot };
  }
  list.addEventListener("pointermove", (event) => {
    if (!reorder) return;
    const { rows, slot } = reorderSlot(event.clientY);
    reorder.slot = slot;
    for (const li of rows) li.classList.remove("drop-above", "drop-below");
    if (slot < rows.length) rows[slot].classList.add("drop-above");
    else if (rows.length) rows[rows.length - 1].classList.add("drop-below");
  });
  const endReorder = (event) => {
    if (!reorder) return;
    const { index, slot } = reorder;
    reorder = null;
    if (event.type === "pointercancel" || slot === null) return renderList();
    const to = items.length - 1 - slot; // (the list shows the top layer first)
    if (to === index) return renderList();
    const [moved] = items.splice(index, 1);
    items.splice(to, 0, moved);
    notifyForm();
    select(to);
  };
  list.addEventListener("pointerup", endReorder);
  list.addEventListener("pointercancel", endReorder);

  function select(index) {
    selected = index;
    renderList();
    buildInspector();
    updateOverlay();
  }

  function add(type, over = {}) {
    if (items.length >= max) {
      hooks.say(`A label can have ${max} layers at most: delete one first.`, true);
      return false;
    }
    const room = area();
    let box = room;
    if (type === "text" && items.some((l) => l.t === "text")) box = { ...room, y: room.y + Math.round(room.h / 2), h: Math.round(room.h / 2) };
    if (type === "qr") box = { x: Math.round((W - 120) / 2), y: Math.round((SH - 120) / 2), w: 120, h: 120 };
    const item = full({ ...box, t: type, ...(type === "sticker" ? { name: "star", scale: 3 } : {}), ...over });
    if (type === "sticker") {
      item.x = Math.round((W - item.w) / 2);
      item.y = Math.round((SH - item.h) / 2);
    }
    items.push(item);
    selected = items.length - 1;
    notifyForm();
    select(selected);
    return true;
  }

  const addButtons = [];
  const addButton = (text, title, run) => {
    const button = el("button", { type: "button", className: "gel", title }, text);
    button.addEventListener("click", run);
    addBar.append(button);
    addButtons.push(button);
  };
  for (const type of types) {
    // a picture layer is made when a picture arrives, so + Picture opens the chooser (cancelling it leaves nothing behind)
    const run = type === "image" && hooks.choosePicture ? () => hooks.choosePicture(false) : () => add(type);
    addButton(`+ ${KINDS[type]}`, `Add a ${KINDS[type].toLowerCase()} layer`, run);
    if (type === "image" && hooks.choosePicture && CAN_CAPTURE) addButton("+ Photo", "Take a photo with the camera", () => hooks.choosePicture(true));
  }

  function emit() { // the label changed: the form hears of it, the list and the selection box follow
    renderList();
    emitLight();
  }
  function emitLight() { // the same, when nothing the list shows has changed (a drag, a nudge, a show/hide)
    updateOverlay();
    notifyForm();
  }

  // --- the inspector ----------------------------------------------------------------------------------------------------
  let picker = null; // the sticker picker is built once (about 80 canvases) and reused by every sticker layer
  function stickerPicker(field, notify) {
    if (!picker) picker = buildStickerPicker();
    picker.notify = notify;
    return picker.control;
  }
  function buildStickerPicker() {
    const self = { notify: () => {}, control: null };
    let value = "";
    const buttons = new Map();
    const grid = el("div", { className: "sticker-groups" });
    const sections = new Map(); // name -> its <details>: the group holding the chosen sticker is the one that is open
    for (const group of options.sticker_groups) {
      const part = el("div", { className: "stickers", role: "group" });
      part.setAttribute("aria-label", group.label);
      const section = el("details", { className: "sticker-group" }, el("summary", {}, group.label), part);
      grid.append(section);
      for (const name of group.stickers) {
        sections.set(name, section);
        const { label, rows } = options.stickers[name];
        const icon = el("canvas", { width: rows.length, height: rows.length });
        const context = icon.getContext("2d");
        rows.forEach((line, y) => [...line].forEach((c, x) => { if (c === "1") context.fillRect(x, y, 1, 1); }));
        const button = el("button", { type: "button", className: "sticker", title: label }, icon);
        button.setAttribute("aria-label", label);
        button.addEventListener("click", () => {
          value = name;
          show();
          self.notify();
        });
        buttons.set(name, button);
        part.append(button);
      }
    }
    const show = () => buttons.forEach((b, name) => b.setAttribute("aria-pressed", String(name === value)));
    self.control = { root: grid, get: () => value, set: (v) => { value = v; show(); if (sections.has(v)) sections.get(v).open = true; }, disable() {} };
    return self;
  }

  function outlineControl(field, item) { // its window can be open while a picture arrives and another layer, or new controls, take over
    const control = hooks.outline(field, () => {
      if (items[selected] === item && inspectorControls.controls.get(field.name) !== control) buildInspector();
      emit();
    }, () => (items.includes(item) ? item : null));
    return control;
  }

  let dropFonts = null; // takes the font picker's page-wide listener off before the inspector is rebuilt
  function buildInspector() {
    if (dropFonts) dropFonts();
    dropFonts = null;
    inspector.replaceChildren();
    inspectorControls = null;
    if (selected === PAPER) {
      inspector.append(el("h3", { className: "inspector-title" }, "Paper"),
        el("p", { className: "needs-hint" }, "The label itself: click the empty label to get here."), ...paperRows);
      return;
    }
    const item = items[selected];
    if (!item) {
      inspector.append(el("p", { className: "needs-hint" }, "Add a layer, or click one on the label."));
      return;
    }
    const mine = layerFields.filter((f) => f.tab === item.t);
    const box = layerFields.filter((f) => f.tab === "box" && (item.t !== "sticker" || f.name === "x" || f.name === "y"));
    const orient = layerFields.filter((f) => f.tab === "orient");
    const group = [...mine, ...orient, ...box];
    const controls = new Map();
    const widgets = { image: hooks.image, sticker: stickerPicker, outline: (field) => outlineControl(field, item) };
    for (const field of group) {
      controls.set(field.name, makeControl(field, startValueOf(field, item), edited, widgets));
      if (["image", "sticker", "outline"].includes(field.kind)) controls.get(field.name).set(item[field.name]); // (widgets start empty)
    }
    const { rows, nodes } = layoutFields(group, controls);
    inspectorControls = { group, controls, nodes };

    const footer = el("div", { className: "reset-row buttons" });
    const tool = (text, title, run, disabled = false) => {
      const button = el("button", { type: "button", className: "gel", title, disabled }, text);
      button.addEventListener("click", run);
      footer.append(button);
    };
    tool("Rotate", "Turn this layer a quarter turn clockwise", rotate);
    tool("Forward", "Move this layer above the next one", () => moveLayer(1), selected === items.length - 1);
    tool("Back", "Move this layer below the previous one", () => moveLayer(-1), selected === 0);
    tool("Duplicate", "Copy this layer", duplicate, items.length >= max);
    tool("Delete", "Remove this layer", remove);
    inspector.append(el("h3", { className: "inspector-title" }, KINDS[item.t]), ...rows, footer);
    if (item.t === "image") {
      inspector.insertBefore(el("p", { className: "needs-hint" },
        "Pinch the label (Ctrl+scroll with a mouse) to zoom: the label's edges crop the picture, and dragging chooses what shows. Twist two fingers (Alt+scroll) to turn it."),
      inspector.children[1]);
    }
    refreshRules();
    const font = controls.get("font");
    if (font && font.input) dropFonts = hooks.fonts(font.input) || null;
  }

  function refreshRules() { // show_when / enable_when, as form.js does for the label's own fields
    if (!inspectorControls) return;
    const { group, controls, nodes } = inspectorControls;
    for (const f of group) {
      if (f.show_when.length) nodes.get(f.name).hidden = !shows(f, controls);
      if (f.enable_when.length) controls.get(f.name).disable(!f.enable_when[1].includes(controls.get(f.enable_when[0]).get()));
    }
  }

  function edited() { // a control of the inspector changed: read them back into the layer
    const item = items[selected];
    if (!item || !inspectorControls) return;
    const { group, controls } = inspectorControls;
    const gated = new Set(group.map((f) => f.gate).filter(Boolean));
    const [turned, fit] = [item.rot, item.fit];
    for (const f of group) {
      if (!gated.has(f.name)) Object.assign(item, valueOf(f, controls.get(f.name), controls, item));
    }
    if (item.t === "image" && item.fit !== fit) { // back to the whole picture: the box takes its shape again
      fitPicture(item, pictureSizes.get(item.path));
      syncBox();
    }
    item.rot = Number(item.rot) || 0; // (a choice's value is text)
    item.tilt = Number(item.tilt) || 0;
    const [mw, mh] = maxSize(item); // (the Width and Height boxes go up to a zoomed picture's size)
    if (item.w > mw || item.h > mh) {
      [item.w, item.h] = [Math.min(item.w, mw), Math.min(item.h, mh)];
      syncBox();
    }
    if ((item.rot / 90) % 2 !== (turned / 90) % 2) swapBox(item); // a quarter turn turns the box too
    if (item.t === "sticker") [item.w, item.h] = sizeOf(item);
    refreshRules();
    emit();
  }
  function syncBox() { // the box was moved or resized on the label: the number boxes follow
    if (!inspectorControls) return;
    const item = items[selected];
    for (const [name, control] of inspectorControls.controls) {
      if (["x", "y", "w", "h", "scale", "tilt"].includes(name)) control.set(item[name]);
      if (name === "rot") control.set(String(item.rot));
    }
  }

  const pictureSizes = new Map(); // path -> [w, h] of the pictures added this visit (not saved: only for fitting boxes)
  function fitPicture(item, size) { // the box takes the picture's shape, as large as fits in the box it had, centred there
    if (!size || item.fit !== "contain") return; // ("Fill the box" crops to the box the user drew: leave it)
    let [pw, ph] = size;
    if (!(pw > 0 && ph > 0)) return;
    if ((item.rot / 90) % 2) [pw, ph] = [ph, pw];
    const scale = Math.min(item.w / pw, item.h / ph);
    const [w, h] = [clamp(Math.round(pw * scale), minBox, W), clamp(Math.round(ph * scale), minBox, SH)];
    item.x += Math.round((item.w - w) / 2);
    item.y += Math.round((item.h - h) / 2);
    [item.w, item.h] = [w, h];
  }

  function swapBox(item) { // a quarter turn about the box's centre: wide becomes tall (a sticker is square: nothing to do)
    if (item.t === "sticker") return;
    const [cx, cy] = [item.x + item.w / 2, item.y + item.h / 2];
    if (item.w > W || item.h > SH) { // a zoomed picture turns about its centre as it is, cropped by the label
      const [mw, mh] = maxSize(item);
      [item.w, item.h] = [Math.min(item.h, mw), Math.min(item.w, mh)];
      placeOnLabel(item, Math.round(cx - item.w / 2), Math.round(cy - item.h / 2));
      syncBox();
      return;
    }
    const room = area(); // (a turned box stays inside the frame: a wide box turned would otherwise run under the bars)
    [item.w, item.h] = [clamp(item.h, minBox, room.w), clamp(item.w, minBox, room.h)];
    item.x = clamp(Math.round(cx - item.w / 2), room.x, room.x + room.w - item.w);
    item.y = clamp(Math.round(cy - item.h / 2), room.y, room.y + room.h - item.h);
    syncBox();
  }
  function rotate() {
    const item = items[selected];
    if (!item) return;
    item.rot = (item.rot + 90) % 360;
    swapBox(item);
    if (inspectorControls && inspectorControls.controls.has("rot")) inspectorControls.controls.get("rot").set(String(item.rot));
    emit();
  }

  function moveLayer(by) {
    const to = selected + by;
    if (to < 0 || to >= items.length) return;
    [items[selected], items[to]] = [items[to], items[selected]];
    selected = to;
    notifyForm();
    select(selected);
  }
  function duplicate() {
    if (items.length >= max) return;
    const copy = { ...items[selected], x: items[selected].x + 8, y: items[selected].y + 8 };
    items.splice(selected + 1, 0, copy);
    notifyForm();
    select(selected + 1);
  }
  function remove() {
    if (!items[selected]) return;
    hooks.say(`${KINDS[items[selected].t]} layer deleted. Undo (Ctrl+Z, or Edit → Undo) brings it back.`);
    items.splice(selected, 1);
    selected = items.length ? Math.min(selected, items.length - 1) : NONE;
    notifyForm();
    select(selected);
  }

  // --- the selection box over the preview --------------------------------------------------------------------------------
  const frame = el("div", { className: "sel-box", hidden: true });
  const handle = el("div", { className: "sel-handle", title: "Drag to resize (Shift keeps the shape)" });
  frame.append(handle);
  const overlay = el("div", { className: "layers-overlay", tabIndex: 0, hidden: true }, frame);
  const guides = el("div", { className: "snap-guides" }); // the lines a dragged layer has landed on
  overlay.append(guides);
  overlay.setAttribute("aria-label", "Layers on the label: click one to select it, drag to move, arrow keys nudge, Delete removes");

  // a whole picture (not cropped) keeps its shape when resized: stretching its box would only add empty space round it
  const keepsShape = (item) => item.t === "image" && item.fit === "contain" && !!item.path;
  function updateOverlay() {
    const item = items[selected];
    frame.hidden = !item;
    if (!item) return;
    handle.title = keepsShape(item) ? "Drag to resize (Shift changes the shape)" : "Drag to resize (Shift keeps the shape)";
    const [w, h] = sizeOf(item);
    // drawn where it is on the label: a picture zoomed past the edges would put its outline and handle out of reach
    // (a tilted box is drawn whole, tilted with the layer)
    const tilt = item.tilt || 0;
    const [x0, y0] = tilt ? [item.x, item.y] : [Math.max(0, item.x), Math.max(0, item.y)];
    const [x1, y1] = tilt ? [item.x + w, item.y + h] : [Math.min(W, item.x + w), Math.min(SH, item.y + h)];
    frame.style.transform = tilt ? `rotate(${tilt}deg)` : "";
    frame.style.left = `${(x0 / W) * 100}%`;
    frame.style.top = `${(y0 / SH) * 100}%`;
    frame.style.width = `${(Math.max(0, x1 - x0) / W) * 100}%`;
    frame.style.height = `${(Math.max(0, y1 - y0) / SH) * 100}%`;
  }

  const at = (event) => {
    const box = overlay.getBoundingClientRect();
    return [((event.clientX - box.left) / box.width) * W, ((event.clientY - box.top) / box.height) * SH];
  };
  // a layer that shows nothing yet (no text, no QR data, no picture) isn't grabbed from the label unless it is the selected
  // one: an empty text box covering the label would otherwise catch every tap on blank paper and move something invisible
  const showsNothing = (item) => (item.t === "text" && !item.text.trim()) || (item.t === "qr" && !item.data.trim()) || (item.t === "image" && !item.path);
  function pick(px, py) { // the smallest visible layer under the point (a text box can cover the whole label); on a tie the top one
    let best = -1;
    let bestArea = Infinity;
    items.forEach((item, i) => {
      const [w, h] = sizeOf(item);
      const [x, y] = turnAbout([px, py], [item.x + w / 2, item.y + h / 2], -(item.tilt || 0)); // (in the box's own frame)
      if (item.hidden || (i !== selected && showsNothing(item)) || x < item.x || y < item.y || x >= item.x + w || y >= item.y + h) return;
      if (w * h <= bestArea) [best, bestArea] = [i, w * h];
    });
    return best;
  }

  // a layer can hang off the edge (a cropped look), but a corner of it stays on the label so it can be grabbed again
  const KEEP = 8;
  function placeOnLabel(item, x, y) {
    const [w, h] = sizeOf(item);
    item.x = clamp(x, KEEP - w, W - KEEP);
    item.y = clamp(y, KEEP - h, SH - KEEP);
  }

  // Dragging lands on the label's middle, edges and margin, on other layers' edges and middles, and halfway between two
  // things (snap.js). Ctrl holds it off. Only a direction the pointer has really moved in snaps, so a
  // tap that trembles doesn't make the layer jump. (Both in pixels on the screen, whatever size the label is drawn at;
  // the reach is short because a finger has no Ctrl.)
  const SNAP_PIXELS = 4;
  const MOVED_PIXELS = 4;
  function snapped(item, dx, dy) {
    const dots = W / overlay.getBoundingClientRect().width; // in one pixel
    const reach = clamp(SNAP_PIXELS * dots, 2, 8);
    const moved = (by) => Math.abs(by) > Math.max(1, MOVED_PIXELS * dots);
    const box = (l) => { const [w, h] = sizeOf(l); return { x: l.x, y: l.y, w, h, tilt: l.tilt || 0 }; };
    const others = items.filter((l) => l !== item && !l.hidden && !showsNothing(l)).map(box);
    const found = snapMove(box(item), others, { w: W, h: SH }, area(), reach, { x: moved(dx), y: moved(dy) });
    placeOnLabel(item, found.x, found.y);
    showGuides(found.guides.filter((g) => item[g.axis] === found[g.axis])); // (not where the label's edge held it back)
  }
  function showGuides(found) {
    guides.replaceChildren(...found.map((g) => {
      const line = el("div", { className: `snap-guide ${g.axis}${g.from === undefined ? "" : " gap"}` });
      const [along, across, length, start, side] = g.axis === "x" ? [W, SH, "width", "left", "top"] : [SH, W, "height", "top", "left"];
      if (g.from === undefined) { // a line right across the label
        line.style[start] = `${(g.at / along) * 100}%`;
      } else {
        line.style[start] = `${(g.from / along) * 100}%`;
        line.style[length] = `${((g.to - g.from) / along) * 100}%`;
        line.style[side] = `${(clamp(g.across, 0, across) / across) * 100}%`;
      }
      return line;
    }));
  }

  // Zoom: two fingers pinch the selected layer (and move it with them), or Ctrl+scroll (a trackpad pinch sends that) does
  // it about the pointer. A picture can grow past the label: its edges crop it. The point under the fingers stays put.
  // Twisting the fingers turns it too (a quarter turn and a tilt), about the same point; it lands on straight (or on a
  // quarter turn) when it comes within TWIST_SNAP degrees of one.
  const TWIST_SNAP = 4;
  function zoom(item, start, factor, from, to, twist = 0) {
    let turned = 0;
    if (twist) {
      const before = start.rot + (start.tilt || 0);
      let total = before + twist;
      const straight = Math.round(total / 90) * 90;
      if (Math.abs(total - straight) <= TWIST_SNAP) total = straight;
      turned = total - before;
      item.rot = ((straight % 360) + 360) % 360;
      item.tilt = Math.round(total - straight);
    }
    const across = item.t !== "sticker" && (item.rot / 90) % 2 !== (start.rot / 90) % 2; // a quarter turn swaps the box's sides
    const [sw, sh] = sizeOf(start);
    const centre = [start.x + sw / 2, start.y + sh / 2];
    if (item.t === "sticker") {
      const scale = clamp(Math.round(start.scale * factor), 1, options.layers.max_scale);
      item.scale = scale;
      [item.w, item.h] = [stickerSide({ ...start, scale }), stickerSide({ ...start, scale })];
    } else {
      const [mw, mh] = maxSize(item);
      const [lw, lh] = across ? [mh, mw] : [mw, mh]; // (the limits of the box before its sides swap)
      const f = clamp(factor, Math.max(minBox / start.w, minBox / start.h), Math.min(lw / start.w, lh / start.h));
      [item.w, item.h] = across ? [Math.round(start.h * f), Math.round(start.w * f)] : [Math.round(start.w * f), Math.round(start.h * f)];
    }
    const f = item.t === "sticker" ? item.w / sw : (across ? item.h / start.w : item.w / start.w);
    const [cx, cy] = turnAbout([to[0] + (centre[0] - from[0]) * f, to[1] + (centre[1] - from[1]) * f], to, turned);
    placeOnLabel(item, Math.round(cx - item.w / 2), Math.round(cy - item.h / 2));
  }
  const fingers = new Map(); // pointerId -> where it is (in dots), while down
  let pinch = null;
  const spread = () => {
    const [a, b] = [...fingers.values()];
    return [Math.hypot(a[0] - b[0], a[1] - b[1]), [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI];
  };
  const twistSince = (from, now) => ((((now - from) % 360) + 540) % 360) - 180; // degrees clockwise, -180..180
  overlay.addEventListener("wheel", (event) => {
    const item = items[selected];
    if (!(event.ctrlKey || event.altKey) || !item) return; // (a plain scroll scrolls the page)
    event.preventDefault();
    const point = at(event);
    if (event.altKey) { // Alt+scroll turns it about its centre, 5° a notch
      const [w, h] = sizeOf(item);
      const centre = [item.x + w / 2, item.y + h / 2];
      zoom(item, { ...item }, 1, centre, centre, Math.sign(event.deltaY || event.deltaX) * 5);
    } else {
      zoom(item, { ...item }, Math.exp(-event.deltaY * 0.01), point, point);
    }
    syncBox();
    emitLight();
  }, { passive: false });

  let drag = null;
  overlay.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    overlay.focus({ preventScroll: true });
    try { overlay.setPointerCapture(event.pointerId); } catch (_) { /* a synthetic event */ }
    fingers.set(event.pointerId, at(event));
    if (fingers.size === 2 && items[selected]) { // a second finger: the drag becomes a pinch
      const [distance, middle, angle] = spread();
      drag = null;
      showGuides([]);
      pinch = { distance: Math.max(1, distance), middle, angle, item: items[selected], start: { ...items[selected] } };
      return;
    }
    if (fingers.size > 1) return;
    const [x, y] = at(event);
    if (event.target === handle && items[selected]) {
      drag = { mode: "resize", x, y, item: items[selected], start: { ...items[selected] } };
      return;
    }
    const hit = pick(x, y);
    if (hit < 0 && items[selected]) { // blank paper: deselect when the finger lifts, unless a second one makes it a pinch
      drag = { mode: "deselect" }; // (two fingers either side of a thin layer are on the paper, not on it)
      return;
    }
    if (hit !== selected) select(hit >= 0 ? hit : PAPER);
    if (hit >= 0) drag = { mode: "move", x, y, item: items[hit], start: { ...items[hit] } };
  });
  overlay.addEventListener("pointermove", (event) => {
    if (fingers.has(event.pointerId)) fingers.set(event.pointerId, at(event));
    if (pinch) {
      if (fingers.size < 2) return;
      const [distance, middle, angle] = spread();
      zoom(pinch.item, pinch.start, distance / pinch.distance, pinch.middle, middle, twistSince(pinch.angle, angle));
      syncBox();
      emitLight();
      return;
    }
    if (!drag) {
      overlay.style.cursor = pick(...at(event)) >= 0 ? "move" : "";
      return;
    }
    if (drag.mode === "deselect") return;
    const [x, y] = at(event);
    const { item, start } = drag;
    const tilt = drag.mode === "move" ? 0 : start.tilt || 0; // (a tilted box is resized along its own sides)
    const [dx, dy] = turnAbout([x - drag.x, y - drag.y], [0, 0], -tilt).map(Math.round);
    if (drag.mode === "move") {
      placeOnLabel(item, start.x + dx, start.y + dy);
      if (event.ctrlKey || event.metaKey) showGuides([]);
      else snapped(item, dx, dy);
    } else if (item.t === "sticker") {
      const side = stickerSide(start) + Math.max(dx, dy);
      item.scale = clamp(Math.round(side / (stickerSide(start) / start.scale)), 1, options.layers.max_scale);
      [item.w, item.h] = sizeOf(item);
    } else if (keepsShape(item) !== event.shiftKey) { // (Shift swaps: keeps a text box's shape, frees a picture's)
      const ratio = start.h / start.w;
      const [mw, mh] = maxSize(item);
      const grow = Math.abs(dx) >= Math.abs(dy) / ratio ? dx : dy / ratio; // follow whichever way the pointer went further
      item.w = clamp(Math.round(start.w + grow), minBox, Math.min(mw, mh / ratio));
      item.h = clamp(Math.round(item.w * ratio), minBox, mh);
    } else {
      const [mw, mh] = maxSize(item);
      item.w = clamp(start.w + dx, minBox, mw);
      item.h = clamp(start.h + dy, minBox, mh);
    }
    if (drag.mode !== "move" && tilt) { // its top-left corner stays where it is on the label, not its unturned one
      const [sw, sh] = sizeOf(start);
      const [w, h] = sizeOf(item);
      const corner = turnAbout([start.x, start.y], [start.x + sw / 2, start.y + sh / 2], tilt);
      const [cx, cy] = turnAbout([corner[0] + w / 2, corner[1] + h / 2], corner, tilt);
      [item.x, item.y] = [Math.round(cx - w / 2), Math.round(cy - h / 2)];
    }
    syncBox();
    emitLight();
  });
  const release = (event) => {
    fingers.delete(event.pointerId);
    if (pinch && fingers.size < 2) pinch = null; // (the finger left behind doesn't start a drag: the layer would jump)
    if (drag && drag.mode === "deselect" && event.type === "pointerup") select(PAPER);
    drag = null;
    showGuides([]);
  };
  overlay.addEventListener("pointerup", release);
  overlay.addEventListener("pointercancel", release);
  overlay.addEventListener("keydown", (event) => {
    const item = items[selected];
    if (!item || event.ctrlKey || event.metaKey) return;
    const step = event.shiftKey ? 10 : 1;
    const move = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[event.key];
    if (move) {
      event.preventDefault();
      placeOnLabel(item, item.x + move[0], item.y + move[1]);
      syncBox();
      emitLight();
    } else if (event.key === "Delete" || event.key === "Backspace") {
      event.preventDefault();
      remove();
    }
  });

  // --- what the form sees ------------------------------------------------------------------------------------------------
  function make(field, notify) {
    notifyForm = notify;
    const control = {
      root,
      get: toText,
      set(text) { // a stored label (a preset, a file, the last visit); "" is a new label, which starts with one empty text
        let raw = [];
        try { raw = JSON.parse(text || "[]"); } catch (_) { /* damaged: start again */ }
        items = (Array.isArray(raw) ? raw : []).filter((l) => l && typeof l === "object").slice(0, max).map(full);
        if (!items.length) items = [full({ t: "text", ...area() })];
        const keep = keepNext && (selected === PAPER || (selected >= 0 && selected < items.length));
        keepNext = false;
        select(keep ? selected : items.length - 1);
      },
      disable() {},
    };
    control.set(""); // a first visit starts with one empty text layer
    seenArea = area();
    return control;
  }

  return {
    make,
    overlay,
    setPaper(rows) { // the form's Paper controls, shown when the Paper entry is selected
      paperRows = rows;
      if (selected === PAPER) buildInspector();
    },
    setActive(on) { // the selection box is only there while the Layers tab is open
      active = on;
      overlay.hidden = !on;
    },
    isActive: () => active,
    keepSelection() { keepNext = true; },
    syncPaper() { seenArea = area(); },
    paperChanged() { // the frame changed: a text or picture layer that filled the old usable area fills the new one
      const before = seenArea || area();
      seenArea = area();
      let changed = false;
      for (const item of items) {
        if ((item.t === "text" || item.t === "image") && item.x === before.x && item.y === before.y && item.w === before.w && item.h === before.h) {
          Object.assign(item, seenArea);
          changed = true;
        }
      }
      if (changed) {
        syncBox();
        emitLight();
      }
    },
    // a picture the user chose, dropped or pasted: `replace` (from a picture control) sets the selected picture layer's
    // picture; otherwise it fills an empty selected picture layer, or becomes a new layer. `size` ([w, h], upright) gives
    // the box the picture's shape.
    usePicture(path, name, replace, size = null) {
      if (size) pictureSizes.set(path, size);
      const item = items[selected];
      if (item && item.t === "image" && (replace || !item.path)) {
        if (item.path !== path) Object.assign(item, { outline: "", ...(item.shape === "drawn" ? { shape: "none" } : {}) }); // (it was drawn round something in the old one)
        item.path = path;
        fitPicture(item, size);
        syncBox();
        emit();
        buildInspector();
        return true;
      }
      if (!add("image", { path })) return false; // (at the limit, add says so)
      fitPicture(items[selected], size);
      syncBox();
      emitLight();
      return true;
    },
    selectedImage: () => !!(items[selected] && items[selected].t === "image"),
  };
}
