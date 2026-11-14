import { useCallback, useEffect, useState } from "react";

import DiagnosticForm from "../components/DiagnosticForm.jsx";
import SessionList from "../components/SessionList.jsx";
import StationMachineSelector from "../components/StationMachineSelector.jsx";
import TopBar from "../components/TopBar.jsx";
import UsageSummary from "../components/UsageSummary.jsx";
import ValidationDialog from "../components/ValidationDialog.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import {
  createAsset,
  createComponent,
  createDiagnostic,
  discardSession,
  exportLoggedSessions,
  getFamilies,
  getPhases,
  getUsageReport,
  listAssets,
  listComponents,
  listLoggedSessions,
} from "../services/api.js";
import { assetsOfType, childrenOf } from "../utils/assetTree.js";
import { saveBlob } from "../utils/saveFile.js";

const EMPTY_FILTERS = { dateFrom: "", dateTo: "", familyId: null, stationId: null, machineId: null };

/**
 * Expert screen of the consultation log: usage indicators, the searches still to analyse
 * (by default only those without a sure answer: the gaps of the knowledge base), and the
 * two ways to close one: write a diagnosis from it, or discard it.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function ReportPage({ user, onLogout }) {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [onlyUnanswered, setOnlyUnanswered] = useState(true);
  const [report, setReport] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [families, setFamilies] = useState([]);
  const [phasesByFamily, setPhasesByFamily] = useState({});
  const [assets, setAssets] = useState([]);
  const [components, setComponents] = useState([]);
  // Search being turned into a diagnosis: { session, initial } or null.
  const [drafting, setDrafting] = useState(null);
  const [pendingValues, setPendingValues] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const guarded = useAuthGuard(onLogout);

  const fetchContext = useCallback(async () => {
    const [loadedFamilies, loadedAssets, loadedComponents] = await Promise.all([
      guarded(getFamilies)(),
      guarded(listAssets)(),
      guarded(listComponents)(),
    ]);
    const phases = await Promise.all(loadedFamilies.map((family) => guarded(getPhases)(family.id)));
    return { loadedFamilies, loadedAssets, loadedComponents, phases };
  }, [guarded]);

  function applyContext({ loadedFamilies, loadedAssets, loadedComponents, phases }) {
    setFamilies(loadedFamilies);
    setPhasesByFamily(Object.fromEntries(loadedFamilies.map((family, index) => [family.id, phases[index]])));
    setAssets(loadedAssets);
    setComponents(loadedComponents);
  }

  useEffect(() => {
    let ignore = false;
    fetchContext()
      .then((context) => !ignore && applyContext(context))
      .catch((err) => !ignore && setError(err.message));
    return () => {
      ignore = true;
    };
  }, [fetchContext]);

  useEffect(() => {
    let ignore = false;
    Promise.all([guarded(getUsageReport)(filters), guarded(listLoggedSessions)(filters, { onlyUnanswered })])
      .then(([loadedReport, loadedSessions]) => {
        if (!ignore) {
          setReport(loadedReport);
          setSessions(loadedSessions);
          setError(null);
        }
      })
      .catch((err) => !ignore && setError(err.message));
    return () => {
      ignore = true;
    };
  }, [filters, onlyUnanswered, reloadKey, guarded]);

  function setFilter(changes) {
    setFilters((current) => ({ ...current, ...changes }));
  }

  async function handleDiscard(session) {
    if (!window.confirm("Scartare questa ricerca? Viene conteggiata nelle statistiche e poi eliminata con i suoi testi.")) {
      return;
    }
    try {
      await guarded(discardSession)(session.conversation_id);
      setMessage("Ricerca scartata.");
      setReloadKey((key) => key + 1);
    } catch (err) {
      setError(err.message);
    }
  }

  function handleCreateFrom(session) {
    setFormError(null);
    setDrafting({
      session,
      initial: {
        symptom_description: session.turns[0]?.operator_text ?? "",
        family_id: session.family_id,
        cycle_phase_id: session.cycle_phase_id,
      },
    });
  }

  async function saveWithStatus(validationStatus) {
    const values = { ...pendingValues, validation_status: validationStatus };
    setPendingValues(null);
    setSaving(true);
    setFormError(null);
    try {
      // The search is deleted in the same transaction: if the creation fails, it stays.
      await guarded(createDiagnostic)(values, { sourceConversationId: drafting.session.conversation_id });
      setDrafting(null);
      setMessage("Diagnosi creata: la ricerca è stata conteggiata ed eliminata.");
      setReloadKey((key) => key + 1);
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function refreshRegistry() {
    applyContext(await fetchContext());
  }

  async function handleExport() {
    const { blob, filename } = await guarded(exportLoggedSessions)(filters);
    saveBlob(blob, filename);
  }

  const stations = assetsOfType(assets, "station");
  const machines = filters.stationId === null ? [] : childrenOf(assets, filters.stationId);

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />
      <main className="kb-content">
        <section className="card">
          <h2>Report</h2>
          <div className="filters">
            <label>
              Dal
              <input type="date" value={filters.dateFrom} onChange={(event) => setFilter({ dateFrom: event.target.value })} />
            </label>
            <label>
              Al
              <input type="date" value={filters.dateTo} onChange={(event) => setFilter({ dateTo: event.target.value })} />
            </label>
            <label>
              Famiglia
              <select
                value={filters.familyId ?? ""}
                onChange={(event) => setFilter({ familyId: event.target.value === "" ? null : Number(event.target.value) })}
              >
                <option value="">Tutte</option>
                {families.map((family) => (
                  <option key={family.id} value={family.id}>
                    {family.family_name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <StationMachineSelector
            stations={stations}
            machines={machines}
            stationId={filters.stationId}
            machineId={filters.machineId}
            onStationChange={(id) => setFilter({ stationId: id, machineId: null })}
            onMachineChange={(id) => setFilter({ machineId: id })}
          />
          <p className="hint">Gli indicatori comprendono anche le ricerche già eliminate. Il filtro macchina vale solo per l'elenco.</p>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {report && <UsageSummary report={report} />}
        </section>

        <section className="card">
          <div className="section-header">
            <h3>Ricerche da analizzare</h3>
            <div className="form-actions">
              <label className="checkbox">
                <input type="checkbox" checked={onlyUnanswered} onChange={(event) => setOnlyUnanswered(event.target.checked)} />
                Solo senza risposta sicura
              </label>
              <button type="button" className="secondary" onClick={() => handleExport().catch((err) => setError(err.message))}>
                Esporta in CSV
              </button>
            </div>
          </div>
          <p className="hint">Esporta prima di eliminare: le ricerche eliminate restano solo come conteggi, senza i testi.</p>
          {message && (
            <p className="success" role="status">
              {message}
            </p>
          )}
          {pendingValues && <ValidationDialog onChoose={saveWithStatus} onCancel={() => setPendingValues(null)} />}
          {drafting && (
            <DiagnosticForm
              key={drafting.session.conversation_id}
              initial={drafting.initial}
              families={families}
              phasesByFamily={phasesByFamily}
              assets={assets}
              components={components}
              onCreateAsset={async (asset) => {
                const created = await guarded(createAsset)(asset);
                await refreshRegistry();
                return created;
              }}
              onCreateComponent={async (component) => {
                const created = await guarded(createComponent)(component);
                await refreshRegistry();
                return created;
              }}
              saving={saving}
              error={formError}
              onSubmit={setPendingValues}
              onCancel={() => setDrafting(null)}
            />
          )}
          <SessionList sessions={sessions} onCreateDiagnostic={handleCreateFrom} onDiscard={handleDiscard} />
        </section>
      </main>
    </div>
  );
}
