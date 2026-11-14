import { useState } from "react";

import { assetLabel } from "../utils/assetTree.js";

// Same limits as the backend (AssetIn).
const MAX_CODE_LENGTH = 50;
const MAX_NAME_LENGTH = 150;

const TITLES = { station: "stazione", machine: "macchina" };

/**
 * Create or edit form of a station or a machine. A station always goes under the line,
 * a machine under one of the given stations. It only collects input: the caller saves.
 *
 * @param {{
 *   assetType: "station" | "machine",
 *   parents: Array<object>,
 *   initial?: object,
 *   saving: boolean,
 *   error: string | null,
 *   onSubmit: (asset: object) => void,
 *   onCancel: () => void,
 *   embedded?: boolean,
 * }} props
 */
export default function AssetForm({ assetType, parents, initial = {}, saving, error, onSubmit, onCancel, embedded = false }) {
  const [values, setValues] = useState({
    parent_id: initial.parent_id ?? (parents.length === 1 ? parents[0].id : null),
    code: initial.code ?? "",
    name: initial.name ?? "",
    is_active: initial.is_active ?? true,
  });
  const editing = initial.id !== undefined;

  const complete = values.code.trim() !== "" && values.name.trim() !== "" && values.parent_id !== null;

  function submit() {
    onSubmit(editing ? values : { ...values, asset_type: assetType });
  }

  function handleSubmit(event) {
    event.preventDefault();
    submit();
  }

  // Forms cannot be nested in HTML: inside the diagnostic form this renders a plain block,
  // and the button checks the required fields itself instead of the browser.
  const Root = embedded ? "div" : "form";
  return (
    <Root className="kb-form asset-form" onSubmit={embedded ? undefined : handleSubmit}>
      <h4>{editing ? `Modifica ${TITLES[assetType]} ${initial.code}` : `Nuova ${TITLES[assetType]}`}</h4>
      {assetType === "machine" && (
        <label>
          Stazione
          <select
            required
            value={values.parent_id ?? ""}
            onChange={(event) => setValues({ ...values, parent_id: Number(event.target.value) })}
          >
            <option value="">Seleziona...</option>
            {parents.map((parent) => (
              <option key={parent.id} value={parent.id}>
                {assetLabel(parent)}
              </option>
            ))}
          </select>
        </label>
      )}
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
          Attiva (se disattivata non compare più nelle scelte, ma lo storico resta)
        </label>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        {embedded ? (
          <button type="button" disabled={saving || !complete} onClick={() => submit()}>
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
