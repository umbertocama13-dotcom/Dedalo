import { assetLabel } from "../utils/assetTree.js";

// <select> values are always strings: convert back to numeric ids (or null for "not selected").
function toId(value) {
  return value === "" ? null : Number(value);
}

/**
 * Station and machine pickers of the chat: the machine list shows only the machines of the
 * chosen station. Both are required before the operator can describe the symptom.
 *
 * @param {{
 *   stations: Array<object>,
 *   machines: Array<object>,
 *   stationId: number | null,
 *   machineId: number | null,
 *   onStationChange: (id: number | null) => void,
 *   onMachineChange: (id: number | null) => void,
 * }} props
 */
export default function StationMachineSelector({
  stations,
  machines,
  stationId,
  machineId,
  onStationChange,
  onMachineChange,
}) {
  return (
    <div className="context-selector">
      <label>
        Stazione
        <select value={stationId ?? ""} onChange={(event) => onStationChange(toId(event.target.value))}>
          <option value="">Seleziona...</option>
          {stations.map((station) => (
            <option key={station.id} value={station.id}>
              {assetLabel(station)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Macchina
        <select
          value={machineId ?? ""}
          onChange={(event) => onMachineChange(toId(event.target.value))}
          disabled={stationId === null}
        >
          <option value="">{stationId === null ? "Scegli prima la stazione" : "Seleziona..."}</option>
          {machines.map((machine) => (
            <option key={machine.id} value={machine.id}>
              {assetLabel(machine)}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
