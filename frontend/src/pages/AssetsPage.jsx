import { useCallback, useEffect, useState } from "react";

import AssetForm from "../components/AssetForm.jsx";
import AssetTree from "../components/AssetTree.jsx";
import ComponentForm from "../components/ComponentForm.jsx";
import InstallationForm from "../components/InstallationForm.jsx";
import TopBar from "../components/TopBar.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import {
  createAsset,
  createComponent,
  getInstallation,
  listAssets,
  listComponents,
  setInstallation,
  updateAsset,
  updateComponent,
} from "../services/api.js";
import { assetLabel, assetsOfType } from "../utils/assetTree.js";

const CONFLICT_MESSAGE = "Questo codice è già usato (anche da un elemento disattivato): scegline un altro.";

/**
 * Expert screen of the plant registry: plant and line of the installation (read only, or
 * the one-time form if missing), stations, machines and components.
 * Hiding it from operators is only a convenience: the backend checks the role on every request.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function AssetsPage({ user, onLogout }) {
  const [installation, setInstallationState] = useState(null);
  const [assets, setAssets] = useState([]);
  const [components, setComponents] = useState([]);
  // null = no form open; otherwise { kind: "station" | "machine" | "component", item?: object }.
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [error, setError] = useState(null);
  const guarded = useAuthGuard(onLogout);

  const fetchAll = useCallback(
    () => Promise.all([guarded(getInstallation)(), guarded(listAssets)(), guarded(listComponents)()]),
    [guarded],
  );

  function apply([loadedInstallation, loadedAssets, loadedComponents]) {
    setInstallationState(loadedInstallation);
    setAssets(loadedAssets);
    setComponents(loadedComponents);
  }

  async function load() {
    apply(await fetchAll());
  }

  useEffect(() => {
    let ignore = false;
    fetchAll()
      .then((data) => {
        if (!ignore) {
          apply(data);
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
  }, [fetchAll]);

  function open(kind, item) {
    setFormError(null);
    setEditing({ kind, item });
  }

  async function save(call) {
    setSaving(true);
    setFormError(null);
    try {
      await call();
      setEditing(null);
      await load();
    } catch (err) {
      setFormError(err.status === 409 ? CONFLICT_MESSAGE : err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleInstallation(values) {
    await save(() => guarded(setInstallation)(values));
  }

  function saveAsset(values) {
    const { item } = editing;
    return save(() =>
      item
        ? guarded(updateAsset)(item.id, { parent_id: values.parent_id, code: values.code, name: values.name, is_active: values.is_active })
        : guarded(createAsset)(values),
    );
  }

  function saveComponent(values) {
    const { item } = editing;
    return save(() => (item ? guarded(updateComponent)(item.id, values) : guarded(createComponent)(values)));
  }

  const line = installation?.line;
  const stations = assetsOfType(assets, "station", { activeOnly: true });
  const machines = assetsOfType(assets, "machine", { activeOnly: true });

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />
      <main className="kb-content">
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {installation && !installation.configured && (
          <InstallationForm saving={saving} error={formError} onSubmit={handleInstallation} />
        )}
        {line && (
          <section className="card">
            <div className="section-header">
              <div>
                <h2>Impianti</h2>
                <p className="hint">
                  Stabilimento {installation.plant ? assetLabel(installation.plant) : "-"} · Linea {assetLabel(line)}{" "}
                  (impostati all'installazione, non modificabili)
                </p>
              </div>
              <div className="form-actions">
                <button type="button" onClick={() => open("station")}>
                  Nuova stazione
                </button>
                <button type="button" className="secondary" disabled={stations.length === 0} onClick={() => open("machine")}>
                  Nuova macchina
                </button>
                <button type="button" className="secondary" onClick={() => open("component")}>
                  Nuovo componente
                </button>
              </div>
            </div>

            {editing && editing.kind !== "component" && (
              <AssetForm
                key={`${editing.kind}-${editing.item?.id ?? "new"}`}
                assetType={editing.kind}
                // A machine can move only to an active station; its current one stays selectable.
                parents={
                  editing.kind === "station"
                    ? [line]
                    : assets.filter((a) => a.asset_type === "station" && (a.is_active || a.id === editing.item?.parent_id))
                }
                initial={editing.item}
                saving={saving}
                error={formError}
                onSubmit={saveAsset}
                onCancel={() => setEditing(null)}
              />
            )}
            {editing?.kind === "component" && (
              <ComponentForm
                key={`component-${editing.item?.id ?? "new"}`}
                machines={assets.filter((a) => a.asset_type === "machine" && (a.is_active || a.id === editing.item?.asset_id))}
                initial={editing.item}
                saving={saving}
                error={formError}
                onSubmit={saveComponent}
                onCancel={() => setEditing(null)}
              />
            )}

            <AssetTree
              line={line}
              assets={assets}
              components={components}
              onEditAsset={(asset) => open(asset.asset_type, asset)}
              onEditComponent={(component) => open("component", component)}
            />
            {machines.length === 0 && stations.length > 0 && (
              <p className="hint">Crea almeno una macchina: senza, gli operatori non possono avviare la diagnosi.</p>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
