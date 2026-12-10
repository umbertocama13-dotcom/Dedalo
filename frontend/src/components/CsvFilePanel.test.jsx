import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import CsvFilePanel from "./CsvFilePanel.jsx";

const PREVIEW = {
  applied: false,
  to_create: 2,
  to_update: 1,
  unchanged: 0,
  errors: [],
  warnings: [{ line: 3, column: "nome", message: "la linea L01 cambia nome: «A» → «B»." }],
};

function renderPanel(onCheck, onImport = vi.fn()) {
  render(
    <CsvFilePanel title="CSV" downloads={[]} onCheck={onCheck} onImport={onImport} warningsTitle="Modifiche da confermare">
      <p>guida</p>
    </CsvFilePanel>,
  );
  return onImport;
}

async function chooseFile() {
  await userEvent.upload(screen.getByLabelText("File CSV da importare"), new File(["x"], "anagrafica.csv", { type: "text/csv" }));
}

describe("CsvFilePanel", () => {
  it("imports only after a check without errors, showing the changes to confirm", async () => {
    const onImport = renderPanel(vi.fn().mockResolvedValue(PREVIEW), vi.fn().mockResolvedValue({ ...PREVIEW, applied: true }));

    expect(screen.getByRole("button", { name: "Importa" })).toBeDisabled();
    await chooseFile();
    await userEvent.click(screen.getByRole("button", { name: "Controlla file" }));

    expect(await screen.findByText("Modifiche da confermare")).toBeInTheDocument();
    expect(screen.getByText(/cambia nome: «A» → «B»/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Importa" }));
    expect(onImport).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("status")).toHaveTextContent("2 nuovi, 1 modificati");
  });

  it("keeps the import disabled when the file has errors", async () => {
    const withErrors = { ...PREVIEW, errors: [{ line: 1, column: "L09", message: "la colonna non corrisponde all'anagrafica" }] };
    renderPanel(vi.fn().mockResolvedValue(withErrors));

    await chooseFile();
    await userEvent.click(screen.getByRole("button", { name: "Controlla file" }));

    expect(await screen.findByText(/non corrisponde all'anagrafica/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Importa" })).toBeDisabled();
  });
});
