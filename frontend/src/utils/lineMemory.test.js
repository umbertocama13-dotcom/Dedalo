import { afterEach, describe, expect, it, vi } from "vitest";

import { rememberLineId, rememberedLineId } from "./lineMemory.js";

describe("line of the workstation", () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("is remembered until it is changed or forgotten", () => {
    expect(rememberedLineId()).toBeNull();

    rememberLineId(3);
    expect(rememberedLineId()).toBe(3);

    rememberLineId(null);
    expect(rememberedLineId()).toBeNull();
  });

  it("ignores a stored value that is not a line id", () => {
    localStorage.setItem("dedalo_line_id", "abc");

    expect(rememberedLineId()).toBeNull();
  });

  it("works without storage, asking the line again", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });

    expect(() => rememberLineId(2)).not.toThrow();
    expect(rememberedLineId()).toBeNull();
  });
});
