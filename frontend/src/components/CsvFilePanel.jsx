import { useState } from "react";

/**
 * CSV panel shared by the registry and the knowledge base: downloads, check of a file
 * (preview, nothing saved) and import. "Importa" is enabled only after a check without errors
 * of the same file. Warnings never block: they list the changes to confirm (registry) or the
 * very similar descriptions (problems).
 *
 * @param {{
 *   title: string,
 *   children?: React.ReactNode,
 *   downloads: Array<{ label: string, onClick: () => Promise<void> }>,
 *   onCheck: (file: File) => Promise<object>,
 *   onImport: (file: File) => Promise<object>,
 *   warningsTitle: string,
 * }} props
 */
export default function CsvFilePanel({ title, children, downloads, onCheck, onImport, warningsTitle }) {
  const [file, setFile] = useState(null);
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  async function run(action) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
    } catch (error) {
      // An import rejected for errors carries its report: show the errors, not only a generic message.
      if (Array.isArray(error.detail?.errors)) {
        setReport(error.detail);
      }
      setMessage({ type: "error", text: error.message });
    } finally {
      setBusy(false);
    }
  }

  function handleFileChange(event) {
    setFile(event.target.files[0] ?? null);
    setReport(null);
    setMessage(null);
  }

  async function importFile() {
    const result = await onImport(file);
    setReport(result);
    setMessage({ type: "success", text: `Import completato: ${result.to_create} nuovi, ${result.to_update} modificati.` });
  }

  const checkedWithoutErrors = report !== null && !report.applied && report.errors.length === 0;
  const hasChanges = checkedWithoutErrors && report.to_create + report.to_update > 0;

  return (
    <section className="card csv-panel">
      <h2>{title}</h2>
      {children}
      <div className="csv-actions">
        {downloads.map((download) => (
          <button key={download.label} type="button" className="secondary" disabled={busy} onClick={() => run(download.onClick)}>
            {download.label}
          </button>
        ))}
      </div>

      <label>
        File CSV da importare
        <input type="file" accept=".csv,text/csv" onChange={handleFileChange} disabled={busy} />
      </label>
      <div className="csv-actions">
        <button type="button" disabled={!file || busy} onClick={() => run(async () => setReport(await onCheck(file)))}>
          Controlla file
        </button>
        <button type="button" disabled={!hasChanges || busy} onClick={() => run(importFile)}>
          Importa
        </button>
      </div>

      {message && (
        <p className={message.type} role={message.type === "error" ? "alert" : "status"}>
          {message.text}
        </p>
      )}
      {report && <ImportReport report={report} warningsTitle={warningsTitle} />}
    </section>
  );
}

function IssueList({ issues, className }) {
  return (
    <ul className={className}>
      {issues.map((issue) => (
        <li key={`${issue.line}-${issue.column}-${issue.message}`}>
          Riga {issue.line}
          {issue.column && (
            <>
              , <code>{issue.column}</code>
            </>
          )}
          : {issue.message}
        </li>
      ))}
    </ul>
  );
}

function ImportReport({ report, warningsTitle }) {
  return (
    <div className="import-report">
      <p>
        {report.applied ? "Salvato" : "Anteprima, nulla è stato salvato"}: <strong>{report.to_create}</strong> da aggiungere,{" "}
        <strong>{report.to_update}</strong> da modificare, <strong>{report.unchanged}</strong> invariati.
      </p>
      {report.errors.length > 0 && (
        <>
          <p className="error">
            {report.errors.length === 1 ? "1 errore" : `${report.errors.length} errori`}: correggi il file e controllalo di nuovo.
            Nessuna riga viene salvata finché c'è un errore.
          </p>
          <IssueList issues={report.errors} className="report-errors" />
        </>
      )}
      {report.warnings.length > 0 && (
        <>
          <p className="hint">{warningsTitle}</p>
          <IssueList issues={report.warnings} className="report-warnings" />
        </>
      )}
    </div>
  );
}
