import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import StationMachineSelector from "./StationMachineSelector.jsx";

const STATIONS = [{ id: 3, code: "ST10", name: "Assemblaggio" }];
const MACHINES = [{ id: 5, code: "ROB-10", name: "Robot" }];

describe("StationMachineSelector", () => {
  it("keeps the machine disabled until a station is chosen", () => {
    render(
      <StationMachineSelector stations={STATIONS} machines={[]} stationId={null} machineId={null} onStationChange={vi.fn()} onMachineChange={vi.fn()} />,
    );

    expect(screen.getByLabelText("Macchina")).toBeDisabled();
    expect(screen.getByRole("option", { name: "Scegli prima la stazione" })).toBeInTheDocument();
  });

  it("reports numeric ids, and null for the empty choice", async () => {
    const onStationChange = vi.fn();
    const onMachineChange = vi.fn();
    render(
      <StationMachineSelector stations={STATIONS} machines={MACHINES} stationId={3} machineId={null} onStationChange={onStationChange} onMachineChange={onMachineChange} />,
    );

    await userEvent.selectOptions(screen.getByLabelText("Macchina"), "ROB-10 · Robot");
    await userEvent.selectOptions(screen.getByLabelText("Stazione"), "Seleziona...");

    expect(onMachineChange).toHaveBeenCalledWith(5);
    expect(onStationChange).toHaveBeenCalledWith(null);
  });
});
