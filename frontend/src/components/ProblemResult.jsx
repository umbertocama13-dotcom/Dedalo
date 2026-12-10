import ChoiceOptions from "./ChoiceOptions.jsx";

// Percentages are whole numbers: 0 means "less than 1%", not "impossible".
function formatProbability(probability) {
  return probability === 0 ? "<1%" : `${probability}%`;
}

/**
 * Renders one answer of the chat, choosing the view from `response.status`: the problems
 * found, each with its causes (most often resolving first) and their solutions.
 *
 * @param {{ response: object, interactive: boolean, onSelect: (label: string, excludedIds: number[]) => void }} props
 */
export default function ProblemResult({ response, interactive, onSelect }) {
  switch (response.status) {
    case "hypotheses":
      return <Hypotheses response={response} interactive={interactive} onSelect={onSelect} />;
    case "no_match":
      return (
        <div className="result no-match">
          <strong>Nessun dato disponibile</strong>
          <p>
            La knowledge base non contiene un problema compatibile con questa descrizione per la linea e il contesto
            selezionati. Nessuna procedura viene suggerita: contatta un tecnico specializzato.
          </p>
          <ModeNote response={response} />
        </div>
      );
    default:
      // An unknown status must never be displayed as a diagnosis.
      return <div className="result unknown">Risposta non riconosciuta (stato: {response.status}). Aggiorna l'applicazione.</div>;
  }
}

function Hypotheses({ response, interactive, onSelect }) {
  const { hypotheses, confidence, follow_up: followUp, unknown_probability: unknownProbability } = response;

  return (
    <div className="result">
      {confidence === "low" ? (
        <div className="uncertain">
          <strong>Nessuna corrispondenza sicura</strong>
          <p>Questi problemi sono solo simili a quanto descritto: verificali con attenzione oppure aggiungi dettagli.</p>
        </div>
      ) : (
        <strong>{hypotheses.length === 1 ? "1 problema trovato" : `${hypotheses.length} problemi, in ordine di probabilità stimata`}</strong>
      )}

      <ol className="hypotheses">
        {hypotheses.map((hypothesis) => (
          <li key={hypothesis.problem_id} className="hypothesis">
            <div className="hypothesis-header">
              <span className="component">{hypothesis.description}</span>
            </div>
            <ProbabilityBar value={hypothesis.probability} />
            <ol className="causes">
              {hypothesis.causes.map((cause) => (
                <li key={cause.position} className="cause">
                  <p>
                    <strong>Causa {cause.position}:</strong> {cause.description}
                    {cause.resolved_count > 0 && (
                      <span className="badge">
                        ha risolto {cause.resolved_count === 1 ? "1 volta" : `${cause.resolved_count} volte`}
                      </span>
                    )}
                  </p>
                  <ol className="solutions">
                    {cause.solutions.map((solution) => (
                      <li key={solution.position}>{solution.description}</li>
                    ))}
                  </ol>
                </li>
              ))}
            </ol>
          </li>
        ))}
      </ol>

      {typeof unknownProbability === "number" && (
        <div className="unknown-share">
          <span>Nessuno di questi problemi</span>
          <ProbabilityBar value={unknownProbability} muted />
        </div>
      )}
      <p className="hint">
        Probabilità stimate dalla somiglianza con i problemi registrati. Le cause sono in ordine di quante volte hanno
        risolto il problema, poi nell'ordine scritto dall'esperto.
      </p>

      {followUp && <ChoiceOptions followUp={followUp} disabled={!interactive} onSelect={onSelect} />}
      <ModeNote response={response} />
    </div>
  );
}

function ProbabilityBar({ value, muted = false }) {
  return (
    <div className="probability" role="img" aria-label={`Probabilità stimata ${formatProbability(value)}`}>
      <div className="probability-track">
        <div className={`probability-fill${muted ? " muted" : ""}`} style={{ width: `${value}%` }} />
      </div>
      <span className="probability-value">{formatProbability(value)}</span>
    </div>
  );
}

function ModeNote({ response }) {
  if (response.mode === "llm") {
    return <p className="hint">Conversazione guidata dall'assistente AI: problemi, cause e soluzioni vengono sempre dalla knowledge base.</p>;
  }
  if (response.ai_fallback) {
    return <p className="hint">Assistente AI non disponibile: risposta calcolata in modalità offline.</p>;
  }
  return <p className="hint">Modalità offline: nessun testo lascia la macchina.</p>;
}
