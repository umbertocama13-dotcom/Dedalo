import { useState } from "react";

const MAX_CODE_LENGTH = 50;
const MAX_NAME_LENGTH = 150;

/**
 * Models (the common name, e.g. "Motore 4500") and their variants (unique code, e.g. M-4500),
 * with the lines each variant is processed on. The code of a variant never changes.
 *
 * @param {{
 *   registry: object,
 *   onSaveModel: (model: object, values: object) => Promise<boolean>,
 *   onSaveVariant: (variant: object, values: object) => Promise<boolean>,
 * }} props
 */
export default function RegistryModels({ registry, onSaveModel, onSaveVariant }) {
  // null = no form; { kind: "model" | "variant", item, modelId? }.
  const [editing, setEditing] = useState(null);
  const models = [...registry.models].sort((a, b) => a.name.localeCompare(b.name));

  async function save(call) {
    if (await call()) {
      setEditing(null);
    }
  }

  return (
    <section className="card">
      <div className="section-header">
        <h2>Modelli e varianti</h2>
        <button type="button" onClick={() => setEditing({ kind: "model", item: {} })}>
          Nuovo modello
        </button>
      </div>
      {editing?.kind === "model" && !editing.item.id && (
        <ModelForm initial={{}} onCancel={() => setEditing(null)} onSubmit={(values) => save(() => onSaveModel({}, values))} />
      )}
      {models.length === 0 && <p className="hint">Nessun modello.</p>}
      <ul className="asset-tree">
        {models.map((model) => (
          <li key={model.id}>
            <div className="tree-row">
              <strong>{model.name}</strong>
              {!model.is_active && <span className="badge draft">disattivato</span>}
              <button type="button" className="secondary" onClick={() => setEditing({ kind: "model", item: model })}>
                Modifica
              </button>
              <button
                type="button"
                className="secondary"
                disabled={!model.is_active}
                onClick={() => setEditing({ kind: "variant", item: {}, modelId: model.id })}
              >
                Nuova variante
              </button>
            </div>
            {editing?.kind === "model" && editing.item.id === model.id && (
              <ModelForm initial={model} onCancel={() => setEditing(null)} onSubmit={(values) => save(() => onSaveModel(model, values))} />
            )}
            {editing?.kind === "variant" && !editing.item.id && editing.modelId === model.id && (
              <VariantForm
                registry={registry}
                initial={{ model_id: model.id, line_ids: [] }}
                onCancel={() => setEditing(null)}
                onSubmit={(values) => save(() => onSaveVariant({}, values))}
              />
            )}
            <ul>
              {registry.variants
                .filter((variant) => variant.model_id === model.id)
                .map((variant) => (
                  <li key={variant.id}>
                    <div className="tree-row">
                      <span>
                        {variant.code}{" "}
                        <span className="hint">
                          linee:{" "}
                          {registry.lines
                            .filter((line) => variant.line_ids.includes(line.id))
                            .map((line) => line.code)
                            .join(", ") || "nessuna"}
                        </span>
                      </span>
                      {!variant.is_active && <span className="badge draft">disattivata</span>}
                      <button type="button" className="secondary" onClick={() => setEditing({ kind: "variant", item: variant })}>
                        Modifica
                      </button>
                    </div>
                    {editing?.kind === "variant" && editing.item.id === variant.id && (
                      <VariantForm
                        registry={registry}
                        initial={variant}
                        onCancel={() => setEditing(null)}
                        onSubmit={(values) => save(() => onSaveVariant(variant, values))}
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

function ModelForm({ initial, onSubmit, onCancel }) {
  const [name, setName] = useState(initial.name ?? "");
  const [isActive, setIsActive] = useState(initial.is_active ?? true);

  return (
    <form
      className="kb-form"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit(initial.id ? { name, is_active: isActive } : { name });
      }}
    >
      <label>
        Nome del modello (comune a tutte le sue varianti)
        <input required maxLength={MAX_NAME_LENGTH} value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      {initial.id && (
        <label className="checkbox">
          <input type="checkbox" checked={isActive} onChange={(event) => setIsActive(event.target.checked)} />
          Attivo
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

function VariantForm({ registry, initial, onSubmit, onCancel }) {
  const isNew = !initial.id;
  const [code, setCode] = useState(initial.code ?? "");
  const [modelId, setModelId] = useState(initial.model_id);
  const [lineIds, setLineIds] = useState(initial.line_ids);
  const [isActive, setIsActive] = useState(initial.is_active ?? true);
  // Inactive lines stay visible only if the variant is already processed on them.
  const lines = registry.lines.filter((line) => line.is_active || lineIds.includes(line.id));

  function toggleLine(id) {
    setLineIds((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
  }

  return (
    <form
      className="kb-form"
      onSubmit={(event) => {
        event.preventDefault();
        const values = { model_id: modelId, line_ids: lineIds };
        onSubmit(isNew ? { ...values, code } : { ...values, is_active: isActive });
      }}
    >
      {isNew ? (
        <label>
          Codice della variante (unico, es. M-4500)
          <input required maxLength={MAX_CODE_LENGTH} value={code} onChange={(event) => setCode(event.target.value)} />
        </label>
      ) : (
        <label>
          Modello
          <select value={modelId} onChange={(event) => setModelId(Number(event.target.value))}>
            {registry.models.map((model) => (
              <option key={model.id} value={model.id}>
                {model.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <fieldset className="flags">
        <legend>Linee su cui passa</legend>
        {lines.map((line) => (
          <label key={line.id} className="checkbox">
            <input type="checkbox" checked={lineIds.includes(line.id)} onChange={() => toggleLine(line.id)} />
            {line.code} · {line.name}
          </label>
        ))}
      </fieldset>
      {!isNew && (
        <label className="checkbox">
          <input type="checkbox" checked={isActive} onChange={(event) => setIsActive(event.target.checked)} />
          Attiva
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
