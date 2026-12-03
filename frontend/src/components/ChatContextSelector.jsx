import { codeLabel, componentsOfStation, modelsOnLines, stationsOfLine, variantsOfModel } from "../utils/registry.js";

// <select> values are always strings: convert back to numeric ids (or null for "not selected").
function toId(value) {
  return value === "" ? null : Number(value);
}

/**
 * Context of the chat: the line of the workstation (required), then component, model and
 * variant, all optional ("any"). Only what belongs to the chosen line is offered: components
 * of its stations (grouped by station) and models processed on it.
 *
 * @param {{
 *   registry: { lines: Array<object>, stations: Array<object>, components: Array<object>, models: Array<object>, variants: Array<object> },
 *   lineId: number | null,
 *   componentId: number | null,
 *   modelId: number | null,
 *   variantId: number | null,
 *   onLineChange: (id: number | null) => void,
 *   onComponentChange: (id: number | null) => void,
 *   onModelChange: (id: number | null) => void,
 *   onVariantChange: (id: number | null) => void,
 * }} props
 */
export default function ChatContextSelector({
  registry,
  lineId,
  componentId,
  modelId,
  variantId,
  onLineChange,
  onComponentChange,
  onModelChange,
  onVariantChange,
}) {
  const lines = registry.lines.filter((line) => line.is_active);
  const stations = lineId === null ? [] : stationsOfLine(registry, lineId, { activeOnly: true });
  const models = lineId === null ? [] : modelsOnLines(registry, [lineId]);
  const variants = modelId === null ? [] : variantsOfModel(registry, modelId, [lineId]);

  return (
    <div className="context-selector">
      <label>
        Linea
        <select value={lineId ?? ""} onChange={(event) => onLineChange(toId(event.target.value))}>
          <option value="">Seleziona la linea...</option>
          {lines.map((line) => (
            <option key={line.id} value={line.id}>
              {codeLabel(line)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Componente
        <select value={componentId ?? ""} disabled={lineId === null} onChange={(event) => onComponentChange(toId(event.target.value))}>
          <option value="">Tutti (non so)</option>
          {stations.map((station) => (
            <optgroup key={station.id} label={codeLabel(station)}>
              {componentsOfStation(registry, station.id, { activeOnly: true }).map((component) => (
                <option key={component.id} value={component.id}>
                  {codeLabel(component)}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
      <label>
        Modello
        <select value={modelId ?? ""} disabled={lineId === null} onChange={(event) => onModelChange(toId(event.target.value))}>
          <option value="">Tutti</option>
          {models.map((model) => (
            <option key={model.id} value={model.id}>
              {model.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Variante
        <select value={variantId ?? ""} disabled={modelId === null} onChange={(event) => onVariantChange(toId(event.target.value))}>
          <option value="">Tutte</option>
          {variants.map((variant) => (
            <option key={variant.id} value={variant.id}>
              {variant.code}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
