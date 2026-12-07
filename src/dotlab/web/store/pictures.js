// Store seam, browser adapter for the remembered label's pictures: their bytes in IndexedDB (localStorage holds only
// text, a few MB in all). Keyed by the picture's path in the engine. Like the label store it can be unavailable (private
// windows, blocked site data), so every call is guarded: the page then works as before, without the pictures.
//   createPictureStore() -> { get(path) -> {bytes: Uint8Array, name} | null, put(path, bytes, name), has(path) -> bool,
//                             keepOnly(paths) }

const DB = "dotlab";
const TABLE = "pictures";

function open() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(TABLE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export function createPictureStore() {
  let db = null;
  const table = async (mode) => {
    db = db || (await open());
    return db.transaction(TABLE, mode).objectStore(TABLE);
  };
  const ask = (request) => new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  const guarded = (run, fallback) => async (...args) => {
    try {
      return await run(...args);
    } catch (_) {
      return fallback;
    }
  };
  return {
    get: guarded(async (path) => {
      const found = await ask((await table("readonly")).get(path));
      return found && found.bytes instanceof Uint8Array ? found : null;
    }, null),
    has: guarded(async (path) => (await ask((await table("readonly")).count(path))) > 0, false),
    put: guarded(async (path, bytes, name) => { await ask((await table("readwrite")).put({ bytes, name }, path)); }),
    keepOnly: guarded(async (paths) => { // the pictures the remembered label no longer uses are dropped
      const store = await table("readwrite");
      for (const key of await ask(store.getAllKeys())) if (!paths.includes(key)) store.delete(key);
    }),
  };
}
