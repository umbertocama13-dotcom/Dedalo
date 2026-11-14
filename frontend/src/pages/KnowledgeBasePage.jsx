import { useCallback, useEffect, useState } from "react";

import ContextSelector from "../components/ContextSelector.jsx";
import CsvImportPanel from "../components/CsvImportPanel.jsx";
import DiagnosticForm from "../components/DiagnosticForm.jsx";
import DiagnosticsTable from "../components/DiagnosticsTable.jsx";
import HistoryPanel from "../components/HistoryPanel.jsx";
import TopBar from "../components/TopBar.jsx";
import ValidationDialog from "../components/ValidationDialog.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import {
  createAsset,
  createComponent,
  createDiagnostic,
  deleteDiagnostic,
  downloadImportTemplate,
  exportDiagnosticsCsv,
  getDiagnosticHistory,
  getFamilies,
  getPhases,
  importDiagnosticsCsv,
  listAssets,
  listComponents,
  listDiagnostics,
  updateDiagnostic,
  validateDiagnostic,
} from "../services/api.js";
import { saveBlob } from "../utils/saveFile.js";

// Waits a moment after the last keystroke, so typing a word sends one request instead of one per letter.
const SEARCH_DELAY_MS = 300;

/**
 * Expert screen: browse, create, edit and delete diagnostics, import and export CSV.
 * Hiding it from operators is only a convenience: the backend checks the role on every request.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function KnowledgeBasePage({ user, onLogout }) {
  const [families, setFamilies] = useState([]);
  const [phasesByFamily, setPhasesByFamily] = useState({});
  const [filters, setFilters] = useState({ familyId: null, cyclePhaseId: null, search: "", validationStatus: "" });
  // Values of the form waiting for the "validate now / leave in review" choice.
  const [pendingValues, setPendingValues] = useState(null);
  // null = closed; otherwise { diagnosticId, entries }.
  const [history, setHistory] = useState(null);
  const [diagnostics, setDiagnostics] = useState([]);
  const [assets, setAssets] = useState([]);
  const [components, setComponents] = useState([]);
  // null = form closed, {} = new diagnostic, a diagnostic = editing it.
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  const reload = useCallback(() => setReloadKey((key) => key + 1), []);

  const guarded = useAuthGuard(onLogout);

  useEffect(() => {
    let ignore = false;
    async function loadCatalog() {
      try {
        const loadedFamilies = await getFamilies();
        const phaseLists = await Promise.all(loadedFamilies.map((family) => getPhases(family.id)));
        if (!ignore) {
          setFamilies(loadedFamilies);
          setPhasesByFamily(Object.fromEntries(loadedFamilies.map((family, index) => [family.id, phaseLists[index]])));
        }
      } catch (err) {
        if (!ignore) {
          setError(err.message);
        }
      }
    }
    guarded(loadCatalog)().catch(() => {});
    return () => {
      ignore = true;
    };
  }, [guarded]);

  const fetchRegistry = useCallback(
    () => Promise.all([guarded(listAssets)(), guarded(listComponents)()]),
    [guarded],
  );

  async function loadRegistry() {
    const [loadedAssets, loadedComponents] = await fetchRegistry();
    setAssets(loadedAssets);
    setComponents(loadedComponents);
  }

  useEffect(() => {
    let ignore = false;
    fetchRegistry()
      .then(([loadedAssets, loadedComponents]) => {
        if (!ignore) {
          setAssets(loadedAssets);
          setComponents(loadedComponents);
        }
      })
      .catch((err) => {
        if (!ignore) {
          setError(err.message);
        }
      });
    return () => {
      ignore = true;
    };
  }, [fetchRegistry]);

  // "Crea qui" in the diagnostic form saves at once, then refreshes the lists it chooses from.
  async function handleCreateAsset(asset) {
    const created = await guarded(createAsset)(asset);
    await loadRegistry();
    return created;
  }

  async function handleCreateComponent(component) {
    const created = await guarded(createComponent)(component);
    await loadRegistry();
    return created;
  }

  useEffect(() => {
    let ignore = false;
    const timer = setTimeout(() => {
      guarded(listDiagnostics)(filters)
        .then((rows) => {
          if (!ignore) {
            setDiagnostics(rows);
            setError(null);
          }
        })
        .catch((err) => {
          if (!ignore) {
            setError(err.message);
          }
        });
    }, SEARCH_DELAY_MS);
    return () => {
      ignore = true;
      clearTimeout(timer);
    };
  }, [filters, reloadKey, guarded]);

  function openForm(diagnostic) {
    setFormError(null);
    setEditing(diagnostic);
  }

  // Saving always goes through the dialog: the expert decides whether the chat proposes it now.
  function handleSave(values) {
    setPendingValues(values);
  }

  async function saveWithStatus(validationStatus) {
    const values = { ...pendingValues, validation_status: validationStatus };
    setPendingValues(null);
    setSaving(true);
    setFormError(null);
    try {
      if (editing.id) {
        await guarded(updateDiagnostic)(editing.id, values);
      } else {
        await guarded(createDiagnostic)(values);
      }
      setEditing(null);
      reload();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleValidate(diagnostic) {
    try {
      await guarded(validateDiagnostic)(diagnostic.id);
      reload();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleHistory(diagnostic) {
    try {
      const entries = await guarded(getDiagnosticHistory)(diagnostic.id);
      setHistory({ diagnosticId: diagnostic.id, entries });
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(diagnostic) {
    // window.confirm is enough for a PoC: a custom dialog would add a component without new behaviour.
    const confirmed = window.confirm(
      `Eliminare la diagnosi ${diagnostic.id} «${diagnostic.symptom_description}»? L'operazione non si può annullare.`,
    );
    if (!confirmed) {
      return;
    }
    try {
      await guarded(deleteDiagnostic)(diagnostic.id);
      reload();
    } catch (err) {
      setError(err.message);
    }
  }

  async function download(call) {
    const { blob, filename } = await guarded(call)();
    saveBlob(blob, filename);
  }

  async function importFile(file) {
    const report = await guarded(importDiagnosticsCsv)(file, { dryRun: false });
    reload();
    return report;
  }

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />

      <main className="kb-content">
        <section className="card">
          <div className="section-header">
            <h2>Diagnosi</h2>
            <button type="button" onClick={() => openForm({})}>
              Nuova diagnosi
            </button>
          </div>

          {pendingValues && <ValidationDialog onChoose={saveWithStatus} onCancel={() => setPendingValues(null)} />}
          {history && (
            <HistoryPanel diagnosticId={history.diagnosticId} entries={history.entries} onClose={() => setHistory(null)} />
          )}
          {editing && (
            <DiagnosticForm
              key={editing.id ?? "new"}
              initial={editing}
              families={families}
              phasesByFamily={phasesByFamily}
              assets={assets}
              components={components}
              onCreateAsset={handleCreateAsset}
              onCreateComponent={handleCreateComponent}
              saving={saving}
              error={formError}
              onSubmit={handleSave}
              onCancel={() => setEditing(null)}
            />
          )}

          <div className="filters">
            <ContextSelector
              families={families}
              phases={filters.familyId === null ? [] : (phasesByFamily[filters.familyId] ?? [])}
              familyId={filters.familyId}
              phaseId={filters.cyclePhaseId}
              onFamilyChange={(id) => setFilters((current) => ({ ...current, familyId: id, cyclePhaseId: null }))}
              onPhaseChange={(id) => setFilters((current) => ({ ...current, cyclePhaseId: id }))}
              familyLabel="Filtra per famiglia"
              phaseLabel="Filtra per fase"
              familyPlaceholder="Tutte"
              phasePlaceholder="Tutte"
            />
            <label>
              Stato
              <select
                value={filters.validationStatus}
                onChange={(event) => setFilters((current) => ({ ...current, validationStatus: event.target.value }))}
              >
                <option value="">Tutte</option>
                <option value="draft">Da validare</option>
                <option value="validated">Convalidate</option>
              </select>
            </label>
            <label>
              Cerca
              <input
                type="search"
                maxLength={100}
                value={filters.search}
                placeholder="Sintomo, componente, causa..."
                onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))}
              />
            </label>
          </div>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <DiagnosticsTable
            diagnostics={diagnostics}
            onEdit={openForm}
            onDelete={handleDelete}
            onValidate={handleValidate}
            onHistory={handleHistory}
          />
        </section>

        <CsvImportPanel
          families={families}
          phasesByFamily={phasesByFamily}
          onDownloadTemplate={() => download(downloadImportTemplate)}
          onExport={() => download(exportDiagnosticsCsv)}
          onCheck={(file) => guarded(importDiagnosticsCsv)(file, { dryRun: true })}
          onImport={importFile}
        />
      </main>
    </div>
  );
}
