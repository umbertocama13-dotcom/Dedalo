const OUTCOME_LABELS = {
  resolved: "Risolto",
  not_resolved: "Non risolto",
  escalated: "Esperto chiamato",
  open: "Esito non indicato",
};

/**
 * Usage indicators computed by the backend (deleted and live searches together): outcomes,
 * searches per line, the problems solved most often with the causes and solutions that did it.
 *
 * @param {{ report: object }} props
 */
export default function ChatUsageSummary({ report }) {
  return (
    <div className="usage-summary">
      <div className="usage-cards">
        <div className="usage-card">
          <span className="usage-value">{report.consultations}</span>
          <span>ricerche</span>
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

      {report.by_line.length > 0 && (
        <>
          <h4>Per linea</h4>
          <table className="kb-table">
            <thead>
              <tr>
                <th>Linea</th>
                <th>Ricerche</th>
                <th>Risolte</th>
                <th>Senza dati</th>
              </tr>
            </thead>
            <tbody>
              {report.by_line.map((line) => (
                <tr key={line.line_id}>
                  <td>{line.line_code ?? "(linea eliminata)"}</td>
                  <td>{line.sessions}</td>
                  <td>{line.resolved}</td>
                  <td>{line.no_match}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <h4>Problemi risolti più spesso</h4>
      {report.most_used.length === 0 ? (
        <p className="hint">Nessun problema ancora indicato come risolto nel periodo.</p>
      ) : (
        <ol>
          {report.most_used.map((problem) => (
            <li key={problem.problem_id}>
              {problem.description ?? "(problema eliminato)"} <strong>×{problem.times_resolved}</strong>
              <ul>
                {problem.causes.map((cause) => (
                  <li key={cause.position}>
                    Causa {cause.position}: {cause.description ?? "(causa non più presente)"} ×{cause.times_resolved}
                    {cause.solutions.length > 0 && (
                      <span className="hint">
                        {" "}
                        — soluzioni:{" "}
                        {cause.solutions
                          .map((solution) => `${solution.description ?? `n. ${solution.position}`} ×${solution.times_resolved}`)
                          .join("; ")}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}

      <details>
        <summary>Problemi convalidati mai indicati come risolti ({report.never_used.length})</summary>
        <ul>
          {report.never_used.map((problem) => (
            <li key={problem.id}>
              {problem.id}. {problem.description}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
