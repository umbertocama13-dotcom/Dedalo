import { useCallback, useEffect, useState } from "react";

import CsvFilePanel from "../components/CsvFilePanel.jsx";
import ProblemForm from "../components/ProblemForm.jsx";
import ProblemHistoryPanel from "../components/ProblemHistoryPanel.jsx";
import ProblemsTable from "../components/ProblemsTable.jsx";
import TopBar from "../components/TopBar.jsx";
import ValidationDialog from "../components/ValidationDialog.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import {
  createProblem,
  deleteProblem,
  downloadProblemsTemplate,
  exportProblemsCsv,
  getProblemHistory,
  getRegistry,
  importProblemsCsv,
  listProblems,
  updateProblem,
  validateProblem,
} from "../services/api.js";
import { saveBlob } from "../utils/saveFile.js";

// Waits a moment after the last keystroke, so typing a word sends one request instead of one per letter.
const SEARCH_DELAY_MS = 300;

/**
 * Expert screen of the knowledge base: browse, create, edit, validate and delete problems, and
 * load them from CSV. Hiding it from operators is only a convenience: the backend checks the
 * role on every request.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function KnowledgeBasePage({ user, onLogout }) {
  const [registry, setRegistry] = useState(null);
  const [filters, setFilters] = useState({ search: "", validationStatus: "" });
  const [problems, setProblems] = useState([]);
  // null = form closed, {} = new problem, a problem = editing it.
  const [editing, setEditing] = useState(null);
  // Values of the form waiting for the "validate now / leave in review" choice.
  const [pendingValues, setPendingValues] = useState(null);
  // null = closed; otherwise { problemId, entries }.
  const [history, setHistory] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const guarded = useAuthGuard(onLogout);

  const reload = useCallback(() => setReloadKey((key) => key + 1), []);

  useEffect(() => {
    let ignore = false;
    guarded(getRegistry)()
      .then((loaded) => !ignore && setRegistry(loaded))
      .catch((err) => !ignore && setError(err.message));
    return () => {
      ignore = true;
    };
  }, [guarded]);

  useEffect(() => {
    let ignore = false;
    const timer = setTimeout(() => {
      guarded(listProblems)(filters)
        .then((rows) => {
          if (!ignore) {
            setProblems(rows);
            setError(null);
          }
        })
        .catch((err) => !ignore && setError(err.message));
    }, SEARCH_DELAY_MS);
    return () => {
      ignore = true;
      clearTimeout(timer);
    };
  }, [filters, reloadKey, guarded]);

  function openForm(problem) {
    setFormError(null);
    setEditing(problem);
  }

  // Saving always goes through the dialog: the expert decides whether the chat proposes it now.
  async function saveWithStatus(validationStatus) {
    const values = { ...pendingValues, validation_status: validationStatus };
    setPendingValues(null);
    setSaving(true);
    setFormError(null);
    try {
      if (editing.id) {
        await guarded(updateProblem)(editing.id, values);
      } else {
        await guarded(createProblem)(values);
      }
      setEditing(null);
      reload();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function act(call) {
    try {
      await call();
      reload();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleHistory(problem) {
    try {
      setHistory({ problemId: problem.id, entries: await guarded(getProblemHistory)(problem.id) });
    } catch (err) {
      setError(err.message);
    }
  }

  function handleDelete(problem) {
    // window.confirm is enough here: a custom dialog would add a component without new behaviour.
    if (window.confirm(`Eliminare il problema ${problem.id} «${problem.description}» con tutte le sue cause? Lo storico resta.`)) {
      act(() => guarded(deleteProblem)(problem.id));
    }
  }

  async function download(call) {
    const { blob, filename } = await guarded(call)();
    saveBlob(blob, filename);
  }

  async function importFile(file) {
    const report = await guarded(importProblemsCsv)(file, { dryRun: false });
    reload();
    return report;
  }

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />

      <main className="kb-content">
        <section className="card">
          <div className="section-header">
            <h2>Problemi</h2>
            <button type="button" disabled={registry === null} onClick={() => openForm({})}>
              Nuovo problema
            </button>
          </div>

          {pendingValues && <ValidationDialog onChoose={saveWithStatus} onCancel={() => setPendingValues(null)} />}
          {history && <ProblemHistoryPanel problemId={history.problemId} entries={history.entries} onClose={() => setHistory(null)} />}
          {editing && registry && (
            <ProblemForm
              key={editing.id ?? "new"}
              initial={editing}
              registry={registry}
              saving={saving}
              error={formError}
              onSubmit={setPendingValues}
              onCancel={() => setEditing(null)}
            />
          )}

          <div className="filters">
            <label>
              Stato
              <select
                value={filters.validationStatus}
                onChange={(event) => setFilters((current) => ({ ...current, validationStatus: event.target.value }))}
              >
                <option value="">Tutti</option>
                <option value="draft">Da validare</option>
                <option value="validated">Convalidati</option>
              </select>
            </label>
            <label>
              Cerca
              <input
                type="search"
                maxLength={100}
                value={filters.search}
                placeholder="Problema, causa, soluzione..."
                onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))}
              />
            </label>
          </div>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {registry && (
            <ProblemsTable
              problems={problems}
              registry={registry}
              onEdit={openForm}
              onDelete={handleDelete}
              onValidate={(problem) => act(() => guarded(validateProblem)(problem.id))}
              onHistory={handleHistory}
            />
          )}
        </section>

        <CsvFilePanel
          title="Import ed export CSV dei problemi"
          downloads={[
            { label: "Scarica modello", onClick: () => download(downloadProblemsTemplate) },
            { label: "Esporta problemi attuali", onClick: () => download(exportProblemsCsv) },
          ]}
          onCheck={(file) => guarded(importProblemsCsv)(file, { dryRun: true })}
          onImport={importFile}
          warningsTitle="Descrizioni molto simili a un altro problema: se è lo stesso, aggiungi lì le cause. Non bloccano l'import."
        >
          <ul className="hint">
            <li>Una riga per problema. Ogni colonna «Soluzione» appartiene alla «Causa» più vicina alla sua sinistra.</li>
            <li>
              Colonne dei flag (1 = sì, 0 o vuoto = no): <code>L01</code> linea, <code>L01 – ST01 – R10</code> componente,{" "}
              <code>Motore 4500</code> modello (tutte le varianti), <code>Motore 4500 – M-4500</code> variante. Nessuna linea a 1 =
              tutte le linee; un componente a 1 vuole a 1 anche la sua linea.
            </li>
            <li>«id problema» vuoto = nuovo problema; un id esistente lo sostituisce per intero. I problemi importati entrano in revisione.</li>
            <li>Le intestazioni devono corrispondere all'anagrafica: scarica il modello, che le contiene già tutte.</li>
          </ul>
        </CsvFilePanel>
      </main>
    </div>
  );
}
