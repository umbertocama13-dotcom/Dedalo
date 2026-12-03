# Dedalo 3.0 — Anagrafica unica e problemi con cause e soluzioni

Piano del 26/11/2026, da confermare prima di modificare il codice. Branch: `feature/anagrafica-problemi`.
Le scelte vengono dalle risposte alle domande; i punti ancora aperti sono nella **sezione 10**.

## 0. In sintesi

| Oggi (2.1) | Dalla 3.0 |
|---|---|
| Pagine *Impianti* e *Catalogo* separate | Una pagina **Anagrafica** |
| Stabilimento > una linea fissa > stazione > macchina > componente | Stabilimento (solo intestazione) > **più linee** > stazione > componente |
| Famiglie di prodotto e fasi | **Modelli** (nome) con **varianti** (codice), collegate alle linee |
| Diagnosi = sintomo + una causa + una soluzione | **Problema** > più **cause** > più **soluzioni** per causa |
| Validità per famiglia/fase e un componente | **Flag** su linee, componenti, modelli e varianti |
| Chat: famiglia, fase, stazione, macchina | Chat: **linea** (ricordata), componente, modello, variante (facoltativi) |

I dati attuali sono prove: la migrazione alla 3.0 li cancella, tranne utenti e stabilimento (punto 1.3). Al loro posto: nuovi dati fittizi (sezione 7).

## 1. Database (migrazioni `0007_registry_problems` e `0008`)

**Variazione decisa alla tappa 1 (approccio "expand, then contract").** La migrazione è divisa in due:

- la **0007** (fatta) aggiunge solo le tabelle nuove, accanto alle vecchie;
- la **0008** (tappa 6, fatta) crea il **nuovo registro delle ricerche** (`chat_sessions`, `chat_turns`, `chat_usage_counters`) accanto al vecchio, così i report attuali continuano a funzionare;
- una **revisione finale** (tappa di pulizia, dopo l'interfaccia) cancellerà tutte le tabelle vecchie.

Il motivo: cancellando subito famiglie, diagnosi e impianti, chat, knowledge base, report e quasi tutti i test smetterebbero di funzionare fino alla tappa 6-7, e non si potrebbe verificare niente nel frattempo. Il risultato finale per chi aggiorna dalla 2.1 non cambia, perché 0007 e 0008 vengono eseguite una dopo l'altra.

Conseguenze:
- la vecchia tabella `components` è rinominata `legacy_components`, perché il nome serve alla nuova anagrafica. Ho aggiornato di conseguenza 2 repository, 4 test e `seed.sql`;
- la tabella delle linee si chiama **`production_lines`**: `lines` è una parola riservata di MySQL. Primo tentativo fallito: il test è andato in errore su `SHOW CREATE TABLE lines`.

### 1.1 Anagrafica

| Tabella | Colonne principali | Regole |
|---|---|---|
| `plant` | `code`, `name` | Una sola riga. Solo intestazione: app, export CSV. Modificabile dall'esperto. |
| `production_lines` | `code`, `name`, `is_active` | `code` unico. Codice e nome modificabili **solo dall'app**; il CSV può cambiare il nome (con avviso). |
| `stations` | `line_id`, `code`, `name`, `position`, `is_active` | `code` unico **dentro la linea** (ST01 su L01 e su L02). Dopo l'inserimento **nulla si modifica** (conferma all'inserimento); si può solo disattivare. |
| `components` | `line_id`, `station_id`, `code`, `name`, `component_type`, `manufacturer_model`, `is_active` | `code` unico **dentro la linea** (R10 su L01 e su L02). Codice e stazione non modificabili (conferma all'inserimento); nome, tipo e costruttore/modello sì. |
| `product_models` | `name`, `is_active` | Il nome comune (es. "Motore 4500"). Unico. |
| `model_variants` | `model_id`, `code`, `is_active` | `code` unico in tutto lo stabilimento (es. M-4500). |
| `line_variants` | `line_id`, `variant_id` | Quali varianti passano su quale linea. |

Niente si cancella: si disattiva (come oggi), perché ricerche e problemi continuano a puntare agli elementi.

### 1.2 Knowledge base

| Tabella | Colonne principali |
|---|---|
| `problems` | `id`, `description`, `validation_status` (draft/validated), `created_by`, `updated_by`, date |
| `problem_causes` | `problem_id`, `position` (1, 2, 3…), `text` |
| `cause_solutions` | `cause_id`, `position`, `text` |
| `problem_lines` / `problem_components` / `problem_models` / `problem_variants` | i flag |
| `problems_history` | una copia completa del problema (testi + flag, in JSON) a ogni modifica, come oggi |

### 1.3 Registro delle ricerche

`diagnosis_sessions`, `diagnosis_turns` e `usage_counters` vengono ricreate con: linea, componente, modello, variante, problema risolto, **numero della causa** e **numero della soluzione** che hanno risolto.

La migrazione **cancella**: diagnosi e storico, famiglie, fasi, stazioni, macchine, componenti, registro delle ricerche e contatori. **Conserva** utenti e stabilimento (copiato dalla vecchia riga `plant`). Sul desktop la copia di sicurezza del database viene fatta prima, come per ogni migrazione.

## 2. Quando un problema vale (filtro della chat)

Un problema è proposto all'operatore se vale per **tutte** le condizioni:

- **Linea**: nessuna linea spuntata (= tutte), oppure la linea dell'operatore è spuntata.
- **Componente** (solo se l'operatore lo sceglie): il problema non ha componenti spuntati su quella linea (= tutta la linea, anche componenti futuri), oppure quel componente è spuntato.
- **Modello / variante** (solo se l'operatore li sceglie): nessun modello né variante spuntati (= tutti); altrimenti
  - con una **variante** scelta: è spuntata la variante oppure il suo modello (nome);
  - con solo il **modello** scelto: è spuntato il modello oppure almeno una sua variante.
- Solo problemi **validati**.

Regole di inserimento (valgono per app e CSV): un componente spuntato con la sua linea non spuntata è un **errore**. Nessun flag sulle stazioni: nel modulo la stazione raggruppa i componenti, con un pulsante "spunta tutti i componenti della stazione". "TUTTI" i modelli nel modulo = nessun modello spuntato.

Queste regole sono logica pura: test senza database, scritti **prima** del codice (TDD), partendo dai casi limite.

## 3. Ordine dei risultati

- **Problemi**: per somiglianza tra il testo dell'operatore e la descrizione del problema (embedding, come oggi), con la percentuale.
- **Cause, dentro un problema**: per numero di volte in cui hanno **risolto** (registro + contatori); a parità o senza dati, nell'ordine in cui sono scritte.
- **Soluzioni**: nell'ordine in cui sono scritte.
- Con **Risolto** l'operatore indica quale causa e quale soluzione hanno funzionato.
- Statistiche legate a **id del problema + numero della causa** (vedi 10.1).

Solo la descrizione del problema viene confrontata con il testo dell'operatore (come oggi il sintomo). Domanda di scelta e assistente AI restano, adattati ai problemi.

## 4. CSV dell'anagrafica (un solo file, solo esperti)

```
tipo;linea;stazione;componente;variante;nome;ordine;tipo_componente;costruttore_modello;L01;L02
LINEA;L01;;;;Linea Assemblaggio 1;;;;;
STAZIONE;L01;ST01;;;Avvitatura motore;10;;;;
COMPONENTE;L01;ST01;R10;;Robot avvitatore;;robot;Fanuc M-20iD;;
VARIANTE;;;;M-4500;Motore 4500;;;;1;0
```

- Le righe `VARIANTE` hanno come `nome` il nome del modello e una colonna per linea (1/0): su quali linee passa.
- Il codice è la chiave: un codice nuovo **aggiunge**; uno esistente con dati diversi **modifica**, e l'anteprima mostra un **avviso** con vecchio → nuovo valore prima di confermare.
- Modificabili da CSV: nome della linea, nome/tipo/costruttore del componente, modello di appartenenza e linee di una variante.
- **Errori** (file rifiutato): stazione esistente con nome o ordine diversi, componente spostato di stazione, codici ripetuti, riferimenti a linee o stazioni assenti.
- Il CSV **non cancella e non disattiva** nulla.
- Stesse regole dell'import di oggi: anteprima, un errore blocca tutto, `;` o `,`, UTF-8 o CSV di Excel.

## 5. CSV dei problemi (solo esperti)

Il tuo formato:

```
id problema;descrizione problema;Causa 1;Soluzione 11;Soluzione 12;Causa 2;Soluzione 21;L01;L02;L01 – ST01 – R10;L01 – ST02 – R20;Motore 4500;Motore 4500 – M-4500
```

- **Cause e soluzioni si leggono per posizione**: ogni "Soluzione" appartiene alla "Causa" più vicina alla sua sinistra. Numero di cause e soluzioni libero.
- **Soluzione con la sua causa vuota** = errore. Causa senza soluzioni = errore. Almeno una causa.
- **id vuoto** = nuovo problema; **id esistente** = il problema viene **sostituito per intero** (testo, cause, soluzioni, flag).
- **Colonne dei flag**, riconosciute confrontandole con l'anagrafica:
  - `L01` = linea;
  - `L01 – ST01 – R10` = componente (linea, stazione e componente devono corrispondere all'anagrafica: **vince l'anagrafica**, il file viene rifiutato);
  - `Motore 4500` = modello (tutte le varianti);
  - `Motore 4500 – M-4500` = variante.
  - Accettato anche il trattino semplice con spazi (` - `). Un'intestazione che non corrisponde a nulla dell'anagrafica è un errore.
  - Celle: `1`, `0` o vuota (= 0). Colonne assenti = 0.
- Il **modello da scaricare** contiene già tutte le colonne di linee, componenti, modelli e varianti attivi, più una riga di esempio.
- Le righe importate entrano **in bozza**, come oggi.

## 6. Interfaccia

- **Prima configurazione**: esperto e stabilimento (le linee si creano nell'Anagrafica). Desktop: casella "carica i dati di esempio".
- **Anagrafica** (solo esperti): stabilimento; albero linee > stazioni > componenti; modelli > varianti con le linee; conferma all'inserimento di stazioni e componenti ("non potrai più modificare…"); import/export del CSV dell'anagrafica.
- **Knowledge base** (solo esperti): elenco dei problemi; modulo nell'ordine che hai chiesto: problema → cause (una per riga) → soluzioni per causa → flag su linee/componenti (albero) → modelli e varianti (solo quelli delle linee spuntate, o di tutte se nessuna è spuntata, con "TUTTI"). Bozza/convalida, storico, controllo dei duplicati e import/export del CSV dei problemi come oggi.
- **Chat**: la linea si sceglie all'apertura ed è **ricordata** (vedi 10.2), sempre visibile e cambiabile; poi componente (raggruppati per stazione), modello, variante, tutti facoltativi. Risultato: problemi con percentuale, cause ordinate con le loro soluzioni. **Risolto** → scelta di causa e soluzione.
- **Report**: ricerche senza risposta, problemi più usati, cause e soluzioni che hanno risolto, conteggi per linea.
- Spariscono le pagine **Impianti** e **Catalogo**.

## 7. Dati fittizi

Sostituiscono `seed_catalog.sql` e `sample_diagnostics.csv`, nel nuovo formato (gli stessi due CSV dell'import, così fanno anche da esempio):

- stabilimento di prova; **3 linee**, 4-5 stazioni ciascuna, circa 15 componenti (robot, avvitatori, presse, nastri), con **codici ripetuti tra linee** (ST01, R10) per provare le regole;
- **3 modelli** con 2-3 varianti ciascuno, su linee diverse;
- circa **20 problemi** con 1-3 cause e 1-3 soluzioni per causa, compreso il tuo esempio del robot. Alcuni generali (nessun flag), altri limitati a una linea, a un componente o a un modello/variante.

Le frasi di prova del controllo di qualità del matching e la fixture di calibrazione vengono riscritte su questi dati.

## 8. Tappe (dal basso verso l'alto)

Ogni tappa finisce con i test che passano, su MySQL e SQLite. Proposta: un commit per tappa, che ti chiedo ogni volta.

1. ✅ **Migrazione 0007** + test (database vuoto, da 2.1 con dati, adozione di un database v2 legacy, regole dei vincoli). La 0008, che cancella le tabelle vecchie, si fa alle tappe 6-7.
2. ✅ **Regole di applicabilità e ordinamento delle cause**: logica pura, test prima (TDD). `app/services/problem_scope.py`, `app/services/cause_ranking.py`.
3. ✅ **Anagrafica**: repository, servizi, API, controlli (codici, unicità per linea, campi non modificabili, disattivazione). API sotto `/registry` (le vecchie `/assets` e `/components` restano fino alla tappa 9).
4. ✅ **Problemi**: repository, servizi, API sotto `/problems` (crea, sostituisci, convalida, storico, elimina). Rimandati: il controllo dei duplicati, che serve all'import CSV (tappa 5), e "crea problema da questa ricerca", che dipende dal nuovo registro delle ricerche (tappe 6-7).
5. ✅ **CSV anagrafica e CSV problemi**: lettura e controlli (test prima sui casi limite), anteprima e import. Lettura pura in `registry_csv.py` e `problems_csv.py`, confronto con il database in `registry_import_service.py` e `problem_import_service.py`. API: `/registry/export`, `/registry/import`, `/problems/export`, `/problems/import-template`, `/problems/import`. Soluzioni con numeri a due cifre esportate come `Soluzione 1.11`, per non confondere causa 1/soluzione 11 con causa 11/soluzione 1.
6. ✅ **Chat**: candidati, matching, ordine, domanda di scelta, assistente AI, registro con causa e soluzione. Nuovo indirizzo `POST /chat` ed esito `POST /chat/sessions/{id}/outcome`; la vecchia `/diagnosis` resta finché l'interfaccia non passa alla nuova chat.
7. ✅ **Report** sul nuovo registro: elenco, export ed eliminazione delle ricerche (`/chat/sessions...`), ricerche senza risposta e indicatori d'uso (`/chat/reports/...`) con problemi, cause e soluzioni che hanno risolto e conteggi per linea, "crea problema da questa ricerca" (`POST /problems?source_conversation_id=`). La 0008 (mai installata) è stata corretta: i contatori tengono anche il numero della soluzione. Gli **script di calibrazione** sono spostati alla tappa 8, perché dipendono dalla fixture delle frasi di prova, che va riscritta sui nuovi dati fittizi.
8. ✅ **Prima configurazione**, dati fittizi, fixture delle frasi di prova e script di calibrazione sui problemi.
   - Dati fittizi: `database/sample_registry.csv` (3 linee, 11 stazioni, 13 componenti, 3 modelli, 5 varianti) e `database/sample_problems.csv` (20 problemi, compreso l'esempio del robot), caricati dalla prima configurazione con gli stessi import dell'esperto e poi convalidati. Inclusi nei pacchetti Linux e Windows.
   - La prima configurazione salva lo stabilimento nella nuova anagrafica; accetta ancora la linea per la schermata 2.x.
   - Frasi di prova: `tests/fixtures/problem_queries.json` (34 parafrasi, 8 senza risposta, 4 negazioni). Misura con il modello vero (03/12/2026): giusto tra i primi 3 in 34/34, primo in 33/34, nessuna frase estranea "sicura", negazioni 3/4. **Limite noto**: "la macchina si avvia regolarmente" propone come ipotesi incerta "la macchina non si avvia" (0,62): segnato nella fixture con `known_limit`, il test lo salta. Da riportare nella documentazione.
   - `evaluate_matching.py` lavora sui problemi con lo stesso filtro della chat, di default su un database SQLite temporaneo con i dati fittizi (`--database` per MySQL, `--sqlite` per un'installazione desktop). `export_calibration_fixture.py` legge il nuovo registro e l'export `dedalo_ricerche.csv`; le frasi usano i codici.
9. ✅ **Frontend**: `services/api.js` → componenti → pagine Anagrafica, Knowledge base, Chat, Report → menu. Nuovi: `RegistryPage`, `RegistryLines`, `RegistryTree`, `RegistryModels`, `ProblemForm` con `LineComponentFlags` e `ModelFlags`, `ProblemsTable`, `ProblemHistoryPanel`, `CsvFilePanel` (comune ai due CSV), `ChatContextSelector`, `ProblemResult`, `ProblemOutcomePanel`, `ChatUsageSummary`, `ChatSessionList`, `utils/registry.js`, `utils/lineMemory.js` (linea ricordata nel browser del PC). Riscritte: Chat, Knowledge base, Report, prima configurazione (solo stabilimento). Menu: Diagnosi, Knowledge base, Anagrafica, Report, Utenti.
9b. ✅ **Pulizia** (aggiunta alla tappa 6; fatta il 03/12/2026 con il permesso dell'utente, 74 file e la cartella `database/sqlite/` eliminati, migrazione `0009_drop_v2`, tolta la correzione da `.env` di stabilimento e linea): revisione che cancella le tabelle vecchie; eliminazione del codice, delle API e dei test di famiglie, fasi, impianti, diagnosi e vecchio registro (**elenco dei file da approvare prima**). Inoltre: `MatchCandidate` passa da `diagnostic_id`/`symptom_description` a nomi generici; `ChatMessage` esce da `schemas/diagnosis.py`; `llm_advisor_service` parla di problemi e cause invece che di diagnosi.
10. ✅ **Documentazione** (README, workflow_sviluppo parte *Dedalo 3.0*, DEPLOY, guide di build, modello di intervista, `.env.example`; corretto anche il README sui log dell'app Linux): README, workflow_sviluppo (decisioni, alternative scartate), DEPLOY, guida CSV, modello di intervista.
11. **Versione 3.0.0**, costruzione del pacchetto, firma, e **prova vera dell'aggiornamento da file** sulla 2.1.0 installata sul tuo PC.

## 9. File eliminati (tappa 9b)

Elenco ricavato dal codice il 03/12/2026: per ogni file vecchio è stato verificato che nessun file della 3.0 lo usi più, se non tramite collegamenti che la pulizia stessa toglie.

**Backend – codice (27)**
- `app/routes/`: assets, catalog, diagnosis, knowledge_base, reports
- `app/schemas/`: assets, catalog, diagnosis (prima `ChatMessage` passa in `schemas/chat.py`), knowledge_base, reports, sessions
- `app/services/`: asset_service, catalog_service, component_service, consultation_log_service, diagnosis_service, import_service, installation_service, knowledge_base_service, report_service
- `app/repositories/`: assets_repository, catalog_repository, components_repository, diagnostics_repository, history_repository, reports_repository, sessions_repository

**Backend – test (15)**: test_assets, test_catalog_service, test_consultation_log, test_database, test_diagnosis_service, test_history_validation, test_import_service, test_knowledge_base_service, test_model_quality, test_reports, test_routes_diagnosis, test_routes_knowledge_base, test_schemas, test_users_and_catalog (i test di utenti e login passano in un nuovo `test_users.py`, con quelli sugli username di test_database), `fixtures/operator_queries.json`.

**Database (4 + cartella)**: `database/schema.sql`, `database/sqlite/schema.sql` (e la cartella `sqlite/`), `database/seed_catalog.sql`, `database/sample_diagnostics.csv`.

**Frontend (28)**
- `components/`: AssetForm, AssetTree, ComponentForm, ComponentPicker (+test), ContextSelector, CsvGuide, CsvImportPanel (+test), DiagnosisResult, DiagnosticForm, DiagnosticsTable (+test), FamilyForm, HistoryPanel, InstallationFields, InstallationForm, OutcomePanel (+test), PhaseForm, SessionList, StationMachineSelector (+test), UsageSummary
- `pages/`: AssetsPage, CatalogPage
- `utils/`: assetTree (+test)

**Modifiche senza eliminazioni**: migrazione 0009 che cancella le tabelle 2.x; `MatchCandidate` con nomi generici; `llm_advisor_service` e `disambiguation_service` sui problemi; prima configurazione senza linea; `seed.sql` ridotto ai due utenti di sviluppo; `main.py`, `conftest.py`, `config.py`, pacchetti desktop, `docker-compose.yml`, `.env.example` (mai `.env`); `api.js` senza le funzioni vecchie; adattati test_app, test_rbac (sui problemi), test_setup_and_users, test_desktop, test_migrations, test_csv_service, test dei matcher, della domanda di scelta, dell'assistente AI e dei duplicati.

## 10. Da confermare prima di iniziare

1. **Statistiche delle cause**: legate a *id problema + numero della causa*. Se nel CSV inverti Causa 1 e Causa 2, le statistiche restano alla posizione, non al testo. L'alternativa (legarle al testo) le perderebbe a ogni correzione di una virgola. Consiglio: numero.
2. **Linea ricordata per PC o per utente?** Consiglio: **per PC** (salvata nel browser), perché la postazione sta fisicamente su una linea; sul desktop è comunque un PC solo. L'alternativa è per utente, salvata nel database: segue l'operatore su qualsiasi postazione.
3. **Componente non spostabile di stazione** (come il codice): per spostarlo se ne crea uno nuovo e si disattiva il vecchio. Consiglio: sì, coerente con stazioni non modificabili.
4. **Nessuna compatibilità con le API e i CSV della 2.x**: i vecchi file CSV delle diagnosi non saranno più importabili. Consiglio: sì, sono solo prove.
5. **Formati CSV** delle sezioni 4 e 5: vanno bene così?
