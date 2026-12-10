import { useState } from "react";

import { codeLabel, componentsOfStation, stationsOfLine } from "../utils/registry.js";

const MAX_CODE_LENGTH = 50;
const MAX_NAME_LENGTH = 150;
const MAX_TYPE_LENGTH = 50;

/**
 * Stations and components of one line. A station cannot change after creation (only be
 * deactivated), and the code and station of a component never change: both are confirmed by
 * the expert before saving. Codes are unique within the line.
 *
 * @param {{
 *   registry: object,
 *   line: object,
 *   onCreateStation: (values: object) => Promise<boolean>,
 *   onSetStationActive: (station: object, isActive: boolean) => Promise<boolean>,
 *   onSaveComponent: (component: object, values: object) => Promise<boolean>,
 * }} props
 */
export default function RegistryTree({ registry, line, onCreateStation, onSetStationActive, onSaveComponent }) {
  // null = no form; "station" = new station; { stationId } = new component; a component = editing it.
  const [editing, setEditing] = useState(null);
  const stations = stationsOfLine(registry, line.id);
  // Types already used anywhere, offered as suggestions: the field stays free text.
  const types = [...new Set(registry.components.map((component) => component.component_type).filter(Boolean))].sort();

  async function save(call) {
    if (await call()) {
      setEditing(null);
    }
  }

  return (
    <section className="card">
      <div className="section-header">
        <h2>Stazioni e componenti di {codeLabel(line)}</h2>
        <button type="button" disabled={!line.is_active} onClick={() => setEditing("station")}>
          Nuova stazione
        </button>
      </div>
      <datalist id="component-types">
        {types.map((type) => (
          <option key={type} value={type} />
        ))}
      </datalist>

      {editing === "station" && (
        <StationForm
          line={line}
          onCancel={() => setEditing(null)}
          onSubmit={(values) => save(() => onCreateStation({ ...values, line_id: line.id }))}
        />
      )}
      {stations.length === 0 && <p className="hint">Nessuna stazione su questa linea.</p>}
      <ul className="asset-tree">
        {stations.map((station) => (
          <li key={station.id}>
            <div className="tree-row">
              <span>
                <strong>{codeLabel(station)}</strong> <span className="hint">ordine {station.position}</span>
              </span>
              {!station.is_active && <span className="badge draft">disattivata</span>}
              <button type="button" className="secondary" onClick={() => onSetStationActive(station, !station.is_active)}>
                {station.is_active ? "Disattiva" : "Riattiva"}
              </button>
              <button
                type="button"
                className="secondary"
                disabled={!station.is_active || !line.is_active}
                onClick={() => setEditing({ stationId: station.id })}
              >
                Nuovo componente
              </button>
            </div>
            {editing?.stationId === station.id && !editing.id && (
              <ComponentForm
                station={station}
                line={line}
                initial={{}}
                onCancel={() => setEditing(null)}
                onSubmit={(values) => save(() => onSaveComponent({}, { ...values, station_id: station.id }))}
              />
            )}
            <ul>
              {componentsOfStation(registry, station.id).map((component) => (
                <li key={component.id}>
                  <div className="tree-row">
                    <span>
                      {codeLabel(component)}
                      {component.component_type && <span className="badge">{component.component_type}</span>}
                      {component.manufacturer_model && <span className="hint"> {component.manufacturer_model}</span>}
                    </span>
                    {!component.is_active && <span className="badge draft">disattivato</span>}
                    <button type="button" className="secondary" onClick={() => setEditing(component)}>
                      Modifica
                    </button>
                  </div>
                  {editing?.id === component.id && (
                    <ComponentForm
                      station={station}
                      line={line}
                      initial={component}
                      onCancel={() => setEditing(null)}
                      onSubmit={(values) => save(() => onSaveComponent(component, values))}
                    />
                  )}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}

function StationForm({ line, onSubmit, onCancel }) {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [position, setPosition] = useState("");

  function handleSubmit(event) {
    event.preventDefault();
    const confirmed = window.confirm(
      `Creare la stazione ${code} «${name}» (ordine ${position}) sulla linea ${line.code}?\n\n` +
        "Dopo la creazione la stazione non si potrà più modificare: si potrà solo disattivare.",
    );
    if (confirmed) {
      onSubmit({ code, name, position: Number(position) });
    }
  }

  return (
    <form className="kb-form" onSubmit={handleSubmit}>
      <h3>Nuova stazione su {line.code}</h3>
      <label>
        Codice (unico nella linea, es. ST01)
        <input required maxLength={MAX_CODE_LENGTH} value={code} onChange={(event) => setCode(event.target.value)} />
      </label>
      <label>
        Nome
        <input required maxLength={MAX_NAME_LENGTH} value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <label>
        Ordine (posizione nel flusso, es. 10, 20, 30)
        <input required type="number" min={0} step={1} value={position} onChange={(event) => setPosition(event.target.value)} />
      </label>
      <div className="form-actions">
        <button type="submit">Crea stazione</button>
        <button type="button" className="secondary" onClick={onCancel}>
          Annulla
        </button>
      </div>
    </form>
  );
}

function ComponentForm({ station, line, initial, onSubmit, onCancel }) {
  const isNew = !initial.id;
  const [code, setCode] = useState(initial.code ?? "");
  const [name, setName] = useState(initial.name ?? "");
  const [type, setType] = useState(initial.component_type ?? "");
  const [maker, setMaker] = useState(initial.manufacturer_model ?? "");
  const [isActive, setIsActive] = useState(initial.is_active ?? true);

  function handleSubmit(event) {
    event.preventDefault();
    const texts = { name, component_type: type, manufacturer_model: maker };
    if (!isNew) {
      onSubmit({ ...texts, is_active: isActive });
      return;
    }
    const confirmed = window.confirm(
      `Creare il componente ${code} «${name}» nella stazione ${station.code} della linea ${line.code}?\n\n` +
        "Codice e stazione non si potranno più modificare.",
    );
    if (confirmed) {
      onSubmit({ ...texts, code });
    }
  }

  return (
    <form className="kb-form" onSubmit={handleSubmit}>
      <h3>{isNew ? `Nuovo componente in ${station.code}` : `Modifica componente ${initial.code}`}</h3>
      {isNew && (
        <label>
          Codice (unico nella linea, es. R10)
          <input required maxLength={MAX_CODE_LENGTH} value={code} onChange={(event) => setCode(event.target.value)} />
        </label>
      )}
      <label>
        Nome
        <input required maxLength={MAX_NAME_LENGTH} value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <label>
        Tipo (es. robot, tornio, pressa, avvitatore)
        <input list="component-types" maxLength={MAX_TYPE_LENGTH} value={type} onChange={(event) => setType(event.target.value)} />
      </label>
      <label>
        Costruttore e modello (es. Fanuc M-20iD)
        <input maxLength={MAX_NAME_LENGTH} value={maker} onChange={(event) => setMaker(event.target.value)} />
      </label>
      {!isNew && (
        <label className="checkbox">
          <input type="checkbox" checked={isActive} onChange={(event) => setIsActive(event.target.checked)} />
          Attivo
        </label>
      )}
      <div className="form-actions">
        <button type="submit">{isNew ? "Crea componente" : "Salva"}</button>
        <button type="button" className="secondary" onClick={onCancel}>
          Annulla
        </button>
      </div>
    </form>
  );
}
