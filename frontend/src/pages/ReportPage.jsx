import { useEffect, useState } from "react";

import ChatSessionList from "../components/ChatSessionList.jsx";
import ChatUsageSummary from "../components/ChatUsageSummary.jsx";
import ProblemForm from "../components/ProblemForm.jsx";
import TopBar from "../components/TopBar.jsx";
import ValidationDialog from "../components/ValidationDialog.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import {
  createProblem,
  discardChatSession,
  exportChatSessions,
  getChatUsageReport,
  getRegistry,
  listChatSessions,
} from "../services/api.js";
import { codeLabel } from "../utils/registry.js";
import { saveBlob } from "../utils/saveFile.js";

const EMPTY_FILTERS = { dateFrom: "", dateTo: "", lineId: null };

/**
 * Expert screen of the consultation log: usage indicators, the searches still to analyse (by
 * default only those without a sure answer: the gaps of the knowledge base), and the two ways
 * to close one: write a problem from it, or discard it.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function ReportPage({ user, onLogout }) {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [onlyUnanswered, setOnlyUnanswered] = useState(true);
  const [registry, setRegistry] = useState(null);
  const [report, setReport] = useState(null);
  const [sessions, setSessions] = useState([]);
  // Search being turned into a problem: { session, initial } or null.
  const [drafting, setDrafting] = useState(null);
  const [pendingValues, setPendingValues] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const guarded = useAuthGuard(onLogout);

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
    Promise.all([guarded(getChatUsageReport)(filters), guarded(listChatSessions)(filters, { onlyUnanswered })])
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
      await guarded(discardChatSession)(session.conversation_id);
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
      // The first sentence of the operator and the context of the search, to be completed by the expert.
      initial: {
        description: session.turns[0]?.operator_text ?? "",
        line_ids: [session.line_id],
        component_ids: session.component_id ? [session.component_id] : [],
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
      await guarded(createProblem)(values, { sourceConversationId: drafting.session.conversation_id });
      setDrafting(null);
      setMessage("Problema creato: la ricerca è stata conteggiata ed eliminata.");
      setReloadKey((key) => key + 1);
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleExport() {
    const { blob, filename } = await guarded(exportChatSessions)(filters);
    saveBlob(blob, filename);
  }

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
              Linea
              <select
                value={filters.lineId ?? ""}
                onChange={(event) => setFilter({ lineId: event.target.value === "" ? null : Number(event.target.value) })}
              >
                <option value="">Tutte</option>
                {(registry?.lines ?? []).map((line) => (
                  <option key={line.id} value={line.id}>
                    {codeLabel(line)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="hint">Gli indicatori comprendono anche le ricerche già eliminate.</p>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {report && <ChatUsageSummary report={report} />}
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
          {drafting && registry && (
            <ProblemForm
              key={drafting.session.conversation_id}
              initial={drafting.initial}
              registry={registry}
              saving={saving}
              error={formError}
              onSubmit={setPendingValues}
              onCancel={() => setDrafting(null)}
            />
          )}
          <ChatSessionList sessions={sessions} onCreateProblem={handleCreateFrom} onDiscard={handleDiscard} />
        </section>
      </main>
    </div>
  );
}
