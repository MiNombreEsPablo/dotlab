// Undo and redo for the whole label. A step is the label as it settled (`stepMs` after the last change), so a slider drag
// or a typed word is one step, not dozens. No DOM: tested with Node (web/test/).
//   createHistory({ read() -> the label, write(label) (async), say(text), limit, stepMs }) ->
//     { start() (the label now is where undo ends), changed(), undo(), redo(), canUndo(), canRedo() }

export function createHistory({ read, write, say, limit = 50, stepMs = 500 }) {
  const back = [];
  const forward = [];
  let settled = null; // the label (JSON) as of the newest step; null until the last visit's label is back
  let timer = null;
  const now = () => JSON.stringify(read());
  function settle() {
    clearTimeout(timer);
    timer = null;
    if (settled === null) return;
    const current = now();
    if (current === settled) return;
    back.push(settled);
    if (back.length > limit) back.shift();
    forward.length = 0;
    settled = current;
  }
  async function travel(from, to, word) {
    settle();
    if (!from.length) return say(`Nothing to ${word}.`);
    to.push(settled);
    const written = write(JSON.parse(from.pop())); // (the label is in the form at once; what follows is the redraw)
    settled = now();
    say("");
    await written;
  }
  return {
    start() { clearTimeout(timer); timer = null; settled = now(); },
    changed() { if (settled === null) return; clearTimeout(timer); timer = setTimeout(settle, stepMs); },
    undo: () => travel(back, forward, "undo"),
    redo: () => travel(forward, back, "redo"),
    canUndo: () => { settle(); return back.length > 0; },
    canRedo: () => { settle(); return forward.length > 0; },
  };
}
