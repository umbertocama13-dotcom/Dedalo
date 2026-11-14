import { useState } from "react";

const MAX_NOTE_LENGTH = 1000;
const OUTCOME_LABELS = {
  resolved: "Risolto",
  not_resolved: "Non risolto",
  escalated: "Esperto chiamato",
};

/**
 * "How did it end?" under the conversation: three choices and an optional note, a few
 * seconds of work. Saving again overwrites the previous outcome.
 *
 * @param {{
 *   hypotheses: Array<{ diagnostic_id: number, affected_component: string, symptom_description: string }>,
 *   saved: string | null,
 *   saving: boolean,
 *   error: string | null,
 *   onSave: (outcome: { outcome: string, resolved_diagnostic_id?: number | null, note?: string | null }) => void,
 * }} props
 */
export default function OutcomePanel({ hypotheses, saved, saving, error, onSave }) {
  const [diagnosticId, setDiagnosticId] = useState(hypotheses[0]?.diagnostic_id ?? null);
  const [note, setNote] = useState("");
  const cleanNote = note.trim() || null;

  return (
    <div className="outcome-panel">
      <strong>Com'è andata?</strong>
      {hypotheses.length > 0 && (
        <label>
          Ipotesi che ha risolto
          <select value={diagnosticId ?? ""} onChange={(event) => setDiagnosticId(Number(event.target.value))}>
            {hypotheses.map((hypothesis) => (
              <option key={hypothesis.diagnostic_id} value={hypothesis.diagnostic_id}>
                {hypothesis.affected_component} — {hypothesis.symptom_description}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Nota (facoltativa)
        <input maxLength={MAX_NOTE_LENGTH} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="form-actions">
        {hypotheses.length > 0 && (
          <button
            type="button"
            disabled={saving}
            onClick={() => onSave({ outcome: "resolved", resolved_diagnostic_id: diagnosticId, note: cleanNote })}
          >
            Risolto con questa ipotesi
          </button>
        )}
        <button type="button" className="secondary" disabled={saving} onClick={() => onSave({ outcome: "not_resolved", note: cleanNote })}>
          Non risolto
        </button>
        <button type="button" className="secondary" disabled={saving} onClick={() => onSave({ outcome: "escalated", note: cleanNote })}>
          Ho chiamato l'esperto
        </button>
      </div>
      {saved && (
        <p className="success" role="status">
          Esito registrato: {OUTCOME_LABELS[saved]}. Puoi cambiarlo.
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
