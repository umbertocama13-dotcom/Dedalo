import { useEffect, useState } from "react";

import PasswordForm from "../components/PasswordForm.jsx";
import TopBar from "../components/TopBar.jsx";
import UserForm from "../components/UserForm.jsx";
import UsersTable from "../components/UsersTable.jsx";
import { useAuthGuard } from "../hooks/useAuthGuard.js";
import { createUser, listUsers, resetUserPassword, setUserActive } from "../services/api.js";

/**
 * Expert screen: list users, create operator or expert accounts, reset passwords,
 * deactivate and reactivate accounts.
 * Hiding it from operators is only a convenience: the backend checks the role on every request.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function UsersPage({ user, onLogout }) {
  const [users, setUsers] = useState([]);
  const [error, setError] = useState(null);
  const [formError, setFormError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState(null);
  // Changing the key remounts the form, which clears its fields after a successful creation.
  const [formKey, setFormKey] = useState(0);
  // User whose password is being reset, or null.
  const [resetting, setResetting] = useState(null);
  const [resetError, setResetError] = useState(null);
  const guarded = useAuthGuard(onLogout);

  useEffect(() => {
    let ignore = false;
    guarded(listUsers)()
      .then((rows) => {
        if (!ignore) {
          setUsers(rows);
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
  }, [guarded, formKey]);

  async function handleCreate(values) {
    setSaving(true);
    setFormError(null);
    setMessage(null);
    try {
      const created = await guarded(createUser)(values);
      setMessage(`Utente «${created.username}» creato: comunicagli username e password.`);
      setFormKey((key) => key + 1);
    } catch (err) {
      setFormError(err.status === 409 ? "Questo username esiste già." : err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleActive(target) {
    setError(null);
    setMessage(null);
    if (target.is_active && !window.confirm(`Disattivare «${target.username}»? Non potrà più accedere finché non verrà riattivato.`)) {
      return;
    }
    try {
      await guarded(setUserActive)(target.id, !target.is_active);
      setMessage(`Utente «${target.username}» ${target.is_active ? "disattivato" : "riattivato"}.`);
      setFormKey((key) => key + 1);
    } catch (err) {
      setError(err.status === 409 ? "Non puoi disattivare il tuo account né l'ultimo esperto attivo." : err.message);
    }
  }

  async function handleReset({ newPassword }) {
    setSaving(true);
    setResetError(null);
    try {
      await guarded(resetUserPassword)(resetting.id, newPassword);
      setMessage(`Password di «${resetting.username}» reimpostata: comunicagliela.`);
      setResetting(null);
    } catch (err) {
      setResetError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />
      <main className="kb-content">
        <section className="card">
          <h2>Utenti</h2>
          <UserForm key={formKey} saving={saving} error={formError} onSubmit={handleCreate} />
          {message && (
            <p className="success" role="status">
              {message}
            </p>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {resetting && (
            <PasswordForm
              key={resetting.id}
              askCurrent={false}
              title={`Nuova password per «${resetting.username}»`}
              saving={saving}
              error={resetError}
              onSubmit={handleReset}
              onCancel={() => setResetting(null)}
            />
          )}
          <UsersTable
            users={users}
            currentUserId={user.id}
            onToggleActive={handleToggleActive}
            onResetPassword={(target) => {
              setResetError(null);
              setResetting(target);
            }}
          />
        </section>
      </main>
    </div>
  );
}
