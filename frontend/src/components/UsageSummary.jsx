const OUTCOME_LABELS = {
  resolved: "Risolto",
  not_resolved: "Non risolto",
  escalated: "Esperto chiamato",
  open: "Esito non indicato",
};

/**
 * Usage indicators computed by the backend (deleted and live sessions together).
 *
 * @param {{ report: object }} props
 */
export default function UsageSummary({ report }) {
  return (
    <div className="usage-summary">
      <div className="usage-cards">
        <div className="usage-card">
          <span className="usage-value">{report.consultations}</span>
          <span>consultazioni</span>
        </div>
        <div className="usage-card">
          <span className="usage-value">{report.no_match_percentage}%</span>
          <span>senza dati disponibili ({report.no_match})</span>
        </div>
        {report.outcomes.map((item) => (
          <div className="usage-card" key={item.outcome}>
            <span className="usage-value">{item.percentage}%</span>
            <span>
              {OUTCOME_LABELS[item.outcome] ?? item.outcome} ({item.sessions})
            </span>
          </div>
        ))}
      </div>

      <h4>Diagnosi più usate (indicate come soluzione)</h4>
      {report.most_used.length === 0 ? (
        <p className="hint">Nessuna diagnosi ancora indicata come soluzione nel periodo.</p>
      ) : (
        <ol>
          {report.most_used.map((item) => (
            <li key={item.diagnostic_id}>
              {item.diagnostic_id}. {item.affected_component ?? "(diagnosi eliminata)"} — {item.symptom_description ?? ""}{" "}
              <strong>×{item.times_resolved}</strong>
            </li>
          ))}
        </ol>
      )}

      <details>
        <summary>Diagnosi convalidate mai indicate come soluzione ({report.never_used.length})</summary>
        <ul>
          {report.never_used.map((item) => (
            <li key={item.id}>
              {item.id}. {item.affected_component} — {item.symptom_description}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
