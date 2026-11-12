// Runs before every test file (see "setupFiles" in vite.config.js).
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  // Testing Library unmounts automatically only when Vitest globals are on; here they are off.
  cleanup();
  // Each test starts logged out and with the real fetch: no state leaks between tests.
  sessionStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
