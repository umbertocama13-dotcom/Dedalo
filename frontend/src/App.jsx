import { useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import LoginWarning from "./components/LoginWarning.jsx";
import AboutPage from "./pages/AboutPage.jsx";
import AssetsPage from "./pages/AssetsPage.jsx";
import CatalogPage from "./pages/CatalogPage.jsx";
import ChatPage from "./pages/ChatPage.jsx";
import KnowledgeBasePage from "./pages/KnowledgeBasePage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import PasswordPage from "./pages/PasswordPage.jsx";
import ReportPage from "./pages/ReportPage.jsx";
import SetupPage from "./pages/SetupPage.jsx";
import UsersPage from "./pages/UsersPage.jsx";
import { getCurrentUser, getSetupStatus, getToken, logout } from "./services/api.js";

/** Routing and session state: decides which page the user can see. */
export default function App() {
  const [user, setUser] = useState(null);
  // A token saved in this tab must be checked with the backend before choosing the page.
  const [checkingSession, setCheckingSession] = useState(() => getToken() !== null);
  // null while asking the backend whether this is a fresh installation without users.
  const [needsSetup, setNeedsSetup] = useState(null);
  const [sampleAvailable, setSampleAvailable] = useState(false);
  // Failed attempts that preceded the last login, shown once in a banner; null = nothing to show.
  const [loginWarning, setLoginWarning] = useState(null);

  useEffect(() => {
    getSetupStatus()
      .then((status) => {
        setNeedsSetup(status.needs_setup);
        setSampleAvailable(status.sample_diagnostics_available === true);
      })
      // Backend unreachable: go on to the login page, which shows the connection error.
      .catch(() => setNeedsSetup(false));
  }, []);

  useEffect(() => {
    if (getToken() === null) {
      return;
    }
    getCurrentUser()
      .then(setUser)
      .catch(() => logout())
      .finally(() => setCheckingSession(false));
  }, []);

  const handleLogout = useCallback(() => {
    logout();
    setUser(null);
    setLoginWarning(null);
  }, []);

  const handleLogin = useCallback((loggedUser, failedAttempts) => {
    setUser(loggedUser);
    setLoginWarning(failedAttempts);
  }, []);

  const handleSetupDone = useCallback((createdUser) => {
    setNeedsSetup(false);
    setUser(createdUser);
  }, []);

  if (checkingSession || needsSetup === null) {
    return <p className="loading-page">Avvio di Dedalo...</p>;
  }

  if (needsSetup) {
    return (
      <Routes>
          <Route
            path="/setup"
            element={<SetupPage
              sampleAvailable={sampleAvailable}
              onDone={handleSetupDone}
              onAlreadyConfigured={() => setNeedsSetup(false)}
            />}
          />
          <Route path="*" element={<Navigate to="/setup" replace />} />
      </Routes>
    );
  }

  // Hiding expert pages from operators is only a convenience: the backend rejects their requests anyway.
  function expertOnly(element) {
    if (!user) {
      return <Navigate to="/login" replace />;
    }
    return user.role === "expert" ? element : <Navigate to="/chat" replace />;
  }

  return (
    <>
      {user && loginWarning && <LoginWarning attempts={loginWarning} onClose={() => setLoginWarning(null)} />}
      <Routes>
        <Route path="/login" element={user ? <Navigate to="/chat" replace /> : <LoginPage onLogin={handleLogin} />} />
        <Route
          path="/chat"
          element={user ? <ChatPage user={user} onLogout={handleLogout} /> : <Navigate to="/login" replace />}
        />
        <Route path="/knowledge-base" element={expertOnly(<KnowledgeBasePage user={user} onLogout={handleLogout} />)} />
        <Route path="/users" element={expertOnly(<UsersPage user={user} onLogout={handleLogout} />)} />
        <Route path="/assets" element={expertOnly(<AssetsPage user={user} onLogout={handleLogout} />)} />
        <Route path="/catalog" element={expertOnly(<CatalogPage user={user} onLogout={handleLogout} />)} />
        <Route path="/reports" element={expertOnly(<ReportPage user={user} onLogout={handleLogout} />)} />
        <Route path="/about" element={user ? <AboutPage user={user} onLogout={handleLogout} /> : <Navigate to="/login" replace />} />
        <Route
          path="/password"
          element={user ? <PasswordPage user={user} onLogout={handleLogout} /> : <Navigate to="/login" replace />}
        />
        <Route path="*" element={<Navigate to={user ? "/chat" : "/login"} replace />} />
      </Routes>
    </>
  );
}
