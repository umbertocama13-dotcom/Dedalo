import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { REGISTRY } from "../testing/registry.js";
import RegistryTree from "./RegistryTree.jsx";

function renderTree(callbacks = {}) {
  const props = {
    onCreateStation: vi.fn().mockResolvedValue(true),
    onSetStationActive: vi.fn().mockResolvedValue(true),
    onSaveComponent: vi.fn().mockResolvedValue(true),
    ...callbacks,
  };
  render(<RegistryTree registry={REGISTRY} line={REGISTRY.lines[0]} {...props} />);
  return props;
}

describe("RegistryTree", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows the stations of the line in flow order with their components", () => {
    renderTree();

    const rows = screen.getAllByText(/^ST0\d · /).map((element) => element.textContent);
    expect(rows).toEqual(["ST01 · Carico", "ST02 · Avvitatura"]);
    expect(screen.getByText("R20 · Robot avvitatore")).toBeInTheDocument();
  });

  it("creates a station only after the expert confirms it cannot change afterwards", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    const { onCreateStation } = renderTree();

    await userEvent.click(screen.getByRole("button", { name: "Nuova stazione" }));
    await userEvent.type(screen.getByLabelText(/Codice/), "ST03");
    await userEvent.type(screen.getByLabelText("Nome"), "Collaudo");
    await userEvent.type(screen.getByLabelText(/Ordine/), "30");
    await userEvent.click(screen.getByRole("button", { name: "Crea stazione" }));
    expect(onCreateStation).not.toHaveBeenCalled();
    expect(confirm.mock.calls[0][0]).toContain("non si potrà più modificare");

    await userEvent.click(screen.getByRole("button", { name: "Crea stazione" }));
    expect(onCreateStation).toHaveBeenCalledWith({ code: "ST03", name: "Collaudo", position: 30, line_id: 1 });
  });

  it("creates a component after confirmation, and edits only name, type and maker", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { onSaveComponent } = renderTree();

    await userEvent.click(screen.getAllByRole("button", { name: "Nuovo componente" })[0]);
    await userEvent.type(screen.getByLabelText(/Codice/), "NT10");
    await userEvent.type(screen.getByLabelText("Nome"), "Nastro");
    await userEvent.click(screen.getByRole("button", { name: "Crea componente" }));
    expect(onSaveComponent).toHaveBeenLastCalledWith({}, { code: "NT10", name: "Nastro", component_type: "", manufacturer_model: "", station_id: 11 });

    await userEvent.click(screen.getAllByRole("button", { name: "Modifica" })[1]);
    expect(screen.queryByLabelText(/Codice/)).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Costruttore/), "Fanuc M-20iD");
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));
    expect(onSaveComponent).toHaveBeenLastCalledWith(REGISTRY.components[1], {
      name: "Robot avvitatore",
      component_type: "robot",
      manufacturer_model: "Fanuc M-20iD",
      is_active: true,
    });
  });
});
