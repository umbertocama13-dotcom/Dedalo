import { modelsOnLines, variantsOfModel } from "../utils/registry.js";

/**
 * Flags of a problem on models and variants. "TUTTI" = no model flagged: the problem applies to
 * every model, future ones included. A flag on the model name covers all its variants; a flag on
 * a variant covers only that one. Only models processed on the flagged lines are offered (every
 * line when none is flagged); models already flagged stay visible.
 *
 * @param {{
 *   registry: object,
 *   lineIds: number[],
 *   modelIds: number[],
 *   variantIds: number[],
 *   onChange: (flags: { modelIds: number[], variantIds: number[] }) => void,
 * }} props
 */
export default function ModelFlags({ registry, lineIds, modelIds, variantIds, onChange }) {
  const lines = lineIds.length > 0 ? lineIds : null;
  const offered = modelsOnLines(registry, lines);
  const flaggedElsewhere = registry.models.filter(
    (model) => !offered.includes(model) && (modelIds.includes(model.id) || registry.variants.some((v) => v.model_id === model.id && variantIds.includes(v.id))),
  );
  const all = modelIds.length === 0 && variantIds.length === 0;

  // With TUTTI every box looks checked: unchecking one keeps all the others, as it looks.
  function allExceptModel(modelId) {
    onChange({ modelIds: offered.filter((model) => model.id !== modelId).map((model) => model.id), variantIds: [] });
  }

  function allExceptVariant(variant) {
    const others = variantsOfModel(registry, variant.model_id, lines).filter((item) => item.id !== variant.id);
    onChange({
      modelIds: offered.filter((model) => model.id !== variant.model_id).map((model) => model.id),
      variantIds: others.map((item) => item.id),
    });
  }

  function toggleModel(modelId) {
    if (all) {
      allExceptModel(modelId);
    } else if (modelIds.includes(modelId)) {
      onChange({ modelIds: modelIds.filter((id) => id !== modelId), variantIds });
    } else {
      // The model covers its variants: their single flags would only repeat it.
      const own = new Set(registry.variants.filter((variant) => variant.model_id === modelId).map((variant) => variant.id));
      onChange({ modelIds: [...modelIds, modelId], variantIds: variantIds.filter((id) => !own.has(id)) });
    }
  }

  function toggleVariant(variant) {
    if (all) {
      allExceptVariant(variant);
      return;
    }
    const variantId = variant.id;
    const next = variantIds.includes(variantId) ? variantIds.filter((id) => id !== variantId) : [...variantIds, variantId];
    onChange({ modelIds, variantIds: next });
  }

  return (
    <fieldset className="flags">
      <legend>Modelli</legend>
      <label className="checkbox">
        <input type="checkbox" checked={all} disabled={all} onChange={() => onChange({ modelIds: [], variantIds: [] })} />
        TUTTI (anche i modelli futuri)
      </label>
      <p className="hint">Togli la spunta ai modelli o alle varianti a cui il problema non si applica.</p>
      <ul className="flag-tree">
        {[...offered, ...flaggedElsewhere].map((model) => {
          const modelFlagged = modelIds.includes(model.id);
          const variants = variantsOfModel(registry, model.id, lines).concat(
            registry.variants.filter((v) => v.model_id === model.id && variantIds.includes(v.id) && !variantsOfModel(registry, model.id, lines).includes(v)),
          );
          return (
            <li key={model.id}>
              <label className="checkbox">
                <input type="checkbox" checked={all || modelFlagged} onChange={() => toggleModel(model.id)} />
                {model.name} (tutte le varianti)
              </label>
              <ul>
                {variants.map((variant) => (
                  <li key={variant.id}>
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={all || modelFlagged || variantIds.includes(variant.id)}
                        disabled={modelFlagged}
                        onChange={() => toggleVariant(variant)}
                      />
                      {variant.code}
                    </label>
                  </li>
                ))}
              </ul>
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}
