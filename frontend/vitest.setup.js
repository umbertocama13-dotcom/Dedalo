// Runs before every test file (see "setupFiles" in vite.config.js).
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// jsdom does not lay out pages, so it has no scrollIntoView (the chat scrolls to the last message).
if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {};
}

afterEach(() => {
  // Testing Library unmounts automatically only when Vitest globals are on; here they are off.
  cleanup();
  // Each test starts logged out and with the real fetch: no state leaks between tests.
  sessionStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
