import { useEffect, useState } from "react";

import TopBar from "../components/TopBar.jsx";
import UpdatePanel from "../components/UpdatePanel.jsx";
import { getAbout, shutdownApp } from "../services/api.js";

/**
 * Version of the program, "Chiudi Dedalo" (desktop app in the browser) and, for experts,
 * the update from file (Linux package).
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function AboutPage({ user, onLogout }) {
  const [about, setAbout] = useState(null);
  const [error, setError] = useState(null);
  const [closed, setClosed] = useState(false);

  useEffect(() => {
    getAbout()
      .then(setAbout)
      .catch((err) => setError(err.message));
  }, []);

  async function handleShutdown() {
    if (!window.confirm("Chiudere Dedalo? Per usarlo di nuovo dovrai riaprirlo dall'icona.")) {
      return;
    }
    try {
      await shutdownApp();
      setClosed(true);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="kb-page">
      <TopBar user={user} onLogout={onLogout} />
      <main className="kb-content">
        <section className="card">
          <h2>Informazioni</h2>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {about && (
            <p>
              Dedalo, versione <strong>{about.version}</strong>
            </p>
          )}
          {closed ? (
            <p className="success" role="status">
              Dedalo è stato chiuso: puoi chiudere questa scheda del browser.
            </p>
          ) : (
            about?.can_shutdown && (
              <div className="form-actions">
                <button type="button" className="secondary" onClick={handleShutdown}>
                  Chiudi Dedalo
                </button>
              </div>
            )
          )}
        </section>
        {about?.can_update && user.role === "expert" && !closed && (
          <section className="card">
            <UpdatePanel onLogout={onLogout} />
          </section>
        )}
      </main>
    </div>
  );
}
