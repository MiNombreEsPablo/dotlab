// File > New from template…: the engine's ready-made labels (dotlab/templates.py, options.templates) as a grid of small
// labels to choose from. The thumbnails are drawn one by one while the dialog is open, and kept.
//   const templates = createTemplatesDialog({ options, engine, colors, use(template) });   templates.open()
// (the dialog itself is in index.html)

const $ = (id) => document.getElementById(id);

// The templates under their group's title, both in the order given: [[title, [template, ...]], ...]
export function grouped(templates) {
  const groups = new Map();
  for (const template of templates) {
    if (!groups.has(template.group)) groups.set(template.group, []);
    groups.get(template.group).push(template);
  }
  return [...groups];
}

// Draws what isn't drawn yet, in order, while wanted() says so. One that fails is skipped (and tried again next time).
export async function drawMissing(keys, drawn, { wanted, draw, painted }) {
  for (const key of keys) {
    if (!wanted()) return;
    if (drawn.has(key)) continue;
    try {
      drawn.set(key, await draw(key));
      painted(key);
    } catch (_) { /* its name is there: it can still be chosen */ }
  }
}

export function createTemplatesDialog({ options, engine, colors, use }) {
  const { width, sticker_height: height } = options.geometry;
  const dialog = $("templates");
  const canvases = new Map(); // key -> its canvas
  const drawn = new Map(); // key -> its pixels
  let drawing = false;

  function paint(key) {
    const pixels = drawn.get(key);
    if (!pixels) return;
    const { ink, paper } = colors();
    const context = canvases.get(key).getContext("2d");
    const image = context.createImageData(width, height);
    for (let i = 0; i < width * height; i++) {
      image.data.set(pixels[i] < 128 ? ink : paper, i * 4);
      image.data[i * 4 + 3] = 255;
    }
    context.putImageData(image, 0, 0);
  }

  function build() {
    for (const [title, templates] of grouped(options.templates)) {
      const grid = Object.assign(document.createElement("div"), { className: "template-group" });
      for (const template of templates) {
        const button = Object.assign(document.createElement("button"), { type: "button", className: "template" });
        const canvas = Object.assign(document.createElement("canvas"), { width, height });
        canvas.setAttribute("aria-hidden", "true"); // (the button's name says it)
        canvases.set(template.key, canvas);
        button.append(canvas, template.title);
        button.addEventListener("click", () => {
          dialog.close();
          use(template);
        });
        grid.append(button);
      }
      $("templates-list").append(Object.assign(document.createElement("h3"), { textContent: title }), grid);
    }
  }

  return {
    async open() {
      if (!canvases.size) build();
      for (const key of drawn.keys()) paint(key); // (the look, and so the colours, may have changed)
      dialog.showModal();
      $("templates-list").querySelector("button").focus(); // (or the browser focuses the scrolling list itself)
      if (drawing) return;
      drawing = true;
      await drawMissing([...canvases.keys()], drawn, {
        wanted: () => dialog.open,
        draw: async (key) => (await engine.preview(await engine.templateThumbnail(key))).pixels,
        painted: paint,
      });
      drawing = false;
    },
  };
}
