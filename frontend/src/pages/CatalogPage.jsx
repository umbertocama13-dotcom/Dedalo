import { useCallback, useEffect, useState } from "react";

import FamilyForm from "../components/FamilyForm.jsx";
import PhaseForm from "../components/PhaseForm.jsx";
import TopBar from "../components/TopBar.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import {
  createFamily,
  createPhase,
  deleteFamily,
  deletePhase,
  getFamilies,
  getPhases,
  updateFamily,
  updatePhase,
} from "../services/api.js";

/**
 * Expert screen: product families and their cycle phases. Something in use (by
 * diagnostics, logged searches or, for a family, its phases) cannot be deleted.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function CatalogPage({ user, onLogout }) {
  const [families, setFamilies] = useState([]);
  const [phasesByFamily, setPhasesByFamily] = useState({});
  // null = no form; { kind: "family" | "phase", family?, item? }.
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [error, setError] = useState(null);
  const guarded = useAuthGuard(onLogout);

  const fetchCatalog = useCallback(async () => {
    const loaded = await guarded(getFamilies)();
    const phases = await Promise.all(loaded.map((family) => guarded(getPhases)(family.id)));
    return [loaded, Object.fromEntries(loaded.map((family, index) => [family.id, phases[index]]))];
  }, [guarded]);

  async function reload() {
    const [loaded, phases] = await fetchCatalog();
    setFamilies(loaded);
    setPhasesByFamily(phases);
  }

  useEffect(() => {
    let ignore = false;
    fetchCatalog()
      .then(([loaded, phases]) => {
        if (!ignore) {
          setFamilies(loaded);
          setPhasesByFamily(phases);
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
  }, [fetchCatalog]);

  async function save(call) {
    setSaving(true);
    setFormError(null);
    try {
      await call();
      setEditing(null);
      await reload();
    } catch (err) {
      setFormError(err.status === 409 ? "Esiste già un elemento con questo nome o numero." : err.message);
    } finally {
      setSaving(false);
    }
  }

  async function remove(label, call) {
    if (!window.confirm(`Eliminare ${label}?`)) {
      return;
    }
    setError(null);
    try {
      await call();
      await reload();
    } catch (err) {
      setError(
        err.status === 409 ? `Impossibile eliminare ${label}: è usata da diagnosi, ricerche registrate o fasi.` : err.message,
      );
    }
  }

  function saveFamily(values) {
    const { item } = editing;
    return save(() => (item ? guarded(updateFamily)(item.id, values) : guarded(createFamily)(values)));
  }

  function savePhase(values) {
    const { family, item } = editing;
    return save(() => (item ? guarded(updatePhase)(family.id, item.id, values) : guarded(createPhase)(family.id, values)));
  }

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />
      <main className="kb-content">
        <section className="card">
          <div className="section-header">
            <h2>Famiglie di prodotto e fasi</h2>
            <button type="button" onClick={() => setEditing({ kind: "family" })}>
              Nuova famiglia
            </button>
          </div>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {editing?.kind === "family" && (
            <FamilyForm
              key={editing.item?.id ?? "new"}
              initial={editing.item}
              saving={saving}
              error={formError}
              onSubmit={saveFamily}
              onCancel={() => setEditing(null)}
            />
          )}
          {editing?.kind === "phase" && (
            <PhaseForm
              key={`${editing.family.id}-${editing.item?.id ?? "new"}`}
              familyName={editing.family.family_name}
              initial={editing.item}
              saving={saving}
              error={formError}
              onSubmit={savePhase}
              onCancel={() => setEditing(null)}
            />
          )}
          <div className="asset-tree">
            <ul>
              {families.map((family) => (
                <li key={family.id}>
                  <strong>{family.family_name}</strong>
                  <button type="button" className="link-button" onClick={() => setEditing({ kind: "family", item: family })}>
                    Modifica
                  </button>
                  <button
                    type="button"
                    className="link-button"
                    onClick={() => remove(`la famiglia «${family.family_name}»`, () => guarded(deleteFamily)(family.id))}
                  >
                    Elimina
                  </button>
                  <button type="button" className="link-button" onClick={() => setEditing({ kind: "phase", family })}>
                    Aggiungi fase
                  </button>
                  <ul>
                    {(phasesByFamily[family.id] ?? []).map((phase) => (
                      <li key={phase.id}>
                        <span>
                          {phase.phase_number}. {phase.phase_name}
                        </span>
                        <button type="button" className="link-button" onClick={() => setEditing({ kind: "phase", family, item: phase })}>
                          Modifica
                        </button>
                        <button
                          type="button"
                          className="link-button"
                          onClick={() => remove(`la fase «${phase.phase_name}»`, () => guarded(deletePhase)(family.id, phase.id))}
                        >
                          Elimina
                        </button>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </main>
    </div>
  );
}
