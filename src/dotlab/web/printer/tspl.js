// Reads back the TSPL job the engine builds (protocol.tspl): its command lines and the BITMAP it carries, so the test
// printer can show what a real one would have been sent. Pure functions, no DOM: tested with Node (web/test/).

const CRLF = [13, 10];

function lineEnd(bytes, from) {
  for (let i = from; i < bytes.length - 1; i++) if (bytes[i] === CRLF[0] && bytes[i + 1] === CRLF[1]) return i;
  return -1;
}

const ascii = (bytes, from, to) => String.fromCharCode(...bytes.subarray(from, to));

// {commands: string[] (every line but the bitmap's data, in order), bitmap: {x, y, width, height, mode, data} | null,
//  copies, density}. The bitmap's `data` is the raw rows, 1 = white (TSPL mode 0), `width` in dots. Throws on a job that
// is cut short or malformed: that is a bug in the engine, and the test printer should say so rather than guess.
export function parseTspl(bytes) {
  const commands = [];
  let bitmap = null;
  let at = 0;
  while (at < bytes.length) {
    const head = ascii(bytes, at, Math.min(bytes.length, at + 7));
    if (head === "BITMAP ") {
      let comma = at; // BITMAP x,y,widthBytes,height,mode, then the data straight after the fifth comma
      for (let seen = 0; seen < 5; seen++) {
        comma = bytes.indexOf(44, comma + 1);
        if (comma < 0) throw new Error("BITMAP command without its five numbers");
      }
      const line = ascii(bytes, at, comma);
      const [x, y, widthBytes, height, mode] = line.slice(7).split(",").map(Number);
      if (![x, y, widthBytes, height, mode].every(Number.isInteger)) throw new Error(`malformed ${line}`);
      const start = comma + 1;
      const end = start + widthBytes * height;
      if (end > bytes.length) throw new Error(`BITMAP needs ${widthBytes * height} bytes, the job has ${bytes.length - start}`);
      bitmap = { x, y, width: widthBytes * 8, height, mode, data: bytes.slice(start, end) };
      commands.push(`${line} …${widthBytes * height} bytes`);
      at = end;
      if (bytes[at] === CRLF[0] && bytes[at + 1] === CRLF[1]) at += 2;
      continue;
    }
    const end = lineEnd(bytes, at);
    const stop = end < 0 ? bytes.length : end;
    const text = ascii(bytes, at, stop);
    if (text) commands.push(text);
    at = end < 0 ? bytes.length : end + 2;
  }
  const number = (name) => {
    const found = commands.find((c) => c.startsWith(`${name} `));
    return found === undefined ? null : parseInt(found.slice(name.length + 1), 10);
  };
  return { commands, bitmap, copies: number("PRINT"), density: number("DENSITY") };
}

// How many dots of a mode-0 bitmap are ink (bit 0 = black).
export function inkDots(bitmap) {
  let ink = 0;
  for (const byte of bitmap.data) for (let bit = 0; bit < 8; bit++) if (!(byte & (0x80 >> bit))) ink++;
  return ink;
}
