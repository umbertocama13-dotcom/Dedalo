// Same limits as the backend (InstallationIn).
const MAX_CODE_LENGTH = 50;
const MAX_NAME_LENGTH = 150;

const FIELDS = [
  ["plant_code", "Codice stabilimento", MAX_CODE_LENGTH],
  ["plant_name", "Nome stabilimento", MAX_NAME_LENGTH],
  ["line_code", "Codice linea", MAX_CODE_LENGTH],
  ["line_name", "Nome linea", MAX_NAME_LENGTH],
];

/**
 * The four fields of plant and line, without a form of their own: used inside the
 * first-start form and inside InstallationForm.
 *
 * @param {{ values: Record<string, string>, onChange: (values: Record<string, string>) => void }} props
 */
export default function InstallationFields({ values, onChange }) {
  return (
    <fieldset className="installation-fields">
      <legend>Stabilimento e linea</legend>
      <p className="hint">
        Dedalo serve una sola linea produttiva. Stabilimento e linea non si possono cambiare dall'interfaccia: controlla
        codici e nomi prima di confermare.
      </p>
      {FIELDS.map(([field, label, maxLength]) => (
        <label key={field}>
          {label}
          <input
            required
            maxLength={maxLength}
            value={values[field]}
            onChange={(event) => onChange({ ...values, [field]: event.target.value })}
          />
        </label>
      ))}
    </fieldset>
  );
}
