import { useEffect, useRef } from "react";

/**
 * Asked every time an expert saves a diagnostic: validate it now (the chat proposes it at
 * once) or leave it in review (a draft, invisible to operators until someone validates it).
 *
 * A native <dialog> shown as modal: it traps the focus and closes with Esc by itself.
 *
 * @param {{ onChoose: (status: "validated" | "draft") => void, onCancel: () => void }} props
 */
export default function ValidationDialog({ onChoose, onCancel }) {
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
      aria-labelledby="validation-title"
      onCancel={(event) => {
        event.preventDefault();
        onCancel();
      }}
    >
      <h3 id="validation-title">Convalidare la diagnosi?</h3>
      <p>
        <strong>Convalida subito</strong>: gli operatori la vedono da adesso in chat. <strong>Lascia in revisione</strong>:
        resta una bozza, non compare in chat finché un esperto non preme «Valida».
      </p>
      <div className="form-actions">
        <button type="button" onClick={() => onChoose("validated")}>
          Convalida subito
        </button>
        <button type="button" className="secondary" onClick={() => onChoose("draft")}>
          Lascia in revisione
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          Annulla
        </button>
      </div>
    </dialog>
  );
}
