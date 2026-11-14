import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import DiagnosticsTable from "./DiagnosticsTable.jsx";

const ROW = {
  family_id: null,
  cycle_phase_id: null,
  symptom_description: "La cella si ferma",
  affected_component: "Nastro",
  probable_cause: "Sensore sporco",
  recommended_solution: "Pulire",
  component_code: null,
};

describe("DiagnosticsTable", () => {
  it("marks drafts and offers Valida only for them", async () => {
    const onValidate = vi.fn();
    render(
      <DiagnosticsTable
        diagnostics={[{ ...ROW, id: 1, validation_status: "draft" }, { ...ROW, id: 2, validation_status: "validated" }]}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onValidate={onValidate}
        onHistory={vi.fn()}
      />,
    );

    expect(screen.getAllByText("in revisione")).toHaveLength(1);
    const buttons = screen.getAllByRole("button", { name: "Valida" });
    expect(buttons).toHaveLength(1);
    await userEvent.click(buttons[0]);
    expect(onValidate).toHaveBeenCalledWith(expect.objectContaining({ id: 1 }));
  });
});
