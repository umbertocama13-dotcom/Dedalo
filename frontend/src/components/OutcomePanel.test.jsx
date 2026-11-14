import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import OutcomePanel from "./OutcomePanel.jsx";

const HYPOTHESES = [
  { diagnostic_id: 26, affected_component: "Nastro pallet", symptom_description: "La cella non completa il ciclo" },
  { diagnostic_id: 27, affected_component: "Barriera", symptom_description: "La cella non completa il ciclo" },
];

describe("OutcomePanel", () => {
  it("sends the chosen hypothesis and the note with 'resolved'", async () => {
    const onSave = vi.fn();
    render(<OutcomePanel hypotheses={HYPOTHESES} saved={null} saving={false} error={null} onSave={onSave} />);

    await userEvent.selectOptions(screen.getByLabelText("Ipotesi che ha risolto"), "Barriera — La cella non completa il ciclo");
    await userEvent.type(screen.getByLabelText("Nota (facoltativa)"), "  pulita la fotocellula ");
    await userEvent.click(screen.getByRole("button", { name: "Risolto con questa ipotesi" }));

    expect(onSave).toHaveBeenCalledWith({ outcome: "resolved", resolved_diagnostic_id: 27, note: "pulita la fotocellula" });
  });

  it("offers only 'not resolved' and 'expert' when there were no hypotheses", async () => {
    const onSave = vi.fn();
    render(<OutcomePanel hypotheses={[]} saved="escalated" saving={false} error={null} onSave={onSave} />);

    expect(screen.queryByRole("button", { name: "Risolto con questa ipotesi" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Non risolto" }));
    expect(onSave).toHaveBeenCalledWith({ outcome: "not_resolved", note: null });
    expect(screen.getByRole("status")).toHaveTextContent("Esperto chiamato");
  });
});
