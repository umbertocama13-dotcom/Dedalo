import { useEffect, useRef, useState } from "react";

import { getUpdateStatus, shutdownApp, startUpdate } from "../services/api.js";
import DowngradeDialog from "./DowngradeDialog.jsx";

const POLL_MS = 2000;
export const DONE_MESSAGE = "Aggiornamento completato con successo, chiudere e riaprire l'applicazione";

/**
 * "Aggiorna da file": the customer picks the .deb and its signature, Dedalo checks them, the
 * system asks for the administrator password and installs. Dedalo stays open during the
 * installation, so this panel can show its progress on a full-page screen and, at the end, ask
 * to close and reopen the application (the new version runs from the next start). An OLDER
 * version can be installed too, after the expert confirmed the risks in a dialog.
 *
 * @param {{ onLogout: () => void }} props
 */
export default function UpdatePanel({ onLogout }) {
  const [packageFile, setPackageFile] = useState(null);
  const [signatureFile, setSignatureFile] = useState(null);
  // idle | sending | waiting (password) | updating | done | closed | lost
  const [phase, setPhase] = useState("idle");
  const [error, setError] = useState(null);
  const [version, setVersion] = useState(null);
  // { installed_version, version } while the expert is asked to confirm going back.
  const [downgrade, setDowngrade] = useState(null);
  const timer = useRef(null);

  useEffect(() => () => clearInterval(timer.current), []);

  function poll() {
    timer.current = setInterval(async () => {
      try {
        const status = await getUpdateStatus();
        if (status.state === "error") {
          clearInterval(timer.current);
          setPhase("idle");
          setError(status.message);
        } else if (status.state === "done") {
          clearInterval(timer.current);
          setPhase("done");
        } else if (status.state === "verifying" || status.state === "installing") {
          setPhase("updating");
        }
      } catch (err) {
        clearInterval(timer.current);
        if (err.status === 401) {
          onLogout();
          return;
        }
        // Dedalo stays open during the update: no answer means it was closed or stopped.
        setPhase("lost");
      }
    }, POLL_MS);
  }

  async function send(allowDowngrade) {
    setError(null);
    setPhase("sending");
    try {
      const started = await startUpdate(packageFile, signatureFile, { allowDowngrade });
      setVersion(started.version);
      setPhase("waiting");
      poll();
    } catch (err) {
      setPhase("idle");
      // An older version: the backend refuses it until the expert confirms (409).
      if (err.status === 409 && err.detail?.installed_version) {
        setDowngrade(err.detail);
        return;
      }
      setError(err.message);
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    send(false);
  }

  function confirmDowngrade() {
    setDowngrade(null);
    send(true);
  }

  async function handleClose() {
    try {
      await shutdownApp();
      setPhase("closed");
    } catch (err) {
      setError(err.message);
    }
  }

  const busy = phase !== "idle";
  return (
    <form className="kb-form" onSubmit={handleSubmit}>
      <h3>Aggiorna da file</h3>
      <p className="hint">
        Scegli i due file ricevuti dal fornitore: il pacchetto <code>dedalo_….deb</code> e la firma (<code>.sig</code>). I tuoi
        dati non vengono toccati: alla riapertura Dedalo li aggiorna da solo, dopo aver fatto una copia del database.
      </p>
      <label>
        Pacchetto (.deb)
        <input type="file" accept=".deb" disabled={busy} onChange={(event) => setPackageFile(event.target.files[0] ?? null)} />
      </label>
      <label>
        Firma (.sig)
        <input type="file" accept=".sig" disabled={busy} onChange={(event) => setSignatureFile(event.target.files[0] ?? null)} />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {phase === "sending" && <p role="status">Controllo del file in corso...</p>}
      {phase === "waiting" && (
        <p role="status">
          File verificato (versione {version}). Inserisci la password di amministratore nella finestra che è comparsa. Se la
          annulli, non succede nulla.
        </p>
      )}
      <div className="form-actions">
        <button type="submit" disabled={busy || !packageFile || !signatureFile}>
          Installa l'aggiornamento
        </button>
      </div>

      {downgrade && (
        <DowngradeDialog
          installedVersion={downgrade.installed_version}
          version={downgrade.version}
          onConfirm={confirmDowngrade}
          onCancel={() => setDowngrade(null)}
        />
      )}
      {["updating", "done", "closed", "lost"].includes(phase) && (
        <UpdateScreen phase={phase} version={version} error={error} onClose={handleClose} />
      )}
    </form>
  );
}

/** Full-page screen over the whole app while the update runs, and with its outcome. */
function UpdateScreen({ phase, version, error, onClose }) {
  return (
    <div className="update-overlay" role="dialog" aria-modal="true" aria-labelledby="update-screen-title">
      <div className="update-screen card">
        {phase === "updating" && (
          <>
            <div className="spinner" aria-hidden="true" />
            <h2 id="update-screen-title">Aggiornamento in corso</h2>
            <p role="status">
              Dedalo sta installando la versione {version}. Ci vuole circa un minuto: non chiudere questa pagina.
            </p>
          </>
        )}
        {phase === "done" && (
          <>
            <h2 id="update-screen-title">Aggiornamento completato</h2>
            <p className="success" role="status">
              {DONE_MESSAGE}
            </p>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <div className="form-actions">
              <button type="button" onClick={onClose}>
                Chiudi Dedalo
              </button>
            </div>
          </>
        )}
        {phase === "closed" && (
          <>
            <h2 id="update-screen-title">Dedalo è chiuso</h2>
            <p role="status">Riaprilo dall'icona per usare la versione {version}. Puoi chiudere questa scheda del browser.</p>
          </>
        )}
        {phase === "lost" && (
          <>
            <h2 id="update-screen-title">Dedalo non risponde</h2>
            <p role="status">
              Dedalo si è chiuso durante l'aggiornamento. Attendi circa un minuto e riaprilo dall'icona: in Informazioni
              vedrai quale versione è installata.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
