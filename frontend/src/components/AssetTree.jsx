import { assetLabel, childrenOf } from "../utils/assetTree.js";

function Inactive({ item }) {
  return item.is_active ? null : <span className="badge inactive">disattivato</span>;
}

/**
 * Read-only tree of the line: stations > machines > components, then the generic components.
 * Inactive items are shown greyed, because sessions and diagnostics may still refer to them.
 *
 * @param {{
 *   line: object,
 *   assets: Array<object>,
 *   components: Array<object>,
 *   onEditAsset: (asset: object) => void,
 *   onEditComponent: (component: object) => void,
 * }} props
 */
export default function AssetTree({ line, assets, components, onEditAsset, onEditComponent }) {
  const stations = childrenOf(assets, line.id);
  const generic = components.filter((component) => component.asset_id === null);

  function componentItem(component) {
    return (
      <li key={`c${component.id}`} className={component.is_active ? "" : "inactive-item"}>
        <span>{assetLabel(component)}</span> <Inactive item={component} />
        <button type="button" className="link-button" onClick={() => onEditComponent(component)}>
          Modifica
        </button>
      </li>
    );
  }

  return (
    <div className="asset-tree">
      {stations.length === 0 && <p className="hint">Nessuna stazione: creane una con «Nuova stazione».</p>}
      <ul>
        {stations.map((station) => (
          <li key={station.id} className={station.is_active ? "" : "inactive-item"}>
            <strong>{assetLabel(station)}</strong> <Inactive item={station} />
            <button type="button" className="link-button" onClick={() => onEditAsset(station)}>
              Modifica
            </button>
            <ul>
              {childrenOf(assets, station.id).map((machine) => (
                <li key={machine.id} className={machine.is_active ? "" : "inactive-item"}>
                  <span>{assetLabel(machine)}</span> <Inactive item={machine} />
                  <button type="button" className="link-button" onClick={() => onEditAsset(machine)}>
                    Modifica
                  </button>
                  <ul>{components.filter((component) => component.asset_id === machine.id).map(componentItem)}</ul>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
      {generic.length > 0 && (
        <>
          <h4>Componenti generici (validi per più macchine)</h4>
          <ul>{generic.map(componentItem)}</ul>
        </>
      )}
    </div>
  );
}
