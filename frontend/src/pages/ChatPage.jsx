import { useCallback, useEffect, useRef, useState } from "react";

import ChatContextSelector from "../components/ChatContextSelector.jsx";
import ChatInput from "../components/ChatInput.jsx";
import ChatMessageList from "../components/ChatMessageList.jsx";
import ProblemOutcomePanel from "../components/ProblemOutcomePanel.jsx";
import TopBar from "../components/TopBar.jsx";
import { ApiError, chat, getRegistry, saveChatOutcome } from "../services/api.js";
import { newConversationId } from "../utils/conversationId.js";
import { rememberLineId, rememberedLineId } from "../utils/lineMemory.js";
import { codeLabel } from "../utils/registry.js";

// Same limit as the backend (ChatRequest.messages).
const MAX_MESSAGES = 20;

/**
 * Chat of the operator: the line of the workstation (chosen once, remembered on this PC),
 * optionally component, model and variant, then the description of the problem. The answer
 * lists the problems found with their causes and solutions; the outcome says which worked.
 *
 * The backend keeps no conversation state, so this page owns it: the messages sent to the
 * API and the problems excluded by the operator's choices.
 *
 * @param {{ user: { username: string, role: string }, onLogout: () => void }} props
 */
export default function ChatPage({ user, onLogout }) {
  // null while loading.
  const [registry, setRegistry] = useState(null);
  const [lineId, setLineId] = useState(null);
  const [componentId, setComponentId] = useState(null);
  const [modelId, setModelId] = useState(null);
  const [variantId, setVariantId] = useState(null);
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
    getRegistry()
      .then((loaded) => {
        setRegistry(loaded);
        // The remembered line is used only if it still exists and is active.
        const remembered = rememberedLineId();
        if (loaded.lines.some((line) => line.id === remembered && line.is_active)) {
          setLineId(remembered);
        }
      })
      .catch(handleApiError);
  }, [handleApiError]);

  // A different context is a different conversation: previous problems would not apply.
  function handleLineChange(id) {
    setLineId(id);
    rememberLineId(id);
    setComponentId(null);
    setModelId(null);
    setVariantId(null);
    resetConversation();
  }

  function handleComponentChange(id) {
    setComponentId(id);
    resetConversation();
  }

  function handleModelChange(id) {
    setModelId(id);
    setVariantId(null);
    resetConversation();
  }

  function handleVariantChange(id) {
    setVariantId(id);
    resetConversation();
  }

  function contextLabel() {
    const line = registry.lines.find((item) => item.id === lineId);
    const component = registry.components.find((item) => item.id === componentId);
    const model = registry.models.find((item) => item.id === modelId);
    const variant = registry.variants.find((item) => item.id === variantId);
    const parts = [codeLabel(line), component ? codeLabel(component) : "componente non indicato"];
    parts.push(model ? `${model.name}${variant ? ` ${variant.code}` : ""}` : "modello non indicato");
    return parts.join(" · ");
  }

  async function runTurn(nextHistory, nextExcludedIds) {
    setLoading(true);
    try {
      const response = await chat({
        conversationId,
        lineId,
        componentId,
        modelId,
        variantId,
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
      await saveChatOutcome(conversationId, values);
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
  const noLines = registry !== null && !registry.lines.some((line) => line.is_active);
  const conversationFull = history.length >= MAX_MESSAGES;
  let placeholder = "Descrivi il problema osservato...";
  if (lineId === null) {
    placeholder = "Scegli prima la linea della postazione";
  } else if (conversationFull) {
    placeholder = "Conversazione troppo lunga: avviane una nuova";
  } else if (history.length > 0) {
    placeholder = "Rispondi o aggiungi dettagli sul problema...";
  }

  return (
    <div className="chat-page">
      <TopBar user={user} onLogout={onLogout} />

      {noLines && (
        <p className="hint" role="alert">
          Nessuna linea è ancora configurata:{" "}
          {user.role === "expert" ? "creala nella pagina Anagrafica." : "chiedi a un esperto di crearla."}
        </p>
      )}

      {registry && !noLines && (
        <>
          <ChatContextSelector
            registry={registry}
            lineId={lineId}
            componentId={componentId}
            modelId={modelId}
            variantId={variantId}
            onLineChange={handleLineChange}
            onComponentChange={handleComponentChange}
            onModelChange={handleModelChange}
            onVariantChange={handleVariantChange}
          />
          {lineId !== null && <p className="hint context-hint">La linea resta impostata su questo PC finché non la cambi.</p>}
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
        <ProblemOutcomePanel
          key={lastAnswer.id}
          hypotheses={lastAnswer.response.hypotheses}
          saved={outcome.saved}
          saving={outcome.saving}
          error={outcome.error}
          onSave={handleOutcome}
        />
      )}

      <ChatInput onSend={handleSend} disabled={lineId === null || loading || conversationFull} placeholder={placeholder} />
    </div>
  );
}
