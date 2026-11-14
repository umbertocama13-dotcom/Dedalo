import { describe, expect, it } from "vitest";

import { assetLabel, assetsOfType, childrenOf } from "./assetTree.js";

const ASSETS = [
  { id: 2, parent_id: 1, asset_type: "line", code: "L1", name: "Linea 1", is_active: true },
  { id: 4, parent_id: 2, asset_type: "station", code: "ST20", name: "Saldatura", is_active: false },
  { id: 3, parent_id: 2, asset_type: "station", code: "ST10", name: "Assemblaggio", is_active: true },
  { id: 5, parent_id: 3, asset_type: "machine", code: "ROB-10", name: "Robot", is_active: true },
];

describe("assetTree", () => {
  it("filters by type, sorts by code and can hide inactive assets", () => {
    expect(assetsOfType(ASSETS, "station").map((a) => a.code)).toEqual(["ST10", "ST20"]);
    expect(assetsOfType(ASSETS, "station", { activeOnly: true }).map((a) => a.code)).toEqual(["ST10"]);
  });

  it("finds the children of an asset", () => {
    expect(childrenOf(ASSETS, 2).map((a) => a.id)).toEqual([3, 4]);
    expect(childrenOf(ASSETS, 3).map((a) => a.id)).toEqual([5]);
  });

  it("labels an item with code and name", () => {
    expect(assetLabel(ASSETS[0])).toBe("L1 · Linea 1");
  });
});
