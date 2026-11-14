import { useState } from "react";

// Same limits as the backend (FamilyIn).
const MAX_NAME_LENGTH = 100;
const MAX_DESCRIPTION_LENGTH = 2000;

/**
 * Create or edit form of a product family. It only collects input: the caller saves.
 *
 * @param {{ initial?: object, saving: boolean, error: string | null, onSubmit: (family: object) => void, onCancel: () => void }} props
 */
export default function FamilyForm({ initial = {}, saving, error, onSubmit, onCancel }) {
  const [familyName, setFamilyName] = useState(initial.family_name ?? "");
  const [description, setDescription] = useState(initial.description ?? "");

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit({ family_name: familyName, description: description.trim() || null });
  }

  return (
    <form className="kb-form" onSubmit={handleSubmit}>
      <h3>{initial.id ? `Modifica famiglia «${initial.family_name}»` : "Nuova famiglia"}</h3>
      <label>
        Nome
        <input required maxLength={MAX_NAME_LENGTH} value={familyName} onChange={(event) => setFamilyName(event.target.value)} />
      </label>
      <label>
        Descrizione (facoltativa)
        <textarea rows={2} maxLength={MAX_DESCRIPTION_LENGTH} value={description} onChange={(event) => setDescription(event.target.value)} />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        <button type="submit" disabled={saving}>
          {saving ? "Salvataggio..." : "Salva"}
        </button>
        <button type="button" className="secondary" onClick={onCancel} disabled={saving}>
          Annulla
        </button>
      </div>
    </form>
  );
}
