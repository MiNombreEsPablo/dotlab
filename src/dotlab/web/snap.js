// Snapping: where a layer lands while it is dragged on the label, when an edge or its middle comes near a line worth being
// on, and the guide lines that say why. Pure arithmetic in dots, no page (tested in test/snap.test.js).

// The upright rectangle a box covers on the label: a tilted one reaches further than its box.
export function extent({ x, y, w, h, tilt = 0 }) {
  const a = (Math.abs(tilt) * Math.PI) / 180;
  const [rw, rh] = tilt ? [(w * Math.cos(a) + h * Math.sin(a)) / 2, (h * Math.cos(a) + w * Math.sin(a)) / 2] : [w / 2, h / 2];
  const [cx, cy] = [x + w / 2, y + h / 2];
  return { x0: cx - rw, y0: cy - rh, x1: cx + rw, y1: cy + rh };
}

// One direction. `lines`: where to land, the ones that win a tie first. `sides`: [start, end] of what lies beside the box.
function along(start, end, lines, sides, reach) {
  const middle = (start + end) / 2;
  let best = null;
  for (const line of lines) {
    for (const point of [middle, start, end]) {
      const by = line - point;
      if (Math.abs(by) <= reach && (!best || Math.abs(by) < Math.abs(best.by))) best = { by, line };
    }
  }
  // the middle of the room between the nearest things on either side (none when it lies partly over one
  // of them; what it lies wholly on, such as a background picture, is not a neighbour)
  const isBefore = ([, b]) => b <= middle && b <= start + reach;
  const isAfter = ([a]) => a >= middle && a >= end - reach;
  if (!sides.every((side) => isBefore(side) || isAfter(side) || (side[0] <= start && side[1] >= end))) return best;
  const before = Math.max(-Infinity, ...sides.filter(isBefore).map(([, b]) => b));
  const after = Math.min(Infinity, ...sides.filter(isAfter).map(([a]) => a));
  const by = (before + after) / 2 - middle;
  if (Number.isFinite(by) && after - before >= end - start && Math.abs(by) <= reach && (!best || Math.abs(by) < Math.abs(best.by))) {
    best = { by, gaps: [[before, start + by], [end + by, after]] };
  }
  return best;
}

// box: the dragged layer {x, y, w, h, tilt}; others: the layers it may line up with; label: {w, h}; room: {x, y, w, h}, the
// label inside its margin or frame; reach: how near counts, in dots; axes: which directions may snap.
// -> {x, y (whole dots), guides: [{axis: "x" | "y", at}, or {axis, from, to, across} for one of two equal gaps]}
export function snapMove(box, others, label, room, reach, axes = { x: true, y: true }) {
  const me = extent(box);
  const rest = others.map(extent);
  const guides = [];
  const moved = { x: box.x, y: box.y };
  for (const [axis, a, b, size, c, d] of [["x", "x0", "x1", "w", "y0", "y1"], ["y", "y0", "y1", "h", "x0", "x1"]]) {
    if (!axes[axis]) continue;
    const lines = [label[size] / 2, 0, label[size], room[axis], room[axis] + room[size]];
    for (const o of rest) lines.push((o[a] + o[b]) / 2, o[a], o[b]);
    const beside = rest.filter((o) => o[c] < me[d] && o[d] > me[c]).map((o) => [o[a], o[b]]);
    // (equal gaps are for a layer between two others, or between one and the label's edge; the label's middle covers the rest)
    const sides = beside.length ? [...beside, [-Infinity, 0], [label[size], Infinity]] : [];
    const found = along(me[a], me[b], lines, sides, reach);
    if (!found) continue;
    moved[axis] = Math.round(box[axis] + found.by);
    if (found.gaps) for (const [from, to] of found.gaps) guides.push({ axis, from, to, across: (me[c] + me[d]) / 2 });
    else guides.push({ axis, at: found.line });
  }
  return { ...moved, guides };
}
