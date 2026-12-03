import { useCallback, useEffect, useState } from "react";

import CsvFilePanel from "../components/CsvFilePanel.jsx";
import RegistryLines from "../components/RegistryLines.jsx";
import RegistryModels from "../components/RegistryModels.jsx";
import RegistryTree from "../components/RegistryTree.jsx";
import TopBar from "../components/TopBar.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import {
  createLine,
  createModel,
  createRegistryComponent,
  createStation,
  createVariant,
  exportRegistryCsv,
  getRegistry,
  importRegistryCsv,
  savePlant,
  updateLine,
  updateModel,
  updateRegistryComponent,
  updateStation,
  updateVariant,
} from "../services/api.js";
import { saveBlob } from "../utils/saveFile.js";

const CONFLICT_MESSAGE = "Questo codice o nome è già usato (anche da un elemento disattivato): scegline un altro.";

/**
 * Expert screen of the registry: the plant (header of the knowledge base), the production
 * lines with their stations and components, the models with their variants, and the registry
 * CSV. Nothing is deleted: elements are deactivated.
 * Hiding it from operators is only a convenience: the backend checks the role on every request.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function RegistryPage({ user, onLogout }) {
  const [registry, setRegistry] = useState(null);
  const [selectedLineId, setSelectedLineId] = useState(null);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const guarded = useAuthGuard(onLogout);

  const apply = useCallback((loaded) => {
    setRegistry(loaded);
    setSelectedLineId((current) => current ?? loaded.lines[0]?.id ?? null);
  }, []);

  useEffect(() => {
    let ignore = false;
    guarded(getRegistry)()
      .then((loaded) => !ignore && apply(loaded))
      .catch((err) => !ignore && setError(err.message));
    return () => {
      ignore = true;
    };
  }, [guarded, apply]);

  async function load() {
    apply(await guarded(getRegistry)());
  }

  /** Runs a write, reloads the registry and tells the caller whether it worked. */
  async function save(call, done = "Salvato.") {
    setError(null);
    setMessage(null);
    try {
      await call();
      await load();
      setMessage(done);
      return true;
    } catch (err) {
      setError(err.status === 409 ? CONFLICT_MESSAGE : err.message);
      return false;
    }
  }

  async function exportCsv() {
    const { blob, filename } = await guarded(exportRegistryCsv)();
    saveBlob(blob, filename);
  }

  async function importFile(file) {
    const report = await guarded(importRegistryCsv)(file, { dryRun: false });
    await load();
    return report;
  }

  const selectedLine = registry?.lines.find((line) => line.id === selectedLineId) ?? null;

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />
      <main className="kb-content">
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {message && (
          <p className="success" role="status">
            {message}
          </p>
        )}
        {registry && (
          <>
            <PlantCard plant={registry.plant} onSave={(values) => save(() => guarded(savePlant)(values))} />
            <RegistryLines
              lines={registry.lines}
              selectedLineId={selectedLineId}
              onSelect={setSelectedLineId}
              onSave={(line, values) =>
                save(() => (line.id ? guarded(updateLine)(line.id, values) : guarded(createLine)(values)))
              }
            />
            {selectedLine && (
              <RegistryTree
                registry={registry}
                line={selectedLine}
                onCreateStation={(values) => save(() => guarded(createStation)(values))}
                onSetStationActive={(station, isActive) => save(() => guarded(updateStation)(station.id, { isActive }))}
                onSaveComponent={(component, values) =>
                  save(() =>
                    component.id ? guarded(updateRegistryComponent)(component.id, values) : guarded(createRegistryComponent)(values),
                  )
                }
              />
            )}
            <RegistryModels
              registry={registry}
              onSaveModel={(model, values) => save(() => (model.id ? guarded(updateModel)(model.id, values) : guarded(createModel)(values)))}
              onSaveVariant={(variant, values) =>
                save(() => (variant.id ? guarded(updateVariant)(variant.id, values) : guarded(createVariant)(values)))
              }
            />
            <CsvFilePanel
              title="Import ed export CSV dell'anagrafica"
              downloads={[{ label: "Esporta anagrafica (anche come modello)", onClick: exportCsv }]}
              onCheck={(file) => guarded(importRegistryCsv)(file, { dryRun: true })}
              onImport={importFile}
              warningsTitle="Elementi esistenti che il file modifica: controlla il valore vecchio e quello nuovo prima di importare."
            >
              <ul className="hint">
                <li>
                  Una riga per elemento, con il tipo nella prima colonna: <code>LINEA</code>, <code>STAZIONE</code>,{" "}
                  <code>COMPONENTE</code>, <code>VARIANTE</code>. Le colonne dopo quelle fisse sono i codici delle linee: nelle
                  righe VARIANTE, 1 = la variante passa su quella linea.
                </li>
                <li>Il codice identifica l'elemento: un codice nuovo lo aggiunge, uno esistente lo modifica (con un avviso).</li>
                <li>
                  Vince l'anagrafica: una stazione con nome o ordine diversi, o un componente spostato di stazione, fanno
                  rifiutare il file. Il CSV non cancella e non disattiva mai nulla.
                </li>
              </ul>
            </CsvFilePanel>
          </>
        )}
      </main>
    </div>
  );
}

function PlantCard({ plant, onSave }) {
  const [code, setCode] = useState(plant?.code ?? "");
  const [name, setName] = useState(plant?.name ?? "");

  return (
    <section className="card">
      <h2>Stabilimento</h2>
      <p className="hint">Indica da dove viene questa knowledge base: compare come intestazione.</p>
      <form
        className="inline-form"
        onSubmit={(event) => {
          event.preventDefault();
          onSave({ code, name });
        }}
      >
        <label>
          Codice
          <input required maxLength={50} value={code} onChange={(event) => setCode(event.target.value)} />
        </label>
        <label>
          Nome
          <input required maxLength={150} value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <button type="submit">Salva</button>
      </form>
    </section>
  );
}
