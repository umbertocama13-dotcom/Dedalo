// Pure helpers on the registry returned by GET /registry: no API calls, no display.

/** "L01 · Linea Assemblaggio 1", "R10 · Robot di carico". */
export function codeLabel(item) {
  return `${item.code} · ${item.name}`;
}

/** Stations of a line, by position in the flow. */
export function stationsOfLine(registry, lineId, { activeOnly = false } = {}) {
  return registry.stations
    .filter((station) => station.line_id === lineId && (!activeOnly || station.is_active))
    .sort((a, b) => a.position - b.position || a.code.localeCompare(b.code));
}

/** Components of a station, by code. */
export function componentsOfStation(registry, stationId, { activeOnly = false } = {}) {
  return registry.components
    .filter((component) => component.station_id === stationId && (!activeOnly || component.is_active))
    .sort((a, b) => a.code.localeCompare(b.code));
}

/** Active variants of a model processed on one of the lines (every line when lineIds is null). */
export function variantsOfModel(registry, modelId, lineIds = null) {
  return registry.variants
    .filter(
      (variant) =>
        variant.model_id === modelId &&
        variant.is_active &&
        (lineIds === null || variant.line_ids.some((lineId) => lineIds.includes(lineId))),
    )
    .sort((a, b) => a.code.localeCompare(b.code));
}

/** Active models with at least one active variant processed on one of the lines (every line when null). */
export function modelsOnLines(registry, lineIds = null) {
  return registry.models
    .filter((model) => model.is_active && variantsOfModel(registry, model.id, lineIds).length > 0)
    .sort((a, b) => a.name.localeCompare(b.name));
}

/**
 * Where a problem applies, in words: "tutte le linee" or "L01 (R20), L02"; "tutti i modelli"
 * or "Motore 4500, Motore 4600 M-4600". Elements deleted from the registry are skipped.
 */
export function flagSummary(registry, problem) {
  const byId = (items) => Object.fromEntries(items.map((item) => [item.id, item]));
  const lines = byId(registry.lines);
  const components = byId(registry.components);
  const models = byId(registry.models);
  const variants = byId(registry.variants);

  const lineTexts = problem.line_ids
    .filter((id) => lines[id])
    .map((id) => {
      const codes = problem.component_ids.filter((componentId) => components[componentId]?.line_id === id).map((componentId) => components[componentId].code);
      return codes.length > 0 ? `${lines[id].code} (${codes.join(", ")})` : lines[id].code;
    });
  const modelTexts = [
    ...problem.model_ids.filter((id) => models[id]).map((id) => models[id].name),
    ...problem.variant_ids.filter((id) => variants[id]).map((id) => `${models[variants[id].model_id]?.name ?? ""} ${variants[id].code}`.trim()),
  ];
  return {
    lines: lineTexts.length > 0 ? lineTexts.join(", ") : "tutte le linee",
    models: modelTexts.length > 0 ? modelTexts.join(", ") : "tutti i modelli",
  };
}
