import { flagSummary } from "../utils/registry.js";

/**
 * Table of problems with their causes and where they apply, with validate, edit, history and
 * delete actions.
 *
 * @param {{
 *   problems: Array<object>,
 *   registry: object,
 *   onEdit: (problem: object) => void,
 *   onDelete: (problem: object) => void,
 *   onValidate: (problem: object) => void,
 *   onHistory: (problem: object) => void,
 * }} props
 */
export default function ProblemsTable({ problems, registry, onEdit, onDelete, onValidate, onHistory }) {
  if (problems.length === 0) {
    return <p className="hint">Nessun problema corrisponde ai filtri.</p>;
  }

  return (
    <div className="table-wrapper">
      <table className="kb-table">
        <thead>
          <tr>
            <th>Id</th>
            <th>Problema</th>
            <th>Cause e soluzioni</th>
            <th>Dove vale</th>
            <th>
              <span className="visually-hidden">Azioni</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {problems.map((problem) => {
            const where = flagSummary(registry, problem);
            return (
              <tr key={problem.id}>
                <td>
                  {problem.id}
                  {problem.validation_status === "draft" && <span className="badge draft">in revisione</span>}
                </td>
                <td>{problem.description}</td>
                <td className="long-text">
                  <ol className="causes compact">
                    {problem.causes.map((cause) => (
                      <li key={cause.position}>
                        {cause.description}{" "}
                        <span className="hint">
                          ({cause.solutions.length === 1 ? "1 soluzione" : `${cause.solutions.length} soluzioni`})
                        </span>
                      </li>
                    ))}
                  </ol>
                </td>
                <td>
                  <div>{where.lines}</div>
                  <div className="hint">{where.models}</div>
                </td>
                <td className="actions">
                  {problem.validation_status === "draft" && (
                    <button type="button" onClick={() => onValidate(problem)}>
                      Valida
                    </button>
                  )}
                  <button type="button" className="secondary" onClick={() => onEdit(problem)}>
                    Modifica
                  </button>
                  <button type="button" className="secondary" onClick={() => onHistory(problem)}>
                    Storico
                  </button>
                  <button type="button" className="danger" onClick={() => onDelete(problem)}>
                    Elimina
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
