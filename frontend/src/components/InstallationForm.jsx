import { useState } from "react";

import InstallationFields from "./InstallationFields.jsx";

/**
 * One-time screen of an installation created before plant and line existed. It only
 * collects input: the page decides what saving means.
 *
 * @param {{ saving: boolean, error: string | null, onSubmit: (installation: object) => void }} props
 */
export default function InstallationForm({ saving, error, onSubmit }) {
  const [values, setValues] = useState({ plant_code: "", plant_name: "", line_code: "", line_name: "" });

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit(values);
  }

  return (
    <form className="card kb-form" onSubmit={handleSubmit}>
      <h2>Imposta stabilimento e linea</h2>
      <p>La diagnosi resta bloccata finché stabilimento e linea di questa installazione non sono impostati.</p>
      <InstallationFields values={values} onChange={setValues} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        <button type="submit" disabled={saving}>
          {saving ? "Salvataggio..." : "Conferma"}
        </button>
      </div>
    </form>
  );
}
