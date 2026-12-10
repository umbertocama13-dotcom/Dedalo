import { useState } from "react";

import LoginForm from "../components/LoginForm.jsx";
import { ApiError, getCurrentUser, login } from "../services/api.js";

/**
 * Login screen: authenticates, then hands the user (with role) to the App.
 *
 * After several failed attempts for a username the message warns about it; the next
 * successful login passes the number of failures to the App, which shows it once.
 *
 * @param {{ onLogin: (user: { id: number, username: string, role: string }, failedAttempts: number | null) => void }} props
 */
export default function LoginPage({ onLogin }) {
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(username, password) {
    setLoading(true);
    setError(null);
    try {
      const failedAttempts = await login(username, password);
      onLogin(await getCurrentUser(), failedAttempts);
    } catch (err) {
      const wrongCredentials = err instanceof ApiError && err.status === 400;
      let message = wrongCredentials ? "Username o password non corretti." : err.message;
      if (wrongCredentials && err.failedLoginAttempts) {
        message += ` Attenzione: sono stati effettuati ${err.failedLoginAttempts} tentativi di accesso non riusciti per questo utente.`;
      }
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-page">
      <LoginForm onSubmit={handleSubmit} error={error} loading={loading} />
    </main>
  );
}
