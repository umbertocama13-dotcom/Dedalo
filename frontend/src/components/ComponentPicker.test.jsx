import { render, screen } from "@testing-library/react";
import { useState } from "react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import ComponentPicker from "./ComponentPicker.jsx";

const ASSETS = [
  { id: 2, parent_id: 1, asset_type: "line", code: "L1", name: "Linea 1", is_active: true },
  { id: 3, parent_id: 2, asset_type: "station", code: "ST10", name: "Assemblaggio", is_active: true },
];
const COMPONENTS = [
  { id: 1, asset_id: 5, asset_code: "ROB-10", code: "PINZA-10", name: "Pinza", is_active: true },
  { id: 4, asset_id: null, asset_code: null, code: "SENS-IND", name: "Sensore", is_active: false },
];

function renderPicker(overrides = {}) {
  const props = {
    assets: ASSETS,
    components: COMPONENTS,
    componentId: null,
    onChange: vi.fn(),
    onCreateAsset: vi.fn(),
    onCreateComponent: vi.fn(),
    ...overrides,
  };
  render(<ComponentPicker {...props} />);
  return props;
}

describe("ComponentPicker", () => {
  it("offers only active components, plus the one already linked", () => {
    renderPicker();
    expect(screen.queryByRole("option", { name: /SENS-IND/ })).not.toBeInTheDocument();
    expect(screen.getByRole("option", { name: "PINZA-10 · Pinza (ROB-10)" })).toBeInTheDocument();
  });

  it("guides station, then machine, then component, and selects the new component", async () => {
    const onChange = vi.fn();
    const onCreateComponent = vi.fn().mockResolvedValue({ id: 7 });
    // Like the knowledge base page: a created asset is added to the list the picker receives.
    function Harness() {
      const [assets, setAssets] = useState(ASSETS);
      async function onCreateAsset(asset) {
        const created = { ...asset, id: 9, is_active: true };
        setAssets((current) => [...current, created]);
        return created;
      }
      return (
        <ComponentPicker
          assets={assets}
          components={COMPONENTS}
          componentId={null}
          onChange={onChange}
          onCreateAsset={onCreateAsset}
          onCreateComponent={onCreateComponent}
        />
      );
    }
    render(<Harness />);

    await userEvent.click(screen.getByRole("button", { name: "Crea qui stazione, macchina o componente" }));
    expect(screen.getByRole("button", { name: "Avanti: crea il componente" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Stazione"), "ST10 · Assemblaggio");
    await userEvent.click(screen.getByRole("button", { name: "Nuova macchina in questa stazione" }));
    expect(screen.getByRole("button", { name: "Crea" })).toBeDisabled(); // code and name still empty
    await userEvent.type(screen.getByLabelText("Codice"), "PRS-10");
    await userEvent.type(screen.getByLabelText("Nome"), "Pressa");
    await userEvent.click(screen.getByRole("button", { name: "Crea" }));

    await userEvent.click(await screen.findByRole("button", { name: "Avanti: crea il componente" }));
    await userEvent.type(screen.getByLabelText("Codice"), "STAMPO-10");
    await userEvent.type(screen.getByLabelText("Nome"), "Stampo");
    await userEvent.click(screen.getByRole("button", { name: "Crea" }));

    expect(onCreateComponent).toHaveBeenCalledWith({ asset_id: 9, code: "STAMPO-10", name: "Stampo" });
    expect(onChange).toHaveBeenCalledWith(7);
    // Many simulated keystrokes: the default 5 s is too short when all test files run together.
  }, 20000);

  it("asks to set plant and line first when the line is missing", async () => {
    renderPicker({ assets: [] });
    await userEvent.click(screen.getByRole("button", { name: "Crea qui stazione, macchina o componente" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Imposta prima stabilimento e linea");
  });
});
