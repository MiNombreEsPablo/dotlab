// Runs a slow job for the newest request only: while one run is under way, any number of further requests become one more
// run after it. No DOM: tested with Node (web/test/).
//   const refresh = latestOnly(run, settled);   await refresh();   refresh.busy() -> bool
// `settled(error)` is called once the last run is over, with what it threw or null. A run that fails doesn't take the
// request waiting behind it down with it: that one may well be the fix. It is also given what `note()` said at the newest
// request, to tell what was there before it from what came while it ran.

export function latestOnly(run, settled = () => {}, note = () => {}) {
  let running = false;
  let again = false;
  let noted;
  async function request() {
    noted = note();
    if (running) {
      again = true;
      return;
    }
    running = true;
    let error = null;
    try {
      do {
        again = false;
        error = null;
        try {
          await run();
        } catch (e) {
          error = e;
        }
      } while (again);
      settled(error, noted);
    } finally {
      running = false;
    }
  }
  request.busy = () => running;
  return request;
}
