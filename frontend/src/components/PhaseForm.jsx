import { useState } from "react";

const MAX_NAME_LENGTH = 100;

/**
 * Create or edit form of a cycle phase. It only collects input: the caller saves.
 *
 * @param {{ familyName: string, initial?: object, saving: boolean, error: string | null, onSubmit: (phase: object) => void, onCancel: () => void }} props
 */
export default function PhaseForm({ familyName, initial = {}, saving, error, onSubmit, onCancel }) {
  const [phaseNumber, setPhaseNumber] = useState(initial.phase_number ?? "");
  const [phaseName, setPhaseName] = useState(initial.phase_name ?? "");

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit({ phase_number: Number(phaseNumber), phase_name: phaseName });
  }

  return (
    <form className="kb-form" onSubmit={handleSubmit}>
      <h3>{initial.id ? `Modifica fase di «${familyName}»` : `Nuova fase di «${familyName}»`}</h3>
      <label>
        Numero (ordine nel ciclo)
        <input type="number" required min={0} max={65535} value={phaseNumber} onChange={(event) => setPhaseNumber(event.target.value)} />
      </label>
      <label>
        Nome
        <input required maxLength={MAX_NAME_LENGTH} value={phaseName} onChange={(event) => setPhaseName(event.target.value)} />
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
