import { useCallback, useEffect, useRef, useState } from "react";

import ChatInput from "../components/ChatInput.jsx";
import ChatMessageList from "../components/ChatMessageList.jsx";
import ContextSelector from "../components/ContextSelector.jsx";
import InstallationForm from "../components/InstallationForm.jsx";
import OutcomePanel from "../components/OutcomePanel.jsx";
import StationMachineSelector from "../components/StationMachineSelector.jsx";
import TopBar from "../components/TopBar.jsx";
import {
  ApiError,
  diagnose,
  getFamilies,
  getInstallation,
  getPhases,
  listAssets,
  saveOutcome,
  setInstallation,
} from "../services/api.js";
import { assetsOfType, childrenOf } from "../utils/assetTree.js";
import { newConversationId } from "../utils/conversationId.js";

// Same limit as the backend (DiagnosisRequest.messages).
const MAX_MESSAGES = 20;

/**
 * Diagnosis conversation: choose station and machine (required), the family ("all" by
 * default: only the generic diagnostics) and the phase if known, describe the symptom,
 * read the hypotheses and answer the follow-up questions.
 *
 * The chat stays blocked until plant and line of the installation are set: an expert sets
 * them here, an operator is told to ask one.
 *
 * The backend keeps no conversation state, so this page owns it: the messages sent to the
 * API and the hypotheses excluded by the operator's choices.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function ChatPage({ user, onLogout }) {
  const [families, setFamilies] = useState([]);
  const [phases, setPhases] = useState([]);
  const [familyId, setFamilyId] = useState(null);
  const [phaseId, setPhaseId] = useState(null);
  // null while loading; then { configured, plant, line }.
  const [installation, setInstallationState] = useState(null);
  const [installationError, setInstallationError] = useState(null);
  const [savingInstallation, setSavingInstallation] = useState(false);
  const [assets, setAssets] = useState([]);
  const [stationId, setStationId] = useState(null);
  const [machineId, setMachineId] = useState(null);
  // Displayed messages (operator bubbles, answers, errors).
  const [messages, setMessages] = useState([]);
  // Messages sent to the API: operator texts and model questions only.
  const [history, setHistory] = useState([]);
  const [excludedIds, setExcludedIds] = useState([]);
  // New id at every new conversation: the backend logs each conversation as one session.
  const [conversationId, setConversationId] = useState(newConversationId);
  const [outcome, setOutcome] = useState({ saved: null, saving: false, error: null });
  const [loading, setLoading] = useState(false);
  const nextMessageId = useRef(0);

  const addMessage = useCallback((message) => {
    nextMessageId.current += 1;
    const id = nextMessageId.current;
    setMessages((previous) => [...previous, { id, ...message }]);
  }, []);

  const handleApiError = useCallback(
    (error) => {
      // Expired or revoked session: back to the login screen.
      if (error instanceof ApiError && error.status === 401) {
        onLogout();
        return;
      }
      addMessage({ role: "error", text: error.message });
    },
    [addMessage, onLogout],
  );

  const resetConversation = useCallback(() => {
    setMessages([]);
    setHistory([]);
    setExcludedIds([]);
    setConversationId(newConversationId());
    setOutcome({ saved: null, saving: false, error: null });
  }, []);

  useEffect(() => {
    getFamilies().then(setFamilies).catch(handleApiError);
    getInstallation().then(setInstallationState).catch(handleApiError);
    listAssets().then(setAssets).catch(handleApiError);
  }, [handleApiError]);

  async function handleInstallation(values) {
    setSavingInstallation(true);
    setInstallationError(null);
    try {
      setInstallationState(await setInstallation(values));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        onLogout();
        return;
      }
      setInstallationError(error.message);
    } finally {
      setSavingInstallation(false);
    }
  }

  useEffect(() => {
    if (familyId === null) {
      return undefined;
    }
    let ignore = false;
    getPhases(familyId)
      .then((data) => {
        // Drop late answers if the family changed again before this request finished.
        if (!ignore) {
          setPhases(data);
        }
      })
      .catch(handleApiError);
    return () => {
      ignore = true;
    };
  }, [familyId, handleApiError]);

  // A different context is a different conversation: previous hypotheses would not apply.
  function handleFamilyChange(id) {
    setFamilyId(id);
    setPhaseId(null);
    setPhases([]);
    resetConversation();
  }

  function handlePhaseChange(id) {
    setPhaseId(id);
    resetConversation();
  }

  function handleStationChange(id) {
    setStationId(id);
    setMachineId(null);
    resetConversation();
  }

  function handleMachineChange(id) {
    setMachineId(id);
    resetConversation();
  }

  function contextLabel() {
    const machine = assets.find((item) => item.id === machineId);
    const family = families.find((item) => item.id === familyId);
    const phase = phases.find((item) => item.id === phaseId);
    const familyText = family ? family.family_name : "tutte le famiglie (diagnosi generiche)";
    const phaseText = phase ? `fase ${phase.phase_number} ${phase.phase_name}` : "fase non indicata";
    return `${machine.code} ${machine.name} · ${familyText} · ${phaseText}`;
  }

  async function runTurn(nextHistory, nextExcludedIds) {
    setLoading(true);
    try {
      const response = await diagnose({
        conversationId,
        familyId,
        cyclePhaseId: phaseId,
        stationId,
        machineId,
        messages: nextHistory,
        excludedIds: nextExcludedIds,
      });
      addMessage({ role: "assistant", response });
      // A model question joins the history, so the model knows what it already asked.
      if (response.follow_up?.type === "question") {
        setHistory([...nextHistory, { role: "assistant", content: response.follow_up.question }]);
      }
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading(false);
    }
  }

  function handleSend(text) {
    addMessage({ role: "operator", text, contextLabel: history.length === 0 ? contextLabel() : undefined });
    const nextHistory = [...history, { role: "operator", content: text }];
    setHistory(nextHistory);
    runTurn(nextHistory, excludedIds);
  }

  function handleSelect(label, idsToExclude) {
    addMessage({ role: "operator", text: `Scelta: ${label}` });
    const nextExcludedIds = [...new Set([...excludedIds, ...idsToExclude])];
    setExcludedIds(nextExcludedIds);
    runTurn(history, nextExcludedIds);
  }

  async function handleOutcome(values) {
    setOutcome((current) => ({ ...current, saving: true, error: null }));
    try {
      await saveOutcome(conversationId, values);
      setOutcome({ saved: values.outcome, saving: false, error: null });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        onLogout();
        return;
      }
      setOutcome((current) => ({ ...current, saving: false, error: error.message }));
    }
  }

  const lastAnswer = messages.findLast((message) => message.role === "assistant");
  const stations = assetsOfType(assets, "station", { activeOnly: true });
  const machines = stationId === null ? [] : childrenOf(assets, stationId, { activeOnly: true });
  const contextReady = installation?.configured === true && stationId !== null && machineId !== null;
  const conversationFull = history.length >= MAX_MESSAGES;
  let placeholder = "Descrivi il sintomo osservato...";
  if (!contextReady) {
    placeholder = "Seleziona prima stazione e macchina";
  } else if (conversationFull) {
    placeholder = "Conversazione troppo lunga: avviane una nuova";
  } else if (history.length > 0) {
    placeholder = "Rispondi o aggiungi dettagli sul sintomo...";
  }

  return (
    <div className="chat-page">
      <TopBar user={user} onLogout={onLogout} />

      {installation && !installation.configured && user.role === "expert" && (
        <InstallationForm saving={savingInstallation} error={installationError} onSubmit={handleInstallation} />
      )}
      {installation && !installation.configured && user.role !== "expert" && (
        <p className="error" role="alert">
          Stabilimento e linea di questa installazione non sono ancora impostati: chiedi a un esperto di farlo. Fino ad
          allora la diagnosi non è disponibile.
        </p>
      )}
      {installation?.configured && stations.length === 0 && (
        <p className="hint">
          Nessuna stazione è ancora configurata: {user.role === "expert" ? "creale nella pagina Impianti" : "chiedi a un esperto di crearle"}.
        </p>
      )}

      {installation?.configured && (
        <>
          <StationMachineSelector
            stations={stations}
            machines={machines}
            stationId={stationId}
            machineId={machineId}
            onStationChange={handleStationChange}
            onMachineChange={handleMachineChange}
          />
          <ContextSelector
            families={families}
            phases={phases}
            familyId={familyId}
            phaseId={phaseId}
            onFamilyChange={handleFamilyChange}
            onPhaseChange={handlePhaseChange}
            familyLabel="Famiglia di prodotto"
            familyPlaceholder="Tutte (solo diagnosi generiche)"
          />
        </>
      )}

      {messages.length > 0 && (
        <div className="conversation-actions">
          <button type="button" className="secondary" onClick={resetConversation} disabled={loading}>
            Nuova conversazione
          </button>
        </div>
      )}

      <ChatMessageList messages={messages} loading={loading} onSelect={handleSelect} />

      {lastAnswer && !loading && (
        <OutcomePanel
          key={lastAnswer.id}
          hypotheses={lastAnswer.response.hypotheses}
          saved={outcome.saved}
          saving={outcome.saving}
          error={outcome.error}
          onSave={handleOutcome}
        />
      )}

      <ChatInput onSend={handleSend} disabled={!contextReady || loading || conversationFull} placeholder={placeholder} />
    </div>
  );
}
