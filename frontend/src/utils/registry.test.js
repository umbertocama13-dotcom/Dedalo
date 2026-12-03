import { describe, expect, it } from "vitest";

import { componentsOfStation, flagSummary, modelsOnLines, stationsOfLine, variantsOfModel } from "./registry.js";

const REGISTRY = {
  stations: [
    { id: 2, line_id: 1, code: "ST02", position: 20, is_active: true },
    { id: 1, line_id: 1, code: "ST01", position: 10, is_active: true },
    { id: 3, line_id: 1, code: "ST09", position: 90, is_active: false },
    { id: 4, line_id: 2, code: "ST01", position: 10, is_active: true },
  ],
  components: [
    { id: 11, station_id: 1, code: "R20", is_active: true },
    { id: 10, station_id: 1, code: "R10", is_active: false },
  ],
  models: [
    { id: 100, name: "Motore 4500", is_active: true },
    { id: 200, name: "Albero A20", is_active: true },
    { id: 300, name: "Vecchio", is_active: false },
  ],
  variants: [
    { id: 101, model_id: 100, code: "M-4501", line_ids: [1, 3], is_active: true },
    { id: 102, model_id: 100, code: "M-4500", line_ids: [1], is_active: true },
    { id: 103, model_id: 100, code: "M-4599", line_ids: [1], is_active: false },
    { id: 201, model_id: 200, code: "A20-01", line_ids: [2], is_active: true },
    { id: 301, model_id: 300, code: "V-1", line_ids: [1], is_active: true },
  ],
};

describe("registry helpers", () => {
  it("orders the stations of a line by position and can skip inactive ones", () => {
    expect(stationsOfLine(REGISTRY, 1).map((station) => station.code)).toEqual(["ST01", "ST02", "ST09"]);
    expect(stationsOfLine(REGISTRY, 1, { activeOnly: true }).map((station) => station.code)).toEqual(["ST01", "ST02"]);
  });

  it("lists the components of a station by code", () => {
    expect(componentsOfStation(REGISTRY, 1).map((component) => component.code)).toEqual(["R10", "R20"]);
    expect(componentsOfStation(REGISTRY, 1, { activeOnly: true }).map((component) => component.code)).toEqual(["R20"]);
  });

  it("keeps only the active variants processed on the given lines", () => {
    expect(variantsOfModel(REGISTRY, 100, [3]).map((variant) => variant.code)).toEqual(["M-4501"]);
    expect(variantsOfModel(REGISTRY, 100).map((variant) => variant.code)).toEqual(["M-4500", "M-4501"]);
  });

  it("offers only the active models processed on the given lines", () => {
    expect(modelsOnLines(REGISTRY, [2]).map((model) => model.name)).toEqual(["Albero A20"]);
    expect(modelsOnLines(REGISTRY, [1]).map((model) => model.name)).toEqual(["Motore 4500"]);
    expect(modelsOnLines(REGISTRY).map((model) => model.name)).toEqual(["Albero A20", "Motore 4500"]);
  });
});

describe("flagSummary", () => {
  const registry = {
    ...REGISTRY,
    lines: [
      { id: 1, code: "L01" },
      { id: 2, code: "L02" },
    ],
    components: [{ id: 11, line_id: 1, code: "R20" }],
  };

  it("says 'all' when nothing is flagged", () => {
    expect(flagSummary(registry, { line_ids: [], component_ids: [], model_ids: [], variant_ids: [] })).toEqual({
      lines: "tutte le linee",
      models: "tutti i modelli",
    });
  });

  it("lists lines with their flagged components, models and variants", () => {
    const problem = { line_ids: [1, 2], component_ids: [11], model_ids: [200], variant_ids: [101] };

    expect(flagSummary(registry, problem)).toEqual({ lines: "L01 (R20), L02", models: "Albero A20, Motore 4500 M-4501" });
  });
});
