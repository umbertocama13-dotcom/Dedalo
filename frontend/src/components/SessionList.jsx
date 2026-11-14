const STATUS_LABELS = { no_match: "Nessun dato", hypotheses: "Ipotesi" };
const OUTCOME_LABELS = { open: "Aperta", resolved: "Risolto", not_resolved: "Non risolto", escalated: "Esperto chiamato" };

function contextLabel(session) {
  const machine = session.machine_code ? `${session.station_code ?? "?"} / ${session.machine_code}` : "macchina non indicata";
  const family = session.family_name ?? "tutte le famiglie";
  return `${machine} · ${family}`;
}

/**
 * Logged searches with the two ways an expert closes them: write a diagnosis from the
 * search, or discard it. Both delete the search after adding it to the usage counters.
 *
 * @param {{ sessions: Array<object>, onCreateDiagnostic: (session: object) => void, onDiscard: (session: object) => void }} props
 */
export default function SessionList({ sessions, onCreateDiagnostic, onDiscard }) {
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
          {session.outcome_note && <p className="hint">Nota dell'operatore: {session.outcome_note}</p>}
          <div className="form-actions">
            <button type="button" onClick={() => onCreateDiagnostic(session)}>
              Crea diagnosi da questa ricerca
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
