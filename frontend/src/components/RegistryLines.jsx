import { useState } from "react";

import { codeLabel } from "../utils/registry.js";

const MAX_CODE_LENGTH = 50;
const MAX_NAME_LENGTH = 150;

/**
 * Production lines: list, creation and changes (code, name, active). The line code can change
 * only from here, never from the CSV. Choosing a line shows its stations and components.
 *
 * @param {{
 *   lines: Array<object>,
 *   selectedLineId: number | null,
 *   onSelect: (id: number) => void,
 *   onSave: (line: object, values: object) => Promise<boolean>,
 * }} props
 */
export default function RegistryLines({ lines, selectedLineId, onSelect, onSave }) {
  // null = no form; {} = new line; a line = editing it.
  const [editing, setEditing] = useState(null);

  return (
    <section className="card">
      <div className="section-header">
        <h2>Linee</h2>
        <button type="button" onClick={() => setEditing({})}>
          Nuova linea
        </button>
      </div>
      {editing && (
        <LineForm
          key={editing.id ?? "new"}
          initial={editing}
          onCancel={() => setEditing(null)}
          onSubmit={async (values) => {
            if (await onSave(editing, values)) {
              setEditing(null);
            }
          }}
        />
      )}
      {lines.length === 0 ? (
        <p className="hint">Nessuna linea: creane una, oppure carica l'anagrafica da CSV.</p>
      ) : (
        <ul className="registry-list">
          {lines.map((line) => (
            <li key={line.id} className={line.id === selectedLineId ? "selected" : undefined}>
              <button type="button" className="link-button" onClick={() => onSelect(line.id)}>
                {codeLabel(line)}
              </button>
              {!line.is_active && <span className="badge draft">disattivata</span>}
              <button type="button" className="secondary" onClick={() => setEditing(line)}>
                Modifica
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function LineForm({ initial, onSubmit, onCancel }) {
  const [code, setCode] = useState(initial.code ?? "");
  const [name, setName] = useState(initial.name ?? "");
  const [isActive, setIsActive] = useState(initial.is_active ?? true);

  return (
    <form
      className="kb-form"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit(initial.id ? { code, name, is_active: isActive } : { code, name });
      }}
    >
      <h3>{initial.id ? `Modifica linea ${initial.code}` : "Nuova linea"}</h3>
      <label>
        Codice (unico)
        <input required maxLength={MAX_CODE_LENGTH} value={code} onChange={(event) => setCode(event.target.value)} />
      </label>
      <label>
        Nome
        <input required maxLength={MAX_NAME_LENGTH} value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      {initial.id && (
        <label className="checkbox">
          <input type="checkbox" checked={isActive} onChange={(event) => setIsActive(event.target.checked)} />
          Attiva (una linea disattivata non compare più in chat)
        </label>
      )}
      <div className="form-actions">
        <button type="submit">Salva</button>
        <button type="button" className="secondary" onClick={onCancel}>
          Annulla
        </button>
      </div>
    </form>
  );
}
