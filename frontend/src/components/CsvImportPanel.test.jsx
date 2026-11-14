import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import CsvImportPanel from "./CsvImportPanel.jsx";

describe("CsvImportPanel", () => {
  it("shows near-duplicate warnings and still allows the import", async () => {
    const onCheck = vi.fn().mockResolvedValue({
      applied: false,
      to_create: 1,
      to_update: 0,
      unchanged: 0,
      errors: [],
      warnings: [{ line: 2, symptom: "Il nastro si ferma spesso", similar_to: "Il nastro si ferma", source: "diagnosis:7", similarity: 0.96 }],
    });
    const { container } = render(
      <CsvImportPanel families={[]} phasesByFamily={{}} onDownloadTemplate={vi.fn()} onExport={vi.fn()} onCheck={onCheck} onImport={vi.fn()} />,
    );

    await userEvent.upload(container.querySelector('input[type="file"]'), new File(["x"], "kb.csv", { type: "text/csv" }));
    await userEvent.click(screen.getByRole("button", { name: "Controlla file" }));

    expect(await screen.findByText(/somiglia a «Il nastro si ferma» \(diagnosi 7, 96%\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Importa" })).toBeEnabled();
  });
});
