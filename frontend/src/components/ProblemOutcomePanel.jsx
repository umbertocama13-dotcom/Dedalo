import { useState } from "react";

const MAX_NOTE_LENGTH = 1000;
const OUTCOME_LABELS = { resolved: "Risolto", not_resolved: "Non risolto", escalated: "Esperto chiamato" };

/**
 * "How did it end?" under the conversation. With "Risolto" the operator says which problem,
 * cause and solution worked: the resolved causes decide the order shown to the next operator.
 * Saving again overwrites the previous outcome.
 *
 * @param {{
 *   hypotheses: Array<{ problem_id: number, description: string, causes: Array<{ position: number, description: string, solutions: Array<{ position: number, description: string }> }> }>,
 *   saved: string | null,
 *   saving: boolean,
 *   error: string | null,
 *   onSave: (outcome: object) => void,
 * }} props
 */
export default function ProblemOutcomePanel({ hypotheses, saved, saving, error, onSave }) {
  const [problemId, setProblemId] = useState(hypotheses[0]?.problem_id ?? null);
  const problem = hypotheses.find((item) => item.problem_id === problemId) ?? null;
  const [causePosition, setCausePosition] = useState(problem?.causes[0]?.position ?? null);
  const cause = problem?.causes.find((item) => item.position === causePosition) ?? null;
  const [solutionPosition, setSolutionPosition] = useState(cause?.solutions[0]?.position ?? null);
  const [note, setNote] = useState("");
  const cleanNote = note.trim() || null;

  function chooseProblem(id) {
    const next = hypotheses.find((item) => item.problem_id === id);
    setProblemId(id);
    setCausePosition(next.causes[0]?.position ?? null);
    setSolutionPosition(next.causes[0]?.solutions[0]?.position ?? null);
  }

  function chooseCause(position) {
    setCausePosition(position);
    setSolutionPosition(problem.causes.find((item) => item.position === position)?.solutions[0]?.position ?? null);
  }

  return (
    <div className="outcome-panel">
      <strong>Com'è andata?</strong>
      {problem && (
        <>
          <label>
            Problema
            <select value={problemId} onChange={(event) => chooseProblem(Number(event.target.value))}>
              {hypotheses.map((item) => (
                <option key={item.problem_id} value={item.problem_id}>
                  {item.description}
                </option>
              ))}
            </select>
          </label>
          <label>
            Causa che ha risolto
            <select value={causePosition ?? ""} onChange={(event) => chooseCause(Number(event.target.value))}>
              {problem.causes.map((item) => (
                <option key={item.position} value={item.position}>
                  {item.position}. {item.description}
                </option>
              ))}
            </select>
          </label>
          <label>
            Soluzione applicata
            <select value={solutionPosition ?? ""} onChange={(event) => setSolutionPosition(Number(event.target.value))}>
              {(cause?.solutions ?? []).map((item) => (
                <option key={item.position} value={item.position}>
                  {item.description}
                </option>
              ))}
            </select>
          </label>
        </>
      )}
      <label>
        Nota (facoltativa)
        <input maxLength={MAX_NOTE_LENGTH} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="form-actions">
        {problem && (
          <button
            type="button"
            disabled={saving}
            onClick={() =>
              onSave({
                outcome: "resolved",
                resolved_problem_id: problemId,
                resolved_cause_position: causePosition,
                resolved_solution_position: solutionPosition,
                note: cleanNote,
              })
            }
          >
            Risolto così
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
