// The Python engine in the browser: Pyodide in a worker, driving dotlab.api.
// Messages in: {id, method, args}; out: {id, result} or {id, error}; {progress} while loading.

let py = null;
let api = null;
let base = "";
const loadedFonts = new Set();

const progress = (text) => self.postMessage({ progress: text });

async function fetchBytes(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return new Uint8Array(await response.arrayBuffer());
}

// The label's fonts are fetched the first time a label needs them (the whole set is 20 MB).
async function ensureFonts(specJson) {
  const needed = api.fonts_needed(specJson);
  const names = needed.toJs();
  needed.destroy();
  for (const name of names) {
    if (loadedFonts.has(name)) continue;
    py.FS.writeFile(`/pkg/dotlab/fonts/${name}`, await fetchBytes(`${base}fonts/${encodeURIComponent(name)}`));
    loadedFonts.add(name);
  }
}

// What went wrong, for the user: the last line of a Python error ("ValueError: That file isn't a picture…") without its class name.
export function pythonMessage(e) {
  return String((e && e.message) || e).trim().split("\n").pop().replace(/^\w+(\.\w+)*(Error|Exception): /, "");
}

// A Python `bytes` result as a Uint8Array we own.
function takeBytes(proxy) {
  const bytes = proxy.toJs();
  proxy.destroy();
  return bytes;
}

const handlers = {
  async init({ baseUrl }) {
    base = baseUrl;
    const manifest = await (await fetch(`${base}engine/manifest.json`)).json();
    progress("Loading Python…");
    const { loadPyodide } = await import(`https://cdn.jsdelivr.net/pyodide/v${manifest.pyodide}/full/pyodide.mjs`);
    py = await loadPyodide();
    progress("Loading Pillow…");
    await py.loadPackage(manifest.packages);
    // what Pyodide doesn't have: wheels the site hosts (a published site never depends on PyPI), else PyPI by name
    const wheels = (manifest.wheels || []).map((name) => new URL(`${base}engine/wheels/${name}`, location.href).href);
    const extras = wheels.length ? wheels : manifest.pypi;
    await py.runPythonAsync(`import micropip\nawait micropip.install(${JSON.stringify(extras)})`);
    progress("Loading the label engine…");
    py.FS.mkdirTree("/pkg/dotlab/fonts");
    for (const name of manifest.python) {
      py.FS.writeFile(`/pkg/dotlab/${name}`, await fetchBytes(`${base}engine/${name}`));
    }
    py.runPython("import sys; sys.path.insert(0, '/pkg')");
    api = py.pyimport("dotlab.api");
    return null;
  },
  async options() {
    return api.options();
  },
  async preview({ spec }) {
    await ensureFonts(spec);
    const pixels = takeBytes(api.preview_pixels(spec));
    const hints = api.hints(spec);
    const list = hints.toJs();
    hints.destroy();
    return { pixels, hints: list };
  },
  async addImage({ data, name }) {
    py.FS.mkdirTree("/tmp/dotlab-incoming");
    py.FS.writeFile("/tmp/dotlab-incoming/upload", data);
    return api.adopt_image("/tmp/dotlab-incoming/upload", name);
  },
  async pictureBytes({ path }) { // the bytes of a picture addImage stored (to remember it between visits)
    return py.FS.readFile(path);
  },
  async imageSize({ path }) { // [width, height] of an adopted picture, upright
    const size = api.image_size(path);
    const list = size.toJs();
    size.destroy();
    return list;
  },
  async migrate({ spec }) { // a label from before layers -> the same label made of layers (JSON text)
    return api.migrate(spec);
  },
  async templateThumbnail({ key }) { // the label to draw for a template (JSON text)
    return api.template_thumbnail(key);
  },
  async presetEntry({ name, spec }) { // what to keep for a preset: {name, spec}
    return api.preset_entry(name, spec);
  },
  async compositionDumps({ spec }) { // the label as a label file (a PNG with the design inside)
    await ensureFonts(spec);
    return { data: takeBytes(api.composition_dumps(spec)), name: `${api.file_stem(spec)}.png` };
  },
  async compositionLoads({ data }) { // the bytes of a label file -> the label, as JSON text
    py.FS.mkdirTree("/tmp/dotlab-incoming");
    py.FS.writeFile("/tmp/dotlab-incoming/label.png", data);
    return api.composition_loads("/tmp/dotlab-incoming/label.png");
  },
  async exportPng({ spec, scale }) {
    await ensureFonts(spec);
    const data = takeBytes(api.export_png(spec, scale));
    return { data, name: `${api.file_stem(spec)}.png` };
  },
  async tspl({ spec }) {
    await ensureFonts(spec);
    return takeBytes(api.tspl_bytes(spec));
  },
  async poster({ spec, layout, content, fit, marks }) { // the label across several stickers: a label each, and their pixels in a row
    await ensureFonts(spec);
    const made = api.poster(spec, layout, content, fit, marks);
    try {
      return { ...JSON.parse(made.get(0)), pixels: takeBytes(made.get(1)) };
    } finally {
      made.destroy();
    }
  },
  async statusProblems({ status }) {
    const problems = api.status_problems(status);
    const list = problems.toJs();
    problems.destroy();
    return list;
  },
};

self.onmessage = async ({ data: { id, method, args } }) => {
  try {
    const result = await handlers[method](args || {});
    const buffers = result instanceof Uint8Array ? [result.buffer] : result && result.pixels instanceof Uint8Array ? [result.pixels.buffer] : result && result.data instanceof Uint8Array ? [result.data.buffer] : [];
    self.postMessage({ id, result }, buffers);
  } catch (e) {
    console.debug(e); // the whole traceback, for a bug report
    self.postMessage({ id, error: pythonMessage(e) });
  }
};
