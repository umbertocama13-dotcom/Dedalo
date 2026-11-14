// Helpers on the flat asset list returned by GET /assets (plant > line > station > machine),
// shared by the chat, the knowledge base form and the plant registry page.

/** Assets of one type, optionally only the active ones, sorted by code. */
export function assetsOfType(assets, type, { activeOnly = false } = {}) {
  return assets
    .filter((asset) => asset.asset_type === type && (!activeOnly || asset.is_active))
    .sort((a, b) => a.code.localeCompare(b.code, "it"));
}

/** Direct children of an asset, optionally only the active ones, sorted by code. */
export function childrenOf(assets, parentId, { activeOnly = false } = {}) {
  return assets
    .filter((asset) => asset.parent_id === parentId && (!activeOnly || asset.is_active))
    .sort((a, b) => a.code.localeCompare(b.code, "it"));
}

/** "CODE · Name", the label used everywhere an asset or component is shown. */
export function assetLabel(item) {
  return `${item.code} · ${item.name}`;
}
