import { useState } from "react";

// Same rules as the backend (PasswordChangeIn / PasswordResetIn).
const MIN_PASSWORD_LENGTH = 8;

/**
 * New password typed twice, optionally with the current one (when users change their own).
 * It only collects input: the caller saves.
 *
 * @param {{
 *   askCurrent: boolean,
 *   title: string,
 *   saving: boolean,
 *   error: string | null,
 *   onSubmit: (values: { currentPassword?: string, newPassword: string }) => void,
 *   onCancel?: () => void,
 * }} props
 */
export default function PasswordForm({ askCurrent, title, saving, error, onSubmit, onCancel }) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [mismatch, setMismatch] = useState(false);

  function handleSubmit(event) {
    event.preventDefault();
    if (newPassword !== confirmation) {
      setMismatch(true);
      return;
    }
    setMismatch(false);
    onSubmit(askCurrent ? { currentPassword, newPassword } : { newPassword });
  }

  return (
    <form className="kb-form" onSubmit={handleSubmit}>
      <h3>{title}</h3>
      {askCurrent && (
        <label>
          Password attuale
          <input
            type="password"
            required
            maxLength={128}
            value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
            autoComplete="current-password"
          />
        </label>
      )}
      <label>
        Nuova password (almeno {MIN_PASSWORD_LENGTH} caratteri)
        <input
          type="password"
          required
          minLength={MIN_PASSWORD_LENGTH}
          maxLength={128}
          value={newPassword}
          onChange={(event) => setNewPassword(event.target.value)}
          autoComplete="new-password"
        />
      </label>
      <label>
        Ripeti la nuova password
        <input
          type="password"
          required
          value={confirmation}
          onChange={(event) => setConfirmation(event.target.value)}
          autoComplete="new-password"
        />
      </label>
      {(mismatch || error) && (
        <p className="error" role="alert">
          {mismatch ? "Le due password non coincidono." : error}
        </p>
      )}
      <div className="form-actions">
        <button type="submit" disabled={saving}>
          {saving ? "Salvataggio..." : "Salva password"}
        </button>
        {onCancel && (
          <button type="button" className="secondary" onClick={onCancel} disabled={saving}>
            Annulla
          </button>
        )}
      </div>
    </form>
  );
}
