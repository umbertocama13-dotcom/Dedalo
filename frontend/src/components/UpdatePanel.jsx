import { useEffect, useRef, useState } from "react";

import { getUpdateStatus, startUpdate } from "../services/api.js";

const POLL_MS = 2000;

/**
 * "Aggiorna da file": the customer picks the .deb and its signature, Dedalo checks them,
 * the system asks for the administrator password and installs. Dedalo closes itself when
 * the installation starts, so after "installing" a lost connection means it worked.
 *
 * @param {{ onLogout: () => void }} props
 */
export default function UpdatePanel({ onLogout }) {
  const [packageFile, setPackageFile] = useState(null);
  const [signatureFile, setSignatureFile] = useState(null);
  const [phase, setPhase] = useState("idle"); // idle | sending | waiting | installing | closed
  const [error, setError] = useState(null);
  const [version, setVersion] = useState(null);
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
        } else if (status.state === "installing") {
          setPhase("installing");
        }
      } catch (err) {
        clearInterval(timer.current);
        if (err.status === 401) {
          onLogout();
          return;
        }
        // Dedalo is gone: the installation took over (or the password was never given).
        setPhase((current) => (current === "installing" ? "closed" : current));
      }
    }, POLL_MS);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError(null);
    setPhase("sending");
    try {
      const started = await startUpdate(packageFile, signatureFile);
      setVersion(started.version);
      setPhase("waiting");
      poll();
    } catch (err) {
      setPhase("idle");
      setError(err.message);
    }
  }

  const busy = phase !== "idle";
  return (
    <form className="kb-form" onSubmit={handleSubmit}>
      <h3>Aggiorna da file</h3>
      <p className="hint">
        Scegli i due file ricevuti dal fornitore: il pacchetto <code>dedalo_….deb</code> e la firma (<code>.sig</code>). I tuoi
        dati non vengono toccati: al riavvio Dedalo li aggiorna da solo, dopo aver fatto una copia del database.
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
      {phase === "installing" && (
        <p role="status">Installazione della versione {version} in corso: Dedalo si sta chiudendo. Riaprilo dall'icona quando finisce.</p>
      )}
      {phase === "closed" && (
        <p className="success" role="status">
          Dedalo si è chiuso per l'installazione. Quando è finita (circa un minuto), riaprilo dall'icona: la nuova versione
          aggiornerà i dati e si avvierà.
        </p>
      )}
      <div className="form-actions">
        <button type="submit" disabled={busy || !packageFile || !signatureFile}>
          Installa l'aggiornamento
        </button>
      </div>
    </form>
  );
}
