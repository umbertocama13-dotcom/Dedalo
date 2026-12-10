import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { REGISTRY } from "../testing/registry.js";
import ProblemForm from "./ProblemForm.jsx";

function renderForm(initial = {}) {
  const onSubmit = vi.fn();
  render(<ProblemForm initial={initial} registry={REGISTRY} saving={false} error={null} onSubmit={onSubmit} onCancel={vi.fn()} />);
  return onSubmit;
}

describe("ProblemForm", () => {
  it("collects the problem, its causes and the solutions of each cause, in order", async () => {
    const onSubmit = renderForm();

    await userEvent.type(screen.getByLabelText(/Problema riscontrato/), "Il robot non posiziona il pezzo");
    await userEvent.type(screen.getByLabelText("Causa 1"), "Pezzo preso male");
    await userEvent.type(screen.getByLabelText("Soluzione 1.1"), "Regolare la stazione precedente");
    await userEvent.click(screen.getByRole("button", { name: "+ Aggiungi una soluzione a questa causa" }));
    await userEvent.type(screen.getByLabelText("Soluzione 1.2"), "Serrare le chele");
    await userEvent.click(screen.getByRole("button", { name: "+ Aggiungi una causa" }));
    await userEvent.type(screen.getByLabelText("Causa 2"), "Centraggio sbagliato");
    await userEvent.type(screen.getByLabelText("Soluzione 2.1"), "Verificare i centraggi");
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));

    expect(onSubmit).toHaveBeenCalledWith({
      description: "Il robot non posiziona il pezzo",
      causes: [
        { description: "Pezzo preso male", solutions: [{ description: "Regolare la stazione precedente" }, { description: "Serrare le chele" }] },
        { description: "Centraggio sbagliato", solutions: [{ description: "Verificare i centraggi" }] },
      ],
      // Nothing flagged: every line, every model.
      line_ids: [],
      component_ids: [],
      model_ids: [],
      variant_ids: [],
    });
  });

  it("offers components only under a flagged line, and removes them with their line", async () => {
    const onSubmit = renderForm({ description: "P", causes: [{ description: "C", solutions: [{ description: "S" }] }] });

    expect(screen.queryByRole("checkbox", { name: "R20 · Robot avvitatore" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: "L01 · Assemblaggio" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "R20 · Robot avvitatore" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "L02 · Lavorazioni" }));
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ line_ids: [1, 2], component_ids: [121] });

    await userEvent.click(screen.getByRole("checkbox", { name: "L01 · Assemblaggio" }));
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));
    expect(onSubmit.mock.calls[1][0]).toMatchObject({ line_ids: [2], component_ids: [] });
  });

  it("flags every component of a station with one click", async () => {
    const onSubmit = renderForm({ description: "P", causes: [{ description: "C", solutions: [{ description: "S" }] }], line_ids: [1] });

    await userEvent.click(screen.getAllByRole("button", { name: "spunta tutta la stazione" })[1]);
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));

    expect(onSubmit.mock.calls[0][0].component_ids).toEqual([121]);
  });

  it("offers only the models of the flagged lines; unchecking one under TUTTI keeps the others", async () => {
    const onSubmit = renderForm({ description: "P", causes: [{ description: "C", solutions: [{ description: "S" }] }], line_ids: [2] });

    expect(screen.getByRole("checkbox", { name: /TUTTI/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Albero A20 (tutte le varianti)" })).toBeChecked();
    // On L02 only M-4501 of Motore 4500 is processed.
    expect(screen.queryByRole("checkbox", { name: "M-4500" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("checkbox", { name: "Albero A20 (tutte le varianti)" }));
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));

    expect(onSubmit.mock.calls[0][0]).toMatchObject({ model_ids: [100], variant_ids: [] });
    expect(screen.getByRole("checkbox", { name: /TUTTI/ })).not.toBeChecked();
  });

  it("flags a single variant, and the model name covers all its variants", async () => {
    const onSubmit = renderForm({
      description: "P",
      causes: [{ description: "C", solutions: [{ description: "S" }] }],
      variant_ids: [102],
    });

    expect(screen.getByRole("checkbox", { name: "M-4501" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "M-4500" })).not.toBeChecked();
    await userEvent.click(screen.getByRole("checkbox", { name: "Motore 4500 (tutte le varianti)" }));
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));

    expect(onSubmit.mock.calls[0][0]).toMatchObject({ model_ids: [100], variant_ids: [] });
    expect(screen.getByRole("checkbox", { name: "M-4500" })).toBeDisabled();
  });
});
