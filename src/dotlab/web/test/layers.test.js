import test, { after } from "node:test";
import assert from "node:assert/strict";
import { createLayersWidget } from "../layers.js";

// The widget on a page of fake elements, with one kind of control: the outline's. `outlines` are the ones it made, newest
// last: {stored, layer, value}, as outline.js gets and keeps them.
function widget() {
  class Fake extends EventTarget {
    children = [];
    style = {};
    classList = { add() {}, remove() {}, toggle() {}, contains: () => false };
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.children = nodes; }
    insertBefore(node) { this.children.push(node); }
    setAttribute() {}
  }
  globalThis.document = { createElement: () => new Fake() };
  const box = { x: 0, y: 0, w: 384, h: 224, hidden: false, rot: 0, tilt: 0 };
  const options = {
    layers: { types: ["text", "image"], max: 48, min_box: 8, max_scale: 9, picture_zoom: 3,
      defaults: { text: { t: "text", ...box, text: "" }, image: { t: "image", ...box, path: "", fit: "contain", shape: "none", outline: "" } } },
    geometry: { width: 384, sticker_height: 224, margin: 8, bar_height: 14, border_insets: {} },
    form: { layer_fields: [{ name: "outline", kind: "outline", label: "Outline", tab: "image", show_when: [], enable_when: [] }] },
    stickers: {}, sticker_groups: [],
  };
  const outlines = [];
  const outline = (field, stored, layer) => {
    const made = { stored, layer, value: "" };
    outlines.push(made);
    return { root: new Fake(), get: () => made.value, set: (v) => { made.value = v; }, disable() {} };
  };
  let told = 0;
  const ui = createLayersWidget(options, { outline, choosePicture() {}, fonts: () => null, say() {}, paper: () => ({}) });
  const control = ui.make({}, () => { told += 1; });
  control.set(JSON.stringify([{ t: "image", x: 0, y: 0, w: 300, h: 200, path: "one.png", shape: "drawn" }]));
  return { ui, control, outlines, told: () => told, layers: () => JSON.parse(control.get()).map((l) => [l.path, l.outline || ""]) };
}
after(() => { delete globalThis.document; });
const LINE = "100,100 900,100 900,900";

test("an outline drawn while another picture arrives goes to the layer it was drawn for", () => {
  const { ui, outlines, told, layers } = widget();
  const window = outlines.at(-1); // its Draw… was pressed
  ui.usePicture("two.png", "two.png", false);
  assert.deepEqual(layers(), [["one.png", ""], ["two.png", ""]]);
  const before = told();
  window.layer().outline = LINE;
  window.stored();
  assert.deepEqual(layers(), [["one.png", LINE], ["two.png", ""]]);
  assert.equal(told(), before + 1); // the label is redrawn, and the step can be undone
  assert.equal(outlines.at(-1).value, ""); // the inspector still shows the new picture's
});

test("controls made again for the same layer show the new outline", () => {
  const { ui, outlines, layers } = widget();
  const window = outlines.at(-1);
  ui.usePicture("one.png", "one.png", true); // the same picture chosen again
  assert.notEqual(outlines.at(-1), window);
  window.layer().outline = LINE;
  window.stored();
  assert.deepEqual([outlines.at(-1).value, layers()], [LINE, [["one.png", LINE]]]);
});

test("a layer that is gone, because another label was opened, is not offered", () => {
  const { control, outlines } = widget();
  const window = outlines.at(-1);
  control.set(JSON.stringify([{ t: "image", path: "one.png", shape: "drawn" }]));
  assert.equal(window.layer(), null);
});
