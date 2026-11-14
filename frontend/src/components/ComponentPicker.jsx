import { useState } from "react";

import { assetLabel, assetsOfType, childrenOf } from "../utils/assetTree.js";
import AssetForm from "./AssetForm.jsx";
import ComponentForm from "./ComponentForm.jsx";

function componentLabel(component) {
  return component.asset_code ? `${assetLabel(component)} (${component.asset_code})` : `${assetLabel(component)} (generico)`;
}

/**
 * Optional link of a diagnostic to a registered component, with a guided "Crea qui":
 * first the station, then the machine inside it, then the component. Everything created
 * here is saved at once through the callbacks, without leaving the diagnostic form.
 *
 * @param {{
 *   assets: Array<object>,
 *   components: Array<object>,
 *   componentId: number | null,
 *   onChange: (id: number | null) => void,
 *   onCreateAsset: (asset: object) => Promise<object>,
 *   onCreateComponent: (component: object) => Promise<object>,
 * }} props
 */
export default function ComponentPicker({ assets, components, componentId, onChange, onCreateAsset, onCreateComponent }) {
  const [open, setOpen] = useState(false);
  // "pick" = choose station/machine; "station" / "machine" = creating one; "component" = last step.
  const [step, setStep] = useState("pick");
  const [stationId, setStationId] = useState(null);
  const [machineId, setMachineId] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const line = assetsOfType(assets, "line")[0];
  const stations = assetsOfType(assets, "station", { activeOnly: true });
  const machines = stationId === null ? [] : childrenOf(assets, stationId, { activeOnly: true });
  const selectable = components.filter((component) => component.is_active || component.id === componentId);

  function close() {
    setOpen(false);
    setStep("pick");
    setError(null);
  }

  async function create(call, values, onCreated) {
    setSaving(true);
    setError(null);
    try {
      onCreated(await call(values));
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="component-picker">
      <label>
        Componente registrato (facoltativo, serve al filtro per macchina)
        <select
          value={componentId ?? ""}
          onChange={(event) => onChange(event.target.value === "" ? null : Number(event.target.value))}
        >
          <option value="">Nessuno: la diagnosi vale per tutte le macchine</option>
          {selectable.map((component) => (
            <option key={component.id} value={component.id}>
              {componentLabel(component)}
            </option>
          ))}
        </select>
      </label>
      {!open && (
        <button type="button" className="secondary" onClick={() => setOpen(true)}>
          Crea qui stazione, macchina o componente
        </button>
      )}

      {open && !line && (
        <p className="error" role="alert">
          Imposta prima stabilimento e linea dalla pagina Impianti.
        </p>
      )}

      {open && line && (
        <div className="quick-create">
          {step === "pick" && (
            <>
              <p className="hint">1. Scegli o crea la stazione, 2. scegli o crea la macchina, 3. crea il componente.</p>
              <div className="context-selector">
                <label>
                  Stazione
                  <select
                    value={stationId ?? ""}
                    onChange={(event) => {
                      setStationId(event.target.value === "" ? null : Number(event.target.value));
                      setMachineId(null);
                    }}
                  >
                    <option value="">Seleziona...</option>
                    {stations.map((station) => (
                      <option key={station.id} value={station.id}>
                        {assetLabel(station)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Macchina
                  <select
                    value={machineId ?? ""}
                    disabled={stationId === null}
                    onChange={(event) => setMachineId(event.target.value === "" ? null : Number(event.target.value))}
                  >
                    <option value="">Seleziona...</option>
                    {machines.map((machine) => (
                      <option key={machine.id} value={machine.id}>
                        {assetLabel(machine)}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="form-actions">
                <button type="button" className="secondary" onClick={() => setStep("station")}>
                  Nuova stazione
                </button>
                <button type="button" className="secondary" disabled={stationId === null} onClick={() => setStep("machine")}>
                  Nuova macchina in questa stazione
                </button>
                <button type="button" disabled={machineId === null} onClick={() => setStep("component")}>
                  Avanti: crea il componente
                </button>
                <button type="button" className="secondary" onClick={close}>
                  Chiudi
                </button>
              </div>
            </>
          )}

          {step === "station" && (
            <AssetForm
              embedded
              assetType="station"
              parents={[line]}
              saving={saving}
              error={error}
              onCancel={() => setStep("pick")}
              onSubmit={(values) =>
                create(onCreateAsset, values, (station) => {
                  setStationId(station.id);
                  setMachineId(null);
                  setStep("pick");
                })
              }
            />
          )}

          {step === "machine" && (
            <AssetForm
              embedded
              assetType="machine"
              parents={stations.filter((station) => station.id === stationId)}
              initial={{ parent_id: stationId }}
              saving={saving}
              error={error}
              onCancel={() => setStep("pick")}
              onSubmit={(values) =>
                create(onCreateAsset, { ...values, asset_type: "machine" }, (machine) => {
                  setMachineId(machine.id);
                  setStep("pick");
                })
              }
            />
          )}

          {step === "component" && (
            <ComponentForm
              embedded
              machines={machines.filter((machine) => machine.id === machineId)}
              initial={{ asset_id: machineId }}
              saving={saving}
              error={error}
              onCancel={() => setStep("pick")}
              onSubmit={(values) =>
                create(onCreateComponent, { asset_id: values.asset_id, code: values.code, name: values.name }, (component) => {
                  onChange(component.id);
                  close();
                })
              }
            />
          )}
        </div>
      )}
    </div>
  );
}
