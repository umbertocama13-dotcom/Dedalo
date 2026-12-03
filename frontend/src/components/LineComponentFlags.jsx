import { codeLabel, componentsOfStation, stationsOfLine } from "../utils/registry.js";

/**
 * Flags of a problem on lines and components. No line flagged = every line; a flagged line
 * without flagged components = the whole line, future components included. Components are
 * offered only under a flagged line, grouped by station, with a shortcut for a whole station.
 * Elements deactivated after being flagged stay visible, so the flag can be removed.
 *
 * @param {{
 *   registry: object,
 *   lineIds: number[],
 *   componentIds: number[],
 *   onChange: (flags: { lineIds: number[], componentIds: number[] }) => void,
 * }} props
 */
export default function LineComponentFlags({ registry, lineIds, componentIds, onChange }) {
  const lines = registry.lines.filter((line) => line.is_active || lineIds.includes(line.id));

  function toggleLine(lineId) {
    if (lineIds.includes(lineId)) {
      // Removing the line removes its components: they cannot be flagged without it.
      const ofLine = new Set(registry.components.filter((component) => component.line_id === lineId).map((component) => component.id));
      onChange({ lineIds: lineIds.filter((id) => id !== lineId), componentIds: componentIds.filter((id) => !ofLine.has(id)) });
    } else {
      onChange({ lineIds: [...lineIds, lineId], componentIds });
    }
  }

  function toggleComponent(componentId) {
    const next = componentIds.includes(componentId) ? componentIds.filter((id) => id !== componentId) : [...componentIds, componentId];
    onChange({ lineIds, componentIds: next });
  }

  function flagStation(components) {
    onChange({ lineIds, componentIds: [...new Set([...componentIds, ...components.map((component) => component.id)])] });
  }

  return (
    <fieldset className="flags">
      <legend>Linee e componenti</legend>
      <p className="hint">
        Nessuna linea spuntata: il problema vale per tutte le linee. Linea senza componenti spuntati: vale per tutta la linea,
        anche per i componenti aggiunti in futuro.
      </p>
      <ul className="flag-tree">
        {lines.map((line) => (
          <li key={line.id}>
            <label className="checkbox">
              <input type="checkbox" checked={lineIds.includes(line.id)} onChange={() => toggleLine(line.id)} />
              {codeLabel(line)}
            </label>
            {lineIds.includes(line.id) && (
              <ul>
                {stationsOfLine(registry, line.id).map((station) => {
                  const components = componentsOfStation(registry, station.id).filter(
                    (component) => component.is_active || componentIds.includes(component.id),
                  );
                  if (components.length === 0) {
                    return null;
                  }
                  return (
                    <li key={station.id}>
                      <span className="station-label">{codeLabel(station)}</span>{" "}
                      <button type="button" className="link-button" onClick={() => flagStation(components)}>
                        spunta tutta la stazione
                      </button>
                      <ul>
                        {components.map((component) => (
                          <li key={component.id}>
                            <label className="checkbox">
                              <input
                                type="checkbox"
                                checked={componentIds.includes(component.id)}
                                onChange={() => toggleComponent(component.id)}
                              />
                              {codeLabel(component)}
                            </label>
                          </li>
                        ))}
                      </ul>
                    </li>
                  );
                })}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </fieldset>
  );
}
