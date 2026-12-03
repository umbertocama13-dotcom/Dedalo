const OPERATION_LABELS = {
  create: "Creato",
  update: "Modificato",
  validate: "Convalidato",
  import: "Importato da CSV",
  delete: "Eliminato",
};
const STATUS_LABELS = { draft: "in revisione", validated: "convalidato" };

/**
 * History of one problem: who changed it, when, and how it looked after each change.
 *
 * @param {{ problemId: number, entries: Array<object>, onClose: () => void }} props
 */
export default function ProblemHistoryPanel({ problemId, entries, onClose }) {
  return (
    <div className="kb-form history-panel">
      <div className="section-header">
        <h3>Storico del problema {problemId}</h3>
        <button type="button" className="secondary" onClick={onClose}>
          Chiudi
        </button>
      </div>
      <ol>
        {entries.map((entry) => (
          <li key={entry.id}>
            <strong>{OPERATION_LABELS[entry.operation] ?? entry.operation}</strong> il {new Date(entry.changed_at).toLocaleString("it-IT")} da{" "}
            {entry.changed_by_username ?? "utente non più presente"} · {STATUS_LABELS[entry.snapshot.validation_status]}
            <div className="hint">
              {entry.snapshot.description} —{" "}
              {entry.snapshot.causes.length === 1 ? "1 causa" : `${entry.snapshot.causes.length} cause`}:{" "}
              {entry.snapshot.causes.map((cause) => cause.description).join("; ")}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
