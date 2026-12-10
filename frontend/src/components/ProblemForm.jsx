import { useState } from "react";

import LineComponentFlags from "./LineComponentFlags.jsx";
import ModelFlags from "./ModelFlags.jsx";

// Same limits as the backend (ProblemIn).
const MAX_PROBLEM_LENGTH = 500;
const MAX_TEXT_LENGTH = 10000;
const MAX_CAUSES = 30;
const MAX_SOLUTIONS = 30;

function emptyCause() {
  return { description: "", solutions: [{ description: "" }] };
}

/**
 * Create or edit form of a problem, in the order the expert thinks about it: the problem, its
 * causes (one per row), the solutions of each cause, then where it can happen (lines and
 * components, models and variants). It only collects input: the page decides what saving means.
 * Cause numbers are their order here; the backend renumbers them on every save.
 *
 * @param {{
 *   initial: object,
 *   registry: object,
 *   saving: boolean,
 *   error: string | null,
 *   onSubmit: (problem: object) => void,
 *   onCancel: () => void,
 * }} props
 */
export default function ProblemForm({ initial, registry, saving, error, onSubmit, onCancel }) {
  const [description, setDescription] = useState(initial.description ?? "");
  const [causes, setCauses] = useState(
    initial.causes?.length ? initial.causes.map((cause) => ({ description: cause.description, solutions: cause.solutions.map((s) => ({ description: s.description })) })) : [emptyCause()],
  );
  const [lineIds, setLineIds] = useState(initial.line_ids ?? []);
  const [componentIds, setComponentIds] = useState(initial.component_ids ?? []);
  const [modelIds, setModelIds] = useState(initial.model_ids ?? []);
  const [variantIds, setVariantIds] = useState(initial.variant_ids ?? []);

  function updateCause(index, changes) {
    setCauses((current) => current.map((cause, i) => (i === index ? { ...cause, ...changes } : cause)));
  }

  function updateSolution(causeIndex, solutionIndex, text) {
    updateCause(causeIndex, {
      solutions: causes[causeIndex].solutions.map((solution, i) => (i === solutionIndex ? { description: text } : solution)),
    });
  }

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit({
      description,
      causes,
      line_ids: lineIds,
      component_ids: componentIds,
      model_ids: modelIds,
      variant_ids: variantIds,
    });
  }

  return (
    <form className="kb-form problem-form" onSubmit={handleSubmit}>
      <h3>{initial.id ? `Modifica problema ${initial.id}` : "Nuovo problema"}</h3>

      <label>
        Problema riscontrato (con le parole dell'operatore)
        <textarea required rows={2} maxLength={MAX_PROBLEM_LENGTH} value={description} onChange={(event) => setDescription(event.target.value)} />
      </label>

      <ol className="cause-editor">
        {causes.map((cause, causeIndex) => (
          // The index is the identity of a row being edited: causes have no id before saving.
          <li key={causeIndex} className="cause-row">
            <div className="section-header">
              <label className="grow">
                Causa {causeIndex + 1}
                <textarea
                  required
                  rows={2}
                  maxLength={MAX_TEXT_LENGTH}
                  value={cause.description}
                  onChange={(event) => updateCause(causeIndex, { description: event.target.value })}
                />
              </label>
              {causes.length > 1 && (
                <button type="button" className="danger" onClick={() => setCauses(causes.filter((_, i) => i !== causeIndex))}>
                  Togli causa
                </button>
              )}
            </div>
            <ol className="solution-editor">
              {cause.solutions.map((solution, solutionIndex) => (
                      <li key={solutionIndex} className="section-header">
                  <label className="grow">
                    Soluzione {causeIndex + 1}.{solutionIndex + 1}
                    <textarea
                      required
                      rows={2}
                      maxLength={MAX_TEXT_LENGTH}
                      value={solution.description}
                      onChange={(event) => updateSolution(causeIndex, solutionIndex, event.target.value)}
                    />
                  </label>
                  {cause.solutions.length > 1 && (
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => updateCause(causeIndex, { solutions: cause.solutions.filter((_, i) => i !== solutionIndex) })}
                    >
                      Togli
                    </button>
                  )}
                </li>
              ))}
            </ol>
            <button
              type="button"
              className="link-button"
              disabled={cause.solutions.length >= MAX_SOLUTIONS}
              onClick={() => updateCause(causeIndex, { solutions: [...cause.solutions, { description: "" }] })}
            >
              + Aggiungi una soluzione a questa causa
            </button>
          </li>
        ))}
      </ol>
      <button type="button" className="secondary" disabled={causes.length >= MAX_CAUSES} onClick={() => setCauses([...causes, emptyCause()])}>
        + Aggiungi una causa
      </button>

      <LineComponentFlags
        registry={registry}
        lineIds={lineIds}
        componentIds={componentIds}
        onChange={(flags) => {
          setLineIds(flags.lineIds);
          setComponentIds(flags.componentIds);
        }}
      />
      <ModelFlags
        registry={registry}
        lineIds={lineIds}
        modelIds={modelIds}
        variantIds={variantIds}
        onChange={(flags) => {
          setModelIds(flags.modelIds);
          setVariantIds(flags.variantIds);
        }}
      />

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        <button type="submit" disabled={saving}>
          {saving ? "Salvataggio..." : "Salva"}
        </button>
        <button type="button" className="secondary" onClick={onCancel} disabled={saving}>
          Annulla
        </button>
      </div>
    </form>
  );
}
