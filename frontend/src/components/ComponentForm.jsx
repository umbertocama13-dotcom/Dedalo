import { useState } from "react";

import { assetLabel } from "../utils/assetTree.js";

// Same limits as the backend (ComponentIn).
const MAX_CODE_LENGTH = 50;
const MAX_NAME_LENGTH = 150;

/**
 * Create or edit form of a component: of one machine, or generic (no machine).
 * It only collects input: the caller saves.
 *
 * @param {{
 *   machines: Array<object>,
 *   initial?: object,
 *   saving: boolean,
 *   error: string | null,
 *   onSubmit: (component: object) => void,
 *   onCancel: () => void,
 *   embedded?: boolean,
 * }} props
 */
export default function ComponentForm({ machines, initial = {}, saving, error, onSubmit, onCancel, embedded = false }) {
  const [values, setValues] = useState({
    asset_id: initial.asset_id ?? null,
    code: initial.code ?? "",
    name: initial.name ?? "",
    is_active: initial.is_active ?? true,
  });
  const editing = initial.id !== undefined;

  const complete = values.code.trim() !== "" && values.name.trim() !== "";

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit(values);
  }

  // Forms cannot be nested in HTML: inside the diagnostic form this renders a plain block,
  // and the button checks the required fields itself instead of the browser.
  const Root = embedded ? "div" : "form";
  return (
    <Root className="kb-form asset-form" onSubmit={embedded ? undefined : handleSubmit}>
      <h4>{editing ? `Modifica componente ${initial.code}` : "Nuovo componente"}</h4>
      <label>
        Macchina
        <select
          value={values.asset_id ?? ""}
          onChange={(event) =>
            setValues({ ...values, asset_id: event.target.value === "" ? null : Number(event.target.value) })
          }
        >
          <option value="">Nessuna: componente generico, valido per più macchine</option>
          {machines.map((machine) => (
            <option key={machine.id} value={machine.id}>
              {assetLabel(machine)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Codice
        <input
          required
          maxLength={MAX_CODE_LENGTH}
          value={values.code}
          onChange={(event) => setValues({ ...values, code: event.target.value })}
        />
      </label>
      <label>
        Nome
        <input
          required
          maxLength={MAX_NAME_LENGTH}
          value={values.name}
          onChange={(event) => setValues({ ...values, name: event.target.value })}
        />
      </label>
      {editing && (
        <label className="checkbox">
          <input
            type="checkbox"
            checked={values.is_active}
            onChange={(event) => setValues({ ...values, is_active: event.target.checked })}
          />
          Attivo (se disattivato non si possono più collegarvi diagnosi)
        </label>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        {embedded ? (
          <button type="button" disabled={saving || !complete} onClick={() => onSubmit(values)}>
            {saving ? "Salvataggio..." : "Crea"}
          </button>
        ) : (
          <button type="submit" disabled={saving}>
            {saving ? "Salvataggio..." : "Salva"}
          </button>
        )}
        <button type="button" className="secondary" onClick={onCancel} disabled={saving}>
          Annulla
        </button>
      </div>
    </Root>
  );
}
