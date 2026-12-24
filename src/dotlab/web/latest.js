// Runs a slow job for the newest request only: while one run is under way, any number of further requests become one more
// run after it. No DOM: tested with Node (web/test/).
//   const refresh = latestOnly(run, settled);   await refresh();   refresh.busy() -> bool
// `settled(error)` is called once the last run is over, with what it threw or null. A run that fails doesn't take the
// request waiting behind it down with it: that one may well be the fix.

export function latestOnly(run, settled = () => {}) {
  let running = false;
  let again = false;
  async function request() {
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
      settled(error);
    } finally {
      running = false;
    }
  }
  request.busy = () => running;
  return request;
}
