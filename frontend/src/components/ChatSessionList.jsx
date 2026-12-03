const STATUS_LABELS = { no_match: "Nessun dato", hypotheses: "Problemi trovati" };
const OUTCOME_LABELS = { open: "Aperta", resolved: "Risolto", not_resolved: "Non risolto", escalated: "Esperto chiamato" };

function contextLabel(session) {
  const parts = [session.line_code, session.component_code ?? "componente non indicato"];
  if (session.model_name) {
    parts.push(`${session.model_name}${session.variant_code ? ` ${session.variant_code}` : ""}`);
  }
  return parts.join(" · ");
}

/**
 * Logged searches with the two ways an expert closes them: write a problem from the search,
 * or discard it. Both delete the search after adding it to the usage counters.
 *
 * @param {{ sessions: Array<object>, onCreateProblem: (session: object) => void, onDiscard: (session: object) => void }} props
 */
export default function ChatSessionList({ sessions, onCreateProblem, onDiscard }) {
  if (sessions.length === 0) {
    return <p className="hint">Nessuna ricerca registrata con questi filtri.</p>;
  }

  return (
    <ul className="session-list">
      {sessions.map((session) => (
        <li key={session.conversation_id} className="card">
          <div className="session-header">
            <span>
              {new Date(session.started_at).toLocaleString("it-IT")} · {session.username ?? "utente non registrato"} ·{" "}
              {contextLabel(session)}
            </span>
            <span className="badge">{STATUS_LABELS[session.last_status] ?? session.last_status}</span>
            {session.last_confidence === "low" && <span className="badge draft">incerta</span>}
            <span className="badge">{OUTCOME_LABELS[session.outcome] ?? session.outcome}</span>
          </div>
          <ol className="session-turns">
            {session.turns.map((turn) => (
              <li key={turn.turn_index}>«{turn.operator_text}»</li>
            ))}
          </ol>
          {session.resolved_problem_id && (
            <p className="hint">
              Risolto con il problema {session.resolved_problem_id}
              {session.resolved_cause_position && `, causa ${session.resolved_cause_position}`}
              {session.resolved_solution_position && `, soluzione ${session.resolved_solution_position}`}.
            </p>
          )}
          {session.outcome_note && <p className="hint">Nota dell'operatore: {session.outcome_note}</p>}
          <div className="form-actions">
            <button type="button" onClick={() => onCreateProblem(session)}>
              Crea problema da questa ricerca
            </button>
            <button type="button" className="secondary" onClick={() => onDiscard(session)}>
              Scarta
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
