import { useEffect, useRef } from "react";

/**
 * Asked before installing a version OLDER than the one in use: going back is allowed, but the
 * expert must read what can go wrong and confirm. The confirmation is recorded in the update
 * history of the PC.
 *
 * A native <dialog> shown as modal: it traps the focus and closes with Esc by itself.
 *
 * @param {{ installedVersion: string, version: string, onConfirm: () => void, onCancel: () => void }} props
 */
export default function DowngradeDialog({ installedVersion, version, onConfirm, onCancel }) {
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog.open) {
      return;
    }
    // jsdom (tests) may lack showModal: the dialog is then simply shown open, not modal.
    if (typeof dialog.showModal === "function") {
      dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className="validation-dialog"
      aria-labelledby="downgrade-title"
      onCancel={(event) => {
        event.preventDefault();
        onCancel();
      }}
    >
      <h3 id="downgrade-title">Tornare alla versione {version}?</h3>
      <p>
        La versione <strong>{version}</strong> è più vecchia di quella in uso (<strong>{installedVersion}</strong>). Prima di
        continuare, considera cosa può succedere:
      </p>
      <ul>
        <li>
          Se la versione in uso ha aggiornato la struttura del database, la versione {version} <strong>non si avvierà</strong>.
          I dati non vengono toccati: per usarla dovrai ripristinare la copia di sicurezza del database fatta prima
          dell'aggiornamento, <strong>perdendo quanto inserito dopo</strong>, oppure reinstallare la versione {installedVersion}.
        </li>
        <li>Le funzioni e le correzioni arrivate dopo la versione {version} non saranno più disponibili.</li>
        <li>
          L'operazione viene registrata nel registro degli aggiornamenti del PC, con il tuo nome utente, come ritorno a una
          versione precedente.
        </li>
      </ul>
      <p>Prima di confermare, fai una copia della cartella dei dati di Dedalo.</p>
      <div className="form-actions">
        <button type="button" className="danger" onClick={onConfirm}>
          Installa comunque la versione {version}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          Annulla
        </button>
      </div>
    </dialog>
  );
}
