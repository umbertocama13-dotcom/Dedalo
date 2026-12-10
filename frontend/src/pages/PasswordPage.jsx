import { useState } from "react";

import PasswordForm from "../components/PasswordForm.jsx";
import TopBar from "../components/TopBar.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import { changePassword } from "../services/api.js";

/**
 * Every user can change their own password here; the current one is asked again.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function PasswordPage({ user, onLogout }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);
  // Changing the key empties the form after a successful change.
  const [formKey, setFormKey] = useState(0);
  const guarded = useAuthGuard(onLogout);

  async function handleSubmit({ currentPassword, newPassword }) {
    setSaving(true);
    setError(null);
    setDone(false);
    try {
      await guarded(changePassword)(currentPassword, newPassword);
      setDone(true);
      setFormKey((key) => key + 1);
    } catch (err) {
      setError(err.status === 400 && err.message === "Current password is wrong" ? "La password attuale non è corretta." : err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />
      <main className="kb-content">
        <section className="card">
          <PasswordForm key={formKey} askCurrent title="Cambia la tua password" saving={saving} error={error} onSubmit={handleSubmit} />
          {done && (
            <p className="success" role="status">
              Password cambiata. Usala dal prossimo accesso.
            </p>
          )}
        </section>
      </main>
    </div>
  );
}
