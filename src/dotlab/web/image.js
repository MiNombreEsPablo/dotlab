// The picture chooser (the schema's "image" field): shows which picture is chosen and lets the user browse, paste or
// remove it, or (on a phone or tablet) take one with the camera. Turning a file into something the engine can use is the page's job: it passes `useFile(file, replace)`
// (`replace` is true when the file was chosen from a picture control, which means "this layer's picture").
//   createImageWidget(useFile, say) -> { make(field, notify) -> control, current(), paste(), choose(camera) }
// `choose` opens the file chooser (or, with `camera`, the camera) for a new picture: the + Picture and + Photo buttons.

const ACCEPT = "image/png,image/jpeg,image/bmp,image/gif,image/webp,.png,.jpg,.jpeg,.bmp,.gif,.webp";

// The Camera button only shows where the file input's `capture` opens the camera: touch devices. A desktop browser
// ignores `capture` and would show the same file dialog as Browse.
export const CAN_CAPTURE = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;

const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};

// A stored picture's file name without the hash the engine puts in front of it ("e521…-holiday.jpg" -> "holiday.jpg").
export function friendlyName(path) {
  const name = path.split("/").pop().replace(/^([0-9a-f]{12,16}-)+/, "");
  if (/^\d{8,}\.\w+$/.test(name)) return "Photo"; // a phone camera's photo: Chrome names it with a long number
  return /^[0-9a-f]{16}\.\w+$/.test(name) || !name ? "Picture" : name;
}

export function createImageWidget(useFile, say) {
  let widget = null;

  async function paste(replace = false) { // the Paste button and Edit > Paste image
    try {
      for (const item of await navigator.clipboard.read()) {
        const type = item.types.find((t) => t.startsWith("image/"));
        if (type) return useFile(new File([await item.getType(type)], "pasted picture", { type }), replace);
      }
      say("There is no picture on the clipboard.");
    } catch (_) {
      say("The browser didn't allow reading the clipboard: click on the page and press Ctrl+V instead.");
    }
  }

  const choosers = {}; // the inputs behind choose(): made once, kept in the page (iOS ignores a click on a detached input)
  function choose(camera = false) {
    const key = camera ? "camera" : "files";
    if (!choosers[key]) {
      const input = el("input", { type: "file", accept: ACCEPT, hidden: true });
      if (camera) input.setAttribute("capture", "environment");
      input.addEventListener("change", () => {
        const [file] = input.files;
        input.value = "";
        if (file) useFile(file, false); // (not "replace": it fills an empty selected picture layer or becomes a new one)
      });
      document.body.append(input);
      choosers[key] = input;
    }
    choosers[key].click();
  }

  function make(field, notify) {
    let path = "";
    const nameLabel = el("span", { className: "picture-name" }, "No picture");
    const picker = el("input", { type: "file", accept: ACCEPT, hidden: true });
    const camera = el("input", { type: "file", accept: ACCEPT, hidden: true });
    camera.setAttribute("capture", "environment"); // the back camera
    const snap = el("button", { type: "button", className: "gel", title: "Take a photo with the camera", hidden: !CAN_CAPTURE }, "Camera");
    snap.setAttribute("aria-label", "Take a photo");
    const browse = el("button", { type: "button", className: "gel", title: field.tip || "" }, "Browse…");
    const pasteButton = el("button", { type: "button", className: "gel", title: "Paste a picture from the clipboard (Ctrl+V)" }, "Paste");
    const clear = el("button", { type: "button", className: "gel clear", hidden: true }, "×");
    clear.setAttribute("aria-label", "Remove the picture");
    browse.setAttribute("aria-label", "Choose a picture");
    const root = el("div", { className: "picture" }, nameLabel, browse, snap, pasteButton, clear, picker, camera);

    function set(newPath, shownName) {
      path = newPath || "";
      nameLabel.textContent = path ? shownName || friendlyName(path) : "No picture";
      nameLabel.title = path ? nameLabel.textContent : "";
      clear.hidden = !path;
    }
    browse.addEventListener("click", () => picker.click());
    snap.addEventListener("click", () => camera.click());
    for (const input of [picker, camera]) {
      input.addEventListener("change", () => {
        const [file] = input.files;
        input.value = ""; // choosing the same file again must still fire
        if (file) useFile(file, true);
      });
    }
    pasteButton.addEventListener("click", () => paste(true));
    clear.addEventListener("click", () => {
      set("");
      notify();
    });

    widget = { root, get: () => path, set, paste: () => paste(true), disable: (off) => { browse.disabled = snap.disabled = pasteButton.disabled = clear.disabled = off; } };
    return widget;
  }
  return { make, current: () => widget, paste, choose };
}
