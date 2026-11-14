const OPERATION_LABELS = {
  create: "Creata",
  update: "Modificata",
  validate: "Convalidata",
  import: "Importata da CSV",
  delete: "Eliminata",
};
const STATUS_LABELS = { draft: "in revisione", validated: "convalidata" };

/**
 * History of one diagnostic: who changed it, when, and how it looked after each change.
 *
 * @param {{ diagnosticId: number, entries: Array<object>, onClose: () => void }} props
 */
export default function HistoryPanel({ diagnosticId, entries, onClose }) {
  return (
    <div className="kb-form history-panel">
      <div className="section-header">
        <h3>Storico della diagnosi {diagnosticId}</h3>
        <button type="button" className="secondary" onClick={onClose}>
          Chiudi
        </button>
      </div>
      {entries.length === 0 && <p className="hint">Nessuna modifica registrata (diagnosi precedente allo storico).</p>}
      <ol>
        {entries.map((entry) => (
          <li key={entry.id}>
            <strong>{OPERATION_LABELS[entry.operation] ?? entry.operation}</strong> il{" "}
            {new Date(entry.changed_at).toLocaleString("it-IT")} da {entry.changed_by_username ?? "utente non più presente"}{" "}
            · {STATUS_LABELS[entry.validation_status]}
            <div className="hint">
              {entry.symptom_description} — {entry.affected_component}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
