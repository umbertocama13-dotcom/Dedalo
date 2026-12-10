// The line of this workstation, remembered in the browser: the operator chooses it once and
// the chat keeps using it until it is changed.
//
// localStorage, not sessionStorage: the line belongs to the PC (the workstation stands on a
// line), so it must survive closing the tab. Reading or writing can throw (private window,
// blocked site data): then the line is simply asked again.

const KEY = "dedalo_line_id";

/** Returns the remembered line id, or null. */
export function rememberedLineId() {
  try {
    const value = Number(localStorage.getItem(KEY));
    return Number.isInteger(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

/** Remembers the line of this workstation; null forgets it. */
export function rememberLineId(lineId) {
  try {
    if (lineId === null) {
      localStorage.removeItem(KEY);
    } else {
      localStorage.setItem(KEY, String(lineId));
    }
  } catch {
    // Storage unavailable: the choice lasts until the page is reloaded.
  }
}
