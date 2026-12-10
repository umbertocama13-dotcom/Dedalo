# Dedalo — Workflow di sviluppo

Questo documento raccoglie **perché** il PoC è fatto così: decisioni di design, alternative scartate, tentativi che non hanno funzionato, limiti conosciuti e prossimi passi.

Per installazione, avvio e uso vedi il [README.md](README.md).

Stato al 03/12/2026: **Dedalo 3.0** (anagrafica unica, problemi con cause e soluzioni, nuova chat) completa nel codice, con app desktop per Windows e pacchetto Linux. Backend testato su MySQL e SQLite (710 test più 12 con il modello vero), frontend con 52 test. Le parti *Fase 1*, *Parte 1* e *Parte 2* sono la storia delle versioni precedenti: dove la 3.0 le ha superate lo dice la nota in testa alla Fase 1.

---

## Indice

- [Dedalo 3.0 — Anagrafica unica e problemi con cause e soluzioni](#dedalo-30--anagrafica-unica-e-problemi-con-cause-e-soluzioni)
  - [R1. La richiesta](#r1-la-richiesta) · [R2. Modello dati](#r2-modello-dati) · [R3. Regole e ordine](#r3-quando-un-problema-vale-e-in-che-ordine) · [R4. I due CSV](#r4-i-due-csv)
  - [R5. Prima aggiungo, poi tolgo](#r5-come-è-stato-costruito-prima-aggiungo-poi-tolgo) · [R6. Decisioni](#r6-decisioni-e-alternative-scartate) · [R7. Tentativi falliti](#r7-tentativi-che-non-hanno-funzionato-ed-errori-trovati) · [R8. Limiti](#r8-limiti-conosciuti) · [R9. Verifiche](#r9-verifiche) · [R10. Migliorie](#r10-migliorie-possibili)
- [Fase 1 — Dedalo come prodotto (piano in update.md)](#fase-1--dedalo-come-prodotto)
  - [1.1 Migrazioni dello schema](#11-migrazioni-dello-schema)
  - [Test del frontend](#test-del-frontend)
  - [1.2 Anagrafica impianti e componenti](#12-anagrafica-impianti-e-componenti)
  - [1.3 Registro delle consultazioni](#13-registro-delle-consultazioni)
  - [1.5 Tracciabilità e validazione](#15-tracciabilità-e-validazione)
  - [1.6 Utenti, catalogo e installazione server](#16-utenti-catalogo-e-installazione-server)
  - [1.4 Report](#14-report)
  - [1.7 Calibrazione e 1.8 Caricamento assistito](#17-calibrazione-e-18-caricamento-assistito)
  - [Pacchetto Linux e aggiornamenti da file](#pacchetto-linux-e-aggiornamenti-da-file)
- [Parte 0 — App desktop per Windows](#parte-0--app-desktop-per-windows)

- [Parte 1 — v2: ricerca semantica, conversazione, interfaccia esperto, CSV](#parte-1--v2)
  1. [Perché la v2](#1-perché-la-v2)
  2. [Architettura v2](#2-architettura-v2)
  3. [Modello dati](#3-modello-dati)
  4. [Ricerca semantica e calibrazione](#4-ricerca-semantica-e-calibrazione)
  5. [Conversazione, probabilità e domande](#5-conversazione-probabilità-e-domande)
  6. [Assistente LLM facoltativo](#6-assistente-llm-facoltativo)
  7. [Interfaccia esperto e CSV](#7-interfaccia-esperto-e-csv)
  8. [Test](#8-test)
  9. [Tentativi che non hanno funzionato (v2)](#9-tentativi-che-non-hanno-funzionato-v2)
  10. [Limiti conosciuti](#10-limiti-conosciuti)
  11. [Migliorie possibili](#11-migliorie-possibili)
- [Parte 2 — v1: decisioni ancora valide e storia](#parte-2--v1)

---

# Dedalo 3.0 — Anagrafica unica e problemi con cause e soluzioni

Piano dettagliato, con le domande e le risposte che l'hanno definito: `update_anagrafica.md` (26/11 – 03/12/2026).

## R1. La richiesta

*Impianti* e *Catalogo* erano due pagine molto simili, e la diagnosi (una riga = un sintomo, una causa, una soluzione) non corrispondeva a come ragiona un esperto. La richiesta: un'anagrafica unica e un inserimento il più semplice possibile, nell'ordine **problema → cause → soluzioni → dove può succedere**.

Scelte prese con te prima di scrivere codice:

| Tema | Scelta |
|---|---|
| Livelli | Linea → Stazione → Componente (il "componente" è la vecchia macchina). Niente livello sotto: le parti di una macchina finiscono nel testo di cause e soluzioni |
| Stabilimento | resta, solo come intestazione della knowledge base |
| Famiglie e fasi | spariscono: le sostituiscono i **modelli** (nome comune) con le **varianti** (codice unico) |
| Codici | linea unica, modificabile solo dall'app; stazione e componente unici **dentro la linea**, non modificabili (conferma all'inserimento) |
| Flag | di default un problema vale ovunque; i flag su linee, componenti, modelli e varianti lo restringono |
| Chat | linea obbligatoria e ricordata; componente, modello e variante facoltativi, limitati alla linea |
| Ordine delle cause | per quante volte hanno risolto, altrimenti l'ordine scritto |
| CSV | uno per l'anagrafica, uno per i problemi nel formato a colonne proposto da te; vince l'anagrafica |
| Dati 2.x | erano di prova: cancellati, sostituiti da nuovi dati di esempio |

## R2. Modello dati

Migrazioni `0007_registry_problems`, `0008_chat_log`, `0009_drop_v2`.

- **Anagrafica**: `plant` (una riga), `production_lines`, `stations` (`position` = ordine nel flusso), `components` (`component_type`, `manufacturer_model`), `product_models`, `model_variants`, `line_variants`.
- **Knowledge base**: `problems`, `problem_causes` e `cause_solutions` (con `position`, il numero), quattro tabelle di flag (`problem_lines`, `problem_components`, `problem_models`, `problem_variants`), `problems_history` (copia completa in JSON a ogni modifica).
- **Registro**: `chat_sessions` (con problema, numero della causa e della soluzione che hanno risolto), `chat_turns`, `chat_usage_counters`.

**Regole scritte nel database, non solo nel codice**, così nessun errore di programma le può aggirare:

- codici di stazione e componente unici **dentro la linea**: `UNIQUE(line_id, code)`;
- un componente sta su una stazione **della sua linea**: chiave esterna composta `(station_id, line_id) → stations(id, line_id)`, la stessa tecnica usata nella 2.x per fase e famiglia;
- un componente può avere un flag solo se ce l'ha anche la sua linea: `(problem_id, line_id) → problem_lines` con `ON DELETE CASCADE`, quindi togliere il flag alla linea toglie anche quelli dei suoi componenti.

## R3. Quando un problema vale, e in che ordine

Logica pura, senza database, scritta con i test prima del codice (`problem_scope.py`, `cause_ranking.py`):

- nessuna linea = tutte; linea senza componenti = tutta la linea, anche i componenti futuri; componenti spuntati = solo quelli;
- nessun modello = tutti; modello = tutte le sue varianti; variante = solo quella; se l'operatore sceglie solo il modello vale anche un problema di una sua variante (la variante potrebbe essere proprio quella);
- un campo lasciato su "tutti" dall'operatore non esclude nulla;
- cause per numero di "Risolto" (registro + contatori delle ricerche eliminate), poi per numero; soluzioni sempre nell'ordine scritto.

## R4. I due CSV

- **Anagrafica**: una riga per elemento con il tipo nella prima colonna. Il codice è la chiave: un codice esistente con dati diversi è una **modifica**, mostrata come avviso vecchio → nuovo prima di confermare.
- **Problemi**: il tuo formato. Cause e soluzioni **lette per posizione** (ogni "Soluzione" appartiene alla "Causa" a sinistra), così il numero di colonne è libero e i nomi `Soluzione 11` / `Soluzione 111` non creano ambiguità. Le colonne dei flag vengono **riconosciute confrontandole con l'anagrafica** (`L01`, `L01 – ST01 – R10`, `Motore 4500`, `Motore 4500 – M-4500`), senza badare a maiuscole, spazi e tipo di trattino.
- La lettura dei file è separata dal confronto con il database: la prima si prova senza database (`registry_csv.py`, `problems_csv.py`), il secondo decide errori, avvisi e scritture (`*_import_service.py`).

## R5. Come è stato costruito: "prima aggiungo, poi tolgo"

Un cambio di schema così grande poteva essere fatto in una migrazione sola. **Scartato**: cancellando subito famiglie, diagnosi e impianti, chat, report, interfaccia e quasi tutti i test avrebbero smesso di funzionare per settimane, senza poter verificare niente nel frattempo. Si è usato l'approccio *expand, then contract*:

1. **0007** aggiunge l'anagrafica e i problemi accanto alle tabelle vecchie;
2. il codice nuovo nasce su indirizzi nuovi (`/registry`, `/problems`, `/chat`) e tabelle nuove (`0008`, registro della chat), mentre la 2.x continua a funzionare;
3. l'interfaccia passa al codice nuovo;
4. **0009** e la pulizia cancellano tabelle, codice e test vecchi (74 file, elenco approvato prima).

Chi aggiorna dalla 2.1 esegue le tre migrazioni una dopo l'altra: il risultato non cambia. Ogni tappa è finita con tutti i test verdi e un commit.

## R6. Decisioni e alternative scartate

- **Dati 2.x cancellati invece che convertiti**: famiglie e fasi non corrispondono a modelli e varianti, e una conversione avrebbe prodotto problemi da ricontrollare uno per uno. I dati erano di prova. Restano utenti e stabilimento.
- **Statistiche legate a id problema + numero della causa**, non al testo. Così correggere una virgola non azzera la storia di una causa. Il prezzo: se nel CSV si scambiano Causa 1 e Causa 2, le statistiche restano alla posizione.
- **Linea ricordata per PC** (nel browser), non per utente: la postazione sta fisicamente su una linea. *Scartato* salvarla nel profilo dell'utente, che avrebbe seguito l'operatore su qualunque postazione.
- **Componente non spostabile di stazione**, come il codice: coerente con le stazioni non modificabili. Per spostarlo se ne crea uno nuovo.
- **Nessun flag sulle stazioni**: nel formato del CSV non c'erano. Nel modulo la stazione serve solo a raggruppare i componenti, con *spunta tutta la stazione*.
- **Flag in quattro tabelle** invece che in una colonna JSON: le chiavi esterne garantiscono che ogni flag punti a un elemento esistente e, per i componenti, alla linea giusta.
- **La chat filtra i problemi in Python** dopo averli letti tutti, invece di scrivere le regole in SQL: le regole restano in un solo posto, provato come logica pura. Va bene fino a migliaia di problemi (vedi i limiti).
- **L'assistente AI vede anche cause e soluzioni** dei problemi trovati, per avere qualcosa su cui scegliere; può ancora solo fare domande o restringere.
- **"TUTTI" i modelli** mostra le caselle sotto spuntate, come chiesto; togliendone una il problema vale per **tutti gli altri**, perché è quello che si vede.
- **Soluzioni a due cifre esportate come `Soluzione 1.11`**: `Soluzione 111` sarebbe uguale per causa 1/soluzione 11 e causa 11/soluzione 1. Fino a 9 resta il formato `Soluzione 11`.
- **Correzione da `.env` di stabilimento e linea tolta**: esisteva perché non si potevano cambiare dall'interfaccia; ora si correggono dall'Anagrafica.
- **Nomi `load_sample_diagnostics` / `sample_diagnostics_available` mantenuti** nelle API della prima configurazione: cambiarli avrebbe toccato backend, frontend e test senza vantaggi per chi usa l'app.

## R7. Tentativi che non hanno funzionato ed errori trovati

- **`lines` come nome di tabella**: è una parola riservata di MySQL (`LOAD DATA … LINES TERMINATED BY`), il test è fallito su `SHOW CREATE TABLE lines`. Rinominata `production_lines`.
- **La vecchia tabella `components`** occupava il nome che serviva all'anagrafica nuova: rinominata `legacy_components` dalla 0007 e cancellata dalla 0009.
- **0008 corretta prima del rilascio**: i contatori delle ricerche eliminate tenevano la causa ma non la soluzione, e il report "soluzioni che hanno risolto" avrebbe perso il dato. La 0008 non era installata da nessuna parte, quindi è stata corretta invece di aggiungerne un'altra.
- **Test che non potevano fallire**: quello della ricerca con `%` sarebbe passato anche senza la protezione dei caratteri jolly. Da allora, a ogni tappa, una o due regole sono state rotte apposta per verificare che i test se ne accorgessero (flag, ordine delle cause, contatori, "vince l'anagrafica", memoria della linea).
- **Test sbagliati, non il codice**: un 422 atteso dove il progetto risponde 400; frasi troppo corte per l'embedder finto dei test; un secondo turno di chat senza la frase iniziale; il numero di riga di una cella su due righe.
- **Il test sui riferimenti rotti** dopo la 0009 non scattava più, perché la tabella con l'orfano veniva cancellata: riscritto su una tabella che resta.
- **Un `?` inutile** in fondo agli indirizzi con i filtri vuoti, trovato dal test del servizio API del frontend.

## R8. Limiti conosciuti

- **Negazioni**: "la macchina si avvia regolarmente" propone, come ipotesi incerta, "la macchina non si avvia" (0,62). La regola sulla negazione non riconosce "si avvia regolarmente" come il contrario di "non si avvia". Il caso è nella fixture con `known_limit`.
- Togliendo la spunta all'**unico** modello presente sotto "TUTTI", il problema torna a valere per tutti: "nessun modello" non avrebbe senso.
- La **linea ricordata** sta nel browser: un altro browser, o una finestra anonima, la chiede di nuovo.
- **Le statistiche seguono il numero della causa** (vedi R6).
- Un problema o una causa eliminati dopo aver risolto restano nei report senza testo.
- La chat legge tutti i problemi convalidati a ogni domanda e li filtra in memoria: con molte migliaia di problemi andrà spostato il filtro in SQL.
- Rinominare un modello cambia a quali varianti si applicano i flag per nome: è voluto, ma il CSV lo mostra solo come avviso.
- Su Linux l'app non scrive un file di log (i messaggi vanno al terminale o al registro della sessione).

## R9. Verifiche

- Backend: 710 test (MySQL e SQLite) più 12 con il modello vero; frontend: 52 test, linter e build.
- Qualità del matching con il modello vero sui 20 problemi di esempio (03/12/2026): giusto tra i primi 3 in 34/34, primo in 33/34, nessuna frase estranea come risultato sicuro, negazioni 3/4.

## R10. Migliorie possibili

- Riconoscere più forme di negazione ("regolarmente", "correttamente") nella regola deterministica.
- Mostrare nel modulo del problema quanti componenti e varianti copre ogni flag.
- Filtro della chat in SQL, se le dimensioni lo richiederanno.
- Proporre i componenti con lo stesso costruttore/modello su altre linee quando se ne spunta uno.

---

# Fase 1 — Dedalo come prodotto

> **Superato dalla 3.0** (vedi la parte *Dedalo 3.0*): famiglie e fasi (1.6), impianti e componenti (1.2), il registro delle consultazioni sulle diagnosi (1.3) e i report (1.4) sono stati sostituiti da anagrafica, problemi e registro della chat. Restano valide le migrazioni (1.1), i test del frontend, la tracciabilità e la convalida (1.5, ora sui problemi), gli utenti e l'installazione server (1.6), il caricamento assistito (1.8, ora con i due CSV) e il pacchetto Linux.

Il piano, con le decisioni prese e i criteri di accettazione, è in [update.md](update.md). Qui ci sono, punto per punto, le scelte fatte durante l'implementazione, le alternative scartate e i limiti.

## 1.1 Migrazioni dello schema

**Problema.** `schema.sql` eliminava e ricreava tutte le tabelle: andava bene per un PoC con dati di esempio, non per la knowledge base di un cliente. Ogni punto successivo del piano aggiunge colonne e tabelle, quindi serviva prima un modo di aggiornare un database **senza perdere i dati**.

### Scelte

- **Alembic**, lo strumento di migrazione standard di SQLAlchemy. Ogni modifica allo schema è un file numerato in `backend/migrations/versions/` (`0001_baseline.py`, `0002_unified_role.py`, ...); il database ricorda a quale è arrivato nella tabella `alembic_version`, e un aggiornamento applica solo quelle mancanti.
- **Migrazioni scritte a mano.** Il progetto usa SQLAlchemy Core senza modelli: non c'è una descrizione Python delle tabelle da cui Alembic possa generare le migrazioni in automatico (*autogenerate*). Vengono scritte con `op.create_table`, `op.add_column`, ecc. Dove MySQL e SQLite differiscono davvero, la migrazione ha due rami.
- **Una sola fonte di verità**: lo schema vive solo nelle migrazioni. Test, desktop e server costruiscono un database nuovo eseguendole tutte, poi caricano i seed. I due `schema.sql` non sono più usati da nulla (la loro eliminazione è in attesa di autorizzazione).
- **Baseline fedele + migrazione separata per `role`.** `0001_baseline` riproduce lo schema v2 **esattamente com'era** (anche l'`ENUM` di MySQL); `0002_unified_role` trasforma `users.role` in `VARCHAR(10)` + `CHECK chk_users_role` su entrambi i database, come deciso nel piano. Così un database creato dal vecchio `schema.sql` può essere marcato come `0001` in modo veritiero, e la conversione `ENUM` → `VARCHAR` è una migrazione normale, testata su dati veri.
- **Adozione dei database esistenti** (`app/db_migrations.py`, `upgrade_database`). Un database senza `alembic_version` ma con le quattro tabelle v2 e **esattamente** le loro colonne viene marcato `0001_baseline` (*stamp*) e poi aggiornato. Un database con tabelle v1, con solo una parte delle tabelle v2 o con colonne inattese viene **rifiutato** con un errore che lo spiega, senza toccarlo: marcarlo come `0001` sarebbe una bugia, e le migrazioni successive fallirebbero a metà.
- **`migrate.py` invece di `alembic upgrade head`** come comando documentato per server e sviluppo. La riga di comando di Alembic non sa adottare un database creato prima delle migrazioni: proverebbe a ricrearne le tabelle ("table already exists"). `migrate.py` chiama la stessa `upgrade_database` usata dal desktop e dai test, e termina con codice 1 e un messaggio chiaro se il database va rifiutato. `alembic` resta per chi sviluppa (per esempio `alembic revision --rev-id 0003_assets -m "..."` per creare una nuova migrazione).
- **Sicurezza nei test**: `upgrade_database` vuole sempre l'engine come argomento e non legge mai le impostazioni, così un test non può migrare per errore il database di sviluppo. I test MySQL lavorano solo su `DB_TEST_NAME` (la protezione `DB_TEST_NAME != DB_NAME` è rimasta, spostata in `tests/mysql_setup.py`).

### SQLite: le precauzioni prese una volta sola

SQLite non sa modificare quasi nulla con `ALTER TABLE`: Alembic, in modalità *batch*, crea una copia nuova della tabella, ci travasa i dati ed elimina la vecchia. Questo richiede tre accorgimenti, centralizzati in `migration_connection` così nessuna migrazione deve ricordarseli:

- **chiavi esterne spente durante la migrazione** (altrimenti eliminare la vecchia copia di una tabella referenziata fallisce) e **controllate tutte insieme** con `PRAGMA foreign_key_check` prima del commit: se qualcosa non torna, la migrazione viene annullata;
- **un'unica transazione esplicita** (`BEGIN`): il driver `sqlite3` aprirebbe una transazione solo prima di `INSERT/UPDATE/DELETE`, quindi le istruzioni DDL verrebbero confermate una per una e una migrazione fallita lascerebbe il file a metà;
- **contatori `AUTOINCREMENT` salvati e ripristinati**: ricreando una tabella, SQLite riparte dall'id più alto ancora presente, e un id eliminato verrebbe riassegnato (una diagnosi nuova con l'id di una vecchia cancellata).

`0002` su SQLite ricrea tutte e quattro le tabelle, non solo `users`: il DDL scritto a mano nel vecchio `schema.sql` metteva i vincoli su più righe e SQLAlchemy, leggendolo, perdeva nomi e regole `ON DELETE/ON UPDATE` delle chiavi esterne. Dopo `0002` un database adottato e uno nuovo sono definiti allo stesso modo, quindi le migrazioni future si comportano uguale su entrambi. Per lo stesso motivo il `CHECK` su `phase_number` ora ha un nome (`chk_cycle_phases_phase_number`): la modalità batch scarta in silenzio i `CHECK` senza nome.

Ricetta per le prossime migrazioni batch su SQLite (scritta anche in `migrations/script.py.mako`): passare `table_kwargs={"sqlite_autoincrement": True}` e, per `users.username` e `product_families.family_name`, `reflect_args` con `COLLATE NOCASE`, perché SQLAlchemy non rilegge da SQLite né `AUTOINCREMENT` né la collation.

### App desktop

All'avvio (`desktop/database.py`):

- **database assente** → migrazioni + `seed_catalog.sql` in un file temporaneo, rinominato solo a fine lavoro (come prima);
- **database già aggiornato** → nessuna operazione, nessuna copia;
- **database indietro di versione o creato prima delle migrazioni** → prima una **copia del file** (`dedalo.db.bak-<data>-<ora>`, percorso scritto nel log), poi l'aggiornamento. Se fallisce, la finestra mostra il motivo e il percorso della copia; la copia non viene mai cancellata.

Nel pacchetto PyInstaller le migrazioni sono incluse come **file** (`env.py`, `versions/*.py`), non compilate nell'archivio: Alembic le carica dal disco per percorso. `alembic` è nelle *hidden imports* (senza `alembic.testing`, che richiede pytest).

### Scartato

- *`alembic stamp 0001_baseline` + `alembic upgrade head` documentati come due comandi a mano*: funziona, ma chi aggiorna deve sapere se il suo database è "vecchio" o no, e uno stamp dato al database sbagliato è un errore silenzioso. `migrate.py` decide da solo e rifiuta i casi dubbi.
- *Baseline che crea direttamente `role` come `VARCHAR`*: più corto, ma lo stamp di un database v2 su MySQL (che ha ancora l'`ENUM`) sarebbe stato falso, e la conversione non sarebbe mai stata eseguita né testata.
- *Ricreare su SQLite solo `users` in `0002`*: lasciava le altre tabelle con le definizioni lette male dal DDL scritto a mano (vedi sopra).
- *Downgrade*: ogni `downgrade()` solleva un errore che rimanda al backup. Il piano non li chiede e un downgrade mai testato è peggio di nessuno.
- *Generare SQL offline* (`alembic upgrade --sql`): rifiutato con un errore chiaro, perché `upgrade_database` deve ispezionare il database vero.

### Limiti

- **MySQL non annulla il DDL**: se una migrazione fallisce a metà, il database resta all'ultima migrazione completata. Per questo il README chiede un `mysqldump` prima di `migrate.py`. Su SQLite invece tutto avviene in una transazione.
- **Il database di sviluppo `dedalo` non è stato aggiornato**: è ancora un v2 senza `alembic_version`. Va aggiornato a mano con `.venv/bin/python migrate.py` (dopo un backup).
- **v1 non è migrata**: un database con `base_diagnostics` / `diagnostic_exceptions` viene rifiutato; si ricrea da vuoto (README, *Da v1*).
- Un database MySQL con un `role` fuori elenco (possibile solo se scritto in modalità SQL non *strict*) farebbe fallire `0002`; l'`ALTER` unico lascia la tabella invariata. Caso non testato.
- Provato solo su **MySQL 8.0.46** e **SQLite 3.45.1**: MariaDB non era disponibile.
- **Build Windows non rifatta**: l'inclusione delle migrazioni nel pacchetto è testata su Linux con una cartella di risorse finta, non con l'eseguibile PyInstaller. Va verificata alla prossima build (voce aggiunta alla checklist di `packaging/windows/BUILD.md`).
- La suite leggera impiega circa 20 secondi in più: i test di migrazione su MySQL eliminano e ricreano le tabelle a ogni test.
- Le costanti `EXPECTED_*` in `tests/test_migrations.py` descrivono lo schema all'ultima revisione: ogni nuova migrazione che cambia lo schema deve aggiornarle (voluto: un cambiamento di schema non passa inosservato).

## Test del frontend

Introdotti prima delle nuove pagine della Fase 1, come deciso nel piano: ogni punto successivo aggiunge schermate, e senza test le si verificherebbe solo a mano.

- **Vitest** invece di Jest: usa la stessa configurazione di Vite (`vite.config.js`, sezione `test`), quindi JSX e import funzionano senza una seconda configurazione (Babel) da tenere allineata. Le API (`describe`, `it`, `expect`, `vi`) sono quasi identiche a Jest, quindi la documentazione e i tutorial di Jest restano utili.
- **React Testing Library** + `user-event`: i test cercano gli elementi come li vede l'utente (etichetta, ruolo, testo: `getByLabelText("Username")`) e simulano digitazione e clic veri, invece di leggere lo stato interno dei componenti. Se un refactoring non cambia ciò che l'utente vede, i test non si rompono.
- **jsdom** come ambiente: un browser simulato in Node, sufficiente per componenti e servizi. *Scartato happy-dom*: più veloce ma meno fedele; *scartati per ora i test nel browser vero* (Playwright): più lenti e richiedono browser installati, da valutare per i flussi completi.
- **Mock solo di `fetch`**, il confine verso il backend (stessa regola dei test Python). L'indirizzo `http://backend.test` impostato nella configurazione dei test fa fallire subito un mock dimenticato.
- **Globals spenti**: ogni file importa `describe/it/expect` da `vitest`, così si vede da dove arriva ogni funzione. La conseguenza è che la pulizia dopo ogni test (smontare i componenti, svuotare `sessionStorage`, ripristinare `fetch`) va fatta esplicitamente in `vitest.setup.js`.
- **Versioni**: fissate esatte in `package.json`, scegliendo per ciascun pacchetto l'ultima versione pubblicata da almeno due settimane (alcune "latest" erano uscite il giorno stesso): una precauzione contro pacchetti compromessi appena pubblicati.
- Primi test: il servizio `api.js` (token, query string, errori 0/400/401, report CSV), `LoginForm`, `ChatInput`. I componenti esistenti non ancora coperti si testano quando un punto del piano li modifica.

**Limite noto (preesistente):** `npm audit` segnala due vulnerabilità alte in `vite` 8.3.0 e `source-map-js`, già presenti prima di questo lavoro. Riguardano il server di sviluppo (`npm run dev`), non la build servita agli utenti. Si correggono aggiornando Vite (`npm audit fix`), da fare come modifica a sé.

## 1.2 Anagrafica impianti e componenti

**Problema.** `affected_component` è testo libero: non c'era un identificativo stabile di macchine e componenti, né un modo di restringere la ricerca alla macchina dove l'operatore si trova. Servirà anche per collegare sensori ed eventi (roadmap).

### Scelte

- **Una tabella `assets` per tutta la gerarchia** (`plant` → `line` → `station` → `machine`, collegati da `parent_id`) invece di quattro tabelle. Il tipo è un `VARCHAR` con `CHECK` (niente `ENUM`, che SQLite non ha). Le regole "una stazione sta sotto la linea, una macchina sotto una stazione" sono nel service (`asset_service.PARENT_TYPE`): un `CHECK` non può leggere un'altra riga.
- **Cicli impossibili per costruzione.** Il piano chiedeva di rifiutare un asset sotto sé stesso o un suo discendente. Poiché il padre è sempre esattamente un livello sopra (stazione → linea, macchina → stazione), un ciclo non si può formare: lo blocca già il controllo del tipo (400). *Scartato* un controllo ricorsivo sugli antenati: codice in più per un caso che non può accadere.
- **Linea e stabilimento solo all'installazione.** Si creano nel `/setup` (campi facoltativi nell'API per compatibilità, obbligatori nell'interfaccia) oppure, per i database creati prima, con `POST /installation` dalla schermata una tantum. Poi l'API li rifiuta in modifica (409). La correzione da `.env` (`PLANT_*`, `LINE_*`) gira all'avvio del server, aggiorna le righe esistenti mantenendo l'`id` e non crea mai la linea; l'app desktop la ignora (valori forzati vuoti in `desktop/user_config.py`).
- **Niente `DELETE`**, solo `is_active`. Il codice resta occupato anche da un elemento disattivato (`UNIQUE` sulla colonna, confronto senza maiuscole come per gli username): un codice riusato farebbe sembrare la stessa cosa due oggetti diversi nello storico.
- **`component_id` facoltativo su `diagnostics`**, accanto ad `affected_component` (testo mostrato all'operatore, invariato). Un componente può essere di una macchina o **generico** (`asset_id` vuoto). Il componente può puntare solo a una macchina (400 altrimenti), perché il filtro lavora per macchina.
- **Filtro per macchina nella query dei candidati** (`list_candidates`): `c.asset_id IS NULL OR c.asset_id = :machine`. Entrano le diagnosi collegate alla macchina, quelle senza componente e quelle con componente generico; sono escluse quelle di un'altra macchina, anche della stessa stazione. La stazione non filtra da sola (la macchina la implica). Deterministico, testato su MySQL e SQLite. Finché nessuna diagnosi è collegata, il risultato è identico a prima.
- **Famiglia "all"**: `family_id` assente = solo diagnosi generiche (la query esistente lo fa già, con `family_id = NULL` la seconda condizione non è mai vera). La fase richiede la famiglia, come prima.
- **Compatibilità API** (invariante 6): `family_id`, `station_asset_id`, `machine_asset_id` facoltativi in `/diagnosis`; i campi di stabilimento/linea facoltativi in `/setup`. Il blocco della chat senza linea è **solo nell'interfaccia**: bloccarla anche nell'API avrebbe rotto i client esistenti, che non conoscono la linea.
- **CSV**: colonna facoltativa `component_code` (ultima, così i file vecchi restano validi). Un file **senza** la colonna non tocca i collegamenti delle righe che aggiorna: *scartato* trattarlo come "nessun componente", che avrebbe cancellato in silenzio i collegamenti fatti dopo l'export (trovato scrivendo i test).
- **Seed**: impianto di esempio (stabilimento, linea, 2 stazioni, 4 macchine, 4 componenti) in `seed.sql`, senza collegare diagnosi: `sample_diagnostics.csv` (dati di esempio del desktop) deve restare uguale alle diagnosi del seed.
- **Frontend**: pagina *Impianti* (albero + form), selettore stazione → macchina in chat, schermata una tantum di stabilimento e linea (in chat per l'esperto, messaggio per l'operatore), *Crea qui* nel form della diagnosi. I form di stazione/macchina/componente dentro il form della diagnosi non possono essere `<form>` (in HTML i form non si annidano): con `embedded` diventano un blocco normale e il pulsante controlla da sé i campi obbligatori.

### Limiti

- Il blocco della chat senza linea vale nell'interfaccia, non nell'API (vedi sopra).
- La correzione da `.env` su un database **senza** linea non fa nulla (solo un warning nel log): la linea nasce sempre dal setup.
- Disattivare una stazione non disattiva le sue macchine: semplicemente non si possono più scegliere in chat (la stazione non compare). Non si possono creare macchine sotto una stazione disattivata.
- Nessun test end-to-end nel browser: i flussi sono coperti da test dei componenti (Vitest) e delle API (pytest).

## 1.3 Registro delle consultazioni

**Problema.** `POST /diagnosis` era senza stato: nessuna traccia di cosa chiedono gli operatori, di quali diagnosi funzionano e di dove la knowledge base ha buchi (limite 12).

### Scelte

- **`conversation_id` generato dal client** (UUID v4) a ogni nuova conversazione, facoltativo: senza, la risposta è identica e non si scrive nulla. Il server resta senza stato per la conversazione (il client invia ancora tutta la cronologia); il registro è solo una traccia. Il frontend genera l'UUID con `crypto.getRandomValues`, perché `crypto.randomUUID` esiste solo in contesti sicuri (https o localhost) e un server su `http://192.168.x.x` non lo è.
- **Tre tabelle** (migrazione `0004`): `diagnosis_sessions` (una per conversazione: contesto, utente, ultimo esito della ricerca, esito dato dall'operatore), `diagnosis_turns` (testo, stato, confidenza, modalità, ipotesi mostrate in JSON testuale, portabile sui due database), `usage_counters`.
- **Il registro non fa mai fallire la diagnosi**: la scrittura avviene in un **savepoint** della transazione della richiesta. Un errore viene registrato nel log e annullato da solo, la risposta parte comunque. Testato forzando una chiave esterna inesistente.
- **Esito modificabile**, sovrascrive (`outcome_updated_at`, `closed_at`). `resolved_diagnostic_id` è ammesso solo con `resolved`; se la diagnosi viene poi eliminata, il collegamento si azzera (`ON DELETE SET NULL`) invece di bloccare l'eliminazione.
- **Eliminazione solo manuale**, una conversazione alla volta: `DELETE /diagnosis/sessions/{id}` oppure creando una diagnosi con `?source_conversation_id=`. In entrambi i casi la sessione viene prima **versata nei contatori** e poi eliminata nella stessa transazione. La creazione da ricerca controlla prima che la sessione esista: un id sbagliato fallisce prima di scrivere qualsiasi cosa, e un errore nella creazione lascia la sessione al suo posto (test dedicato).
- **Contatori** (`usage_counters`): una riga per giorno, famiglia, fase, linea, stazione, esito, stato, confidenza e diagnosi risolutiva. I valori mancanti sono `0` / `'none'` invece di `NULL`, perché un `UNIQUE` considera diversi due `NULL` e l'upsert non troverebbe la riga. L'upsert è l'unico SQL diverso fra i due database (`ON DUPLICATE KEY UPDATE` / `ON CONFLICT ... DO UPDATE`), isolato in `sessions_repository.increment_counter`.
- **Privacy**: `LOG_USER_ID=false` salva le sessioni senza utente.
- **Export CSV** delle sessioni ancora presenti (una riga per turno), da usare prima di eliminare: i contatori non conservano i testi, che servono alla calibrazione (1.7).
- **Indici creati uno per uno** nella migrazione: passati a `create_table`, SQLAlchemy li tiene in un insieme e li crea ogni volta in un ordine diverso, così due database identici mostravano un `SHOW CREATE TABLE` diverso. Indici espliciti anche sulle chiavi esterne, invece di lasciarli creare a MySQL con nomi suoi.

### Tentativo che non ha funzionato: savepoint con il driver sqlite3

Il primo test su SQLite ha mostrato sessioni **sopravvissute al rollback** del test. Il driver `sqlite3` di Python, nella modalità predefinita, apre una transazione solo prima di `INSERT/UPDATE/DELETE`. Il `SAVEPOINT` del registro arrivava prima di qualsiasi scrittura, quindi apriva una transazione propria e la confermava al rilascio, fuori dalla transazione della richiesta.

Correzione (`app/db.py`): la ricetta della documentazione di SQLAlchemy. Il driver non gestisce più le transazioni (`isolation_level = None`), e SQLAlchemy emette `BEGIN` all'inizio di ogni transazione. Ora transazioni e savepoint si comportano come su MySQL, e anche il DDL è transazionale. Le migrazioni SQLite emettevano già un `BEGIN` esplicito: ora il `PRAGMA foreign_keys` (che va eseguito fuori dalla transazione) passa dalla connessione grezza del driver. La suite completa è passata su entrambi i database dopo la modifica.

### Limiti

- Chi conosce un `conversation_id` può registrare l'esito di quella conversazione: gli UUID non sono indovinabili e l'uso è su LAN, ma il controllo "solo l'autore" non c'è (con `LOG_USER_ID=false` non sarebbe nemmeno possibile).
- Se un client riusa lo stesso `conversation_id` cambiando contesto, la sessione tiene il contesto del primo turno (l'interfaccia genera un id nuovo a ogni cambio).
- I test delle migrazioni su MySQL crescono con ogni migrazione (ognuno ricrea le tabelle eseguendole tutte): la suite leggera ora impiega circa 4 minuti su questa macchina, contro i 2 di prima.

## 1.5 Tracciabilità e validazione

**Problema.** Con più esperti serve sapere chi ha cambiato cosa, e una diagnosi sbagliata o non ancora controllata non deve arrivare agli operatori (limite 14).

### Scelte

- **`validation_status`** (`draft` / `validated`, migrazione `0005`). Le righe esistenti diventano `validated` (erano già visibili in chat). Il filtro è nella query dei candidati (`list_candidates`), non nella cache degli embedding, che lavora per testo: una bozza viene comunque calcolata e diventa candidata appena convalidata, senza ricalcoli.
- **La finestra *Convalidare la diagnosi?* compare a ogni salvataggio**, creazione e modifica. Il piano la chiedeva alla creazione e alla modifica di una diagnosi convalidata; mostrarla anche quando si modifica una bozza è stato più semplice (un solo percorso) e permette di convalidare mentre si corregge. Nell'API il campo `validation_status` vale `validated` se assente, così i client scritti prima continuano a creare diagnosi visibili (invariante 6).
- **Chi convalida**: qualsiasi `expert`, anche l'autore (`POST /diagnostics/{id}/validate`). Convalidare una diagnosi già convalidata non cambia nulla e non scrive storico.
- **Storico** (`diagnostics_history`): una copia completa della riga dopo ogni `create`, `update`, `validate`, `import`, e prima di un `delete` (l'ultimo stato). Ho aggiunto `validate` all'elenco del piano, perché la convalida cambia ciò che vedono gli operatori. `diagnostic_id` **senza chiave esterna**: lo storico di una diagnosi eliminata deve restare. La copia avviene con un `INSERT ... SELECT` nella stessa transazione della modifica, quindi uno storico senza modifica (o viceversa) è impossibile.
- **`updated_by`** su `diagnostics`, valorizzato da modifiche, convalide e import.
- **CSV**: colonna facoltativa `validation_status`. Senza la colonna, o con la cella vuota, la riga entra come **bozza**, anche se aggiorna una diagnosi convalidata (criterio del piano: "un file v2 senza la colonna importa tutto come draft"). Un export reimportato tale e quale non cambia nulla, perché contiene lo stato.
- **Finestra nativa `<dialog>`** con `showModal()`: blocca il resto della pagina e si chiude con Esc senza codice in più.

### Limiti

- Nessun ripristino automatico da storico: si consulta e si ricopia a mano (il piano lo esclude in questa fase).
- Lo storico non registra le modifiche fatte prima di questa versione.
- Un import che rimette in bozza molte diagnosi convalidate (file senza la colonna) le toglie dalla chat finché non vengono riconvalidate una per una: è voluto, ma va saputo prima di caricare un file vecchio. L'anteprima lo mostra come "da modificare".

## 1.6 Utenti, catalogo e installazione server

### Utenti

- **`users.is_active`** (migrazione `0006`, un `ADD COLUMN` che SQLite esegue senza ricreare la tabella). Il controllo è in `get_user_from_token`, che rilegge già l'utente dal database a ogni richiesta: un utente disattivato riceve 401 alla richiesta successiva, con un token ancora valido per data.
- Al **login** un account disattivato riceve lo stesso errore (400) e lo stesso tempo di risposta di una password sbagliata: bcrypt gira in ogni caso, così non si scopre quali account esistono o sono attivi.
- **Protezioni aggiunte** (non previste dal piano): un esperto non può disattivare sé stesso, e non si può disattivare l'ultimo esperto attivo (409). Senza, un'installazione poteva restare senza nessuno in grado di gestire utenti e knowledge base.
- **Cambio password** (`POST /auth/password`, chiede quella attuale) e **reset** dell'esperto (`PUT /users/{id}/password`). Il limite di 72 byte di bcrypt diventa un 400, non un 500.

### Avviso sui tentativi falliti

- `LoginAttemptTracker` in memoria, creato in `create_app` (in `app.state`, non come variabile globale, così ogni app di test ha il suo). Conta per username senza maiuscole, **anche quelli inesistenti**, così l'avviso non rivela quali username esistono.
- Dal 5° fallimento la risposta di errore porta l'header `X-Failed-Login-Attempts`. *Scartato* cambiare il corpo dell'errore: avrebbe rotto i client che leggono `detail` come stringa. L'header va dichiarato in `expose_headers` del CORS, altrimenti il browser non lo mostra al frontend.
- Il login riuscito restituisce `failed_attempts_warning`: il frontend mostra un avviso una volta, e il contatore riparte.
- Limite di memoria: al massimo 10.000 username ricordati, poi si dimentica il più vecchio (qualcuno potrebbe provare milioni di nomi inventati).

### Catalogo

CRUD di famiglie e fasi per l'esperto. L'eliminazione controlla prima i riferimenti (fasi, diagnosi, sessioni registrate) e risponde 409 con un messaggio chiaro, invece di lasciare che l'errore della chiave esterna diventi un 500. Nomi di famiglia e numeri di fase duplicati: 409.

### Installazione server (Docker Compose)

- **Tre servizi**: `db` (MySQL 8.4), `backend` (immagine Python con PyTorch CPU), `proxy` (nginx). Solo il proxy pubblica porte; backend e database stanno sulla rete interna.
- **Frontend dietro lo stesso indirizzo**: il proxy serve la build e inoltra `/api/` al backend togliendo il prefisso. La build usa `VITE_API_URL=/api`: niente CORS e un solo certificato.
- **nginx** con certificato e chiave del cliente montati come file (scelta del piano: funziona offline e senza dominio pubblico).
- **Migrazioni all'avvio** del container backend (`migrate.py && run.py`). Se `migrate.py` fallisce l'API non parte e il motivo è nel log.
- **Segreti in `docker/.env`** (escluso da Git, modello in `docker/.env.example`); `.dockerignore` tiene fuori dall'immagine `.env`, ambienti virtuali e certificati.
- **Backup e ripristino** (`docker/backup.sh`, `docker/restore.sh`) con `mysqldump --single-transaction`. La password viene letta dentro il container, quindi non compare nella lista dei processi dell'host. Il ripristino ferma il backend, chiede di scrivere `YES` e al riavvio `migrate.py` porta un backup vecchio allo schema attuale.
- **Setup sul server senza dati di esempio**: `/setup/status` dice ora se il CSV di esempio esiste, e la pagina di primo avvio nasconde l'opzione quando manca. Prima la casella era spuntata di default e sul server il setup sarebbe fallito con un 400 (trovato scrivendo `DEPLOY.md`).

**Verificato davvero** su questa macchina (Docker 29.9, Compose 5.6): build delle immagini, avvio da zero, redirect HTTP → HTTPS, setup con stabilimento e linea, stazione e macchina, diagnosi con registro, backup, modifica dei dati, ripristino e ritorno ai dati del backup.

**Tentativo che non ha funzionato.** Il primo avvio del backend falliva con "connection refused" su MySQL, anche se il servizio risultava *healthy*. Il controllo `mysqladmin ping -h localhost` usava il socket locale, che MySQL apre già durante la prima inizializzazione, mentre la rete è ancora spenta. Il riavvio automatico rimediava, ma sporcava il log. Con `-h 127.0.0.1` il controllo passa per TCP e il database risulta pronto solo quando lo è davvero.

### Limiti

- Il redirect HTTP → HTTPS conserva la porta solo con le porte standard (80/443).
- L'immagine del backend pesa circa 2,2 GB (PyTorch CPU). Un'alternativa più leggera sarebbe il backend ONNX del desktop, ma richiede di esportare e distribuire il modello.
- Il modello si scarica da Hugging Face al primo avvio. Per i server senza internet c'è la procedura manuale di `DEPLOY.md`, non provata qui.
- Le immagini base sono fissate alla versione minore (`python:3.12-slim`, `mysql:8.4`, `nginx:1.28-alpine`, `node:24-alpine`), non a un digest: una build futura può prendere una patch più recente.

## 1.4 Report

- **Indicatori calcolati in SQL** (`reports_repository`): una sola query fa la `UNION ALL` dei contatori (`session_count`) e delle sessioni ancora registrate (una riga ciascuna, con `NULL` portati a `0` come nei contatori) e raggruppa per esito, stato e diagnosi risolutiva. Il service trasforma solo le quote in percentuali. `DATE()` dà il giorno di un `DATETIME` sia su MySQL sia su SQLite. Test dedicato: gli indicatori sono **identici** prima e dopo l'eliminazione di una sessione.
- **"Diagnosi usata" = indicata come soluzione** (esito *Risolto* con l'ipotesi scelta). *Scartato* "mostrata tra le ipotesi": le ipotesi mostrate restano solo nei turni delle sessioni non ancora eliminate, quindi il conteggio si sarebbe svuotato a ogni pulizia. Le "mai usate" sono le diagnosi convalidate mai indicate come soluzione in tutto il registro, indipendentemente dai filtri ("mai" vuol dire mai).
- **Filtro linea**: non c'è nell'interfaccia perché la linea è una sola per installazione (resta tra le dimensioni dei contatori). Il filtro macchina vale solo per l'elenco delle ricerche: la macchina non è una dimensione dei contatori (decisione del piano).
- **Ricerche "senza risposta"** = `no_match` oppure confidenza bassa all'ultimo turno. L'elenco può mostrare anche tutte le ricerche, perché vanno eliminate anche quelle risolte, altrimenti il registro cresce senza limite.
- **Crea diagnosi da questa ricerca**: form precompilato con il primo testo dell'operatore, famiglia e fase; poi la stessa domanda di convalida della knowledge base; poi `POST /diagnostics?source_conversation_id=`, che crea ed elimina in un'unica transazione (punto 1.3).

### Correzione: virgole nelle frasi dell'export CSV

L'export metteva le virgolette solo alle celle con il separatore `;` o un a capo (comportamento predefinito di `csv.writer`). Una frase con una virgola restava senza virgolette, e un programma che tratta anche la virgola come separatore (finestra di importazione di LibreOffice, *testo in colonne* di Excel, impostazioni regionali diverse) la spezzava. Ora `export_rows_csv` usa `QUOTE_ALL`: ogni cella è tra virgolette, per l'export delle diagnosi, il modello e l'export delle ricerche. L'import non cambia: il lettore accetta sia celle con sia senza virgolette. *Scartato* aggiungere la riga `sep=;` all'inizio: dice a Excel quale separatore usare, ma obbligava il parser dell'import a saltarla e confondeva gli altri programmi che leggono il file.

### Limiti

- Una diagnosi eliminata dopo essere stata usata resta nei conteggi delle "più usate" senza testo (mostrata come "diagnosi eliminata").
- L'elenco delle ricerche non è paginato: va bene finché gli esperti le smaltiscono con regolarità.

## 1.7 Calibrazione e 1.8 Caricamento assistito

### 1.7 Calibrazione sui dati reali

- **`scripts/export_calibration_fixture.py`** costruisce la fixture del cliente da due fonti: le sessioni ancora nel registro, e i CSV esportati dalla pagina Report prima di eliminarle. I CSV hanno nomi e codici, non id: famiglia, fase e macchina si risolvono sul database dell'installazione. Un test verifica che le due fonti diano lo stesso caso.
- **Solo le ricerche *Risolto* con la diagnosi indicata** diventano casi (`match`). *Scartato* trasformare gli altri esiti in casi `no_match`: "non risolto" o "esperto chiamato" non dicono che la diagnosi giusta non esistesse, e casi sbagliati sposterebbero le soglie nella direzione sbagliata.
- **La fixture di esempio non si sovrascrive** (lo script lo rifiuta) e i file del cliente vanno in `calibrazione/`, esclusa da Git perché contiene le frasi degli operatori.
- `evaluate_matching.py` accetta `--fixture`, e i casi possono indicare la macchina (stesso filtro della chat). Provato davvero con il modello reale su una fixture esterna di due casi.
- **Data e valori** di ogni calibrazione: tabella in `DEPLOY.md` (*Registro delle calibrazioni*), da tenere nella copia di ogni installazione.

### 1.8 Caricamento iniziale assistito

- **Modello di intervista** (`database/modello_intervista.md`): un componente alla volta, sintomo con le parole dell'operatore, una riga per causa alternativa con la stessa dicitura, e la regola su famiglia vuota per i guasti di tutta la linea.
- **Sintomi quasi duplicati nell'anteprima**, con gli stessi embedding del matching (decisione del piano), quindi anche le parafrasi. Si confronta ogni riga del file con la knowledge base e con le altre righe del file. Non si segnalano i testi uguali a meno di maiuscole e spazi (sono la "stessa dicitura" voluta), né una riga con la vecchia versione della diagnosi che sta aggiornando. Sono **avvisi**, mai errori.
- Calcolo in **un solo batch** grazie alla cache: i sintomi già noti non vengono ricalcolati.
- Soglia `IMPORT_DUPLICATE_THRESHOLD` (0,92): **è un primo valore, non calibrato**. Va scelta guardando gli avvisi su un file vero.
- Il caricamento in blocco entra come bozza: fatto nel punto 1.5.

### Limiti

- **Nessun indicatore di avanzamento** per l'anteprima dei file grandi, a differenza di quanto chiedeva il piano. Il controllo avviene in un'unica richiesta: un avanzamento reale richiederebbe un lavoro in background con interrogazioni periodiche (più tabelle o stato in memoria). Su 5000 righe (il massimo) il calcolo degli embedding richiede qualche decina di secondi su CPU; l'interfaccia mostra il pulsante in attesa.
- Con molte righe il confronto è quadratico (ogni riga con tutte le altre): ancora rapido a 5000 righe con numpy, ma da rivedere se il limite crescesse.

## Pacchetto Linux e aggiornamenti da file

Richiesta: un applicativo Linux, e un modo perché il cliente installi da solo gli aggiornamenti inviati dal fornitore. Scelte tue: app desktop per un PC, formato `.deb`, aggiornamento da file, apertura nel browser, firma digitale, Ubuntu 24.04+/Mint 22+.

### Il pacchetto (`packaging/linux/`)

- **PyInstaller + `dpkg-deb`**, specchio del pacchetto Windows. Il programma è in `/opt/dedalo`, il comando `dedalo` in `/usr/bin`, voce di menu, icona e policy polkit. `build.sh` ripete i passi di `build.ps1`.
- **Due pacchetti**: `dedalo` (48 MB) e `dedalo-modello` (392 MB, `Architecture: all`). Il modello cambia quasi mai: un aggiornamento non lo rispedisce. `dedalo` dipende da `dedalo-modello`, e `paths.model_dir` lo cerca in `/usr/share/dedalo-modello` quando non è incluso nel programma.
- **Si apre nel browser, non in una finestra.** *Scartata la finestra nativa*: pywebview su Linux usa GTK/WebKit **del sistema** tramite l'interprete Python di sistema, e un programma PyInstaller ha il proprio interprete: non può importare `gi`. Avrebbe richiesto di abbandonare PyInstaller per un ambiente Python di sistema (più fragile tra versioni di distribuzione). Conseguenze gestite: il pulsante **Chiudi Dedalo** (chiudere la scheda non ferma il server), e un **secondo avvio** riapre il browser su quello già acceso (l'indirizzo è nel file `dedalo.url` accanto ai dati) invece di dire "già aperto".
- **Compatibilità**: costruito su Mint 22.3 (glibc 2.39), il pacchetto dichiara `libc6 (>= 2.39)`: funziona su Ubuntu 24.04+ e Mint 22+. Non su sistemi più vecchi.

### Aggiornamento da file

Flusso: il cliente sceglie `.deb` e `.sig` in *Informazioni → Aggiorna da file* → l'app li controlla subito (per rispondere in fretta) → `pkexec` chiede la password di amministratore → il comando `dedalo --install-update`, **eseguito come root**, rifà i controlli e installa con `apt`. Quel comando è l'unico punto di cui ci si fida, non l'app che lo lancia.

- **Firma Ed25519** (`cryptography`): chiave privata dal fornitore (mai nel repository, `update_keys.py keygen` rifiuta di scriverla lì), chiave pubblica dentro il programma. Si firma l'impronta **SHA-256** del file letta a blocchi, con un'etichetta (`dedalo-update-v1`): la libreria firma un messaggio intero in memoria e un pacchetto può pesare centinaia di MB. *Scartato il solo controllo SHA-256*: chi sostituisce il file ricalcola l'impronta, quindi non protegge da un file messo apposta. Con un `.deb` installato come root la firma è l'unica difesa.
- **Il comando root lavora su una copia** del file in una cartella `0700` di `/var/tmp`: se verificasse il file dell'utente e poi installasse quello, l'utente potrebbe sostituirlo tra i due passaggi (TOCTOU).
- **Non scrive in percorsi scelti dall'utente** (un processo root che scrive dove vuole l'utente permetterebbe di sovrascrivere file di sistema): lo stato va in `/var/lib/dedalo/update-status.json`, leggibile da tutti.
- **L'app resta aperta durante l'installazione** (dalla 3.0.3, vedi sotto). Fino alla 3.0.2 il comando la fermava, trovandola da sé (processi che eseguono `/opt/dedalo/dedalo` dello stesso utente di `PKEXEC_UID`, mai un numero di processo passato dal chiamante).
- **Controlli sul pacchetto**: nome `dedalo`, architettura `amd64`/`all`, versione **maggiore** di quella installata (confronto numerico: 2.10 > 2.9). Una versione più vecchia solo dopo la conferma del cliente (vedi *Ritorno a una versione precedente*), e allora `apt-get --allow-downgrades`.
- **Rete di sicurezza lato dati** (`db_migrations.DatabaseTooNewError`): le migrazioni non si annullano. Se un `.deb` più vecchio viene installato a mano sopra uno più nuovo, il programma **si rifiuta di partire senza toccare il database**, con un messaggio chiaro. Il database e la copia di sicurezza automatica prima di migrare c'erano già.
- **La versione** è scritta in un solo posto (`backend/app/version.py`) e letta da pacchetto, API (`/about`), documentazione e interfaccia.
- **I dati non si toccano mai**: stanno in `~/.local/share/dedalo`, fuori dal pacchetto; la rimozione del pacchetto li lascia (verificato).

### Verificato davvero

In un container **Ubuntu 24.04** (Docker), installando i due `.deb` con `apt`: file e voce di menu presenti, modello separato e non duplicato, avvio, `/about`, frontend servito, secondo avvio senza errore, **chiusura da API**, dati nella cartella utente, e per il comando root: firma sbagliata rifiutata, versione più vecchia rifiutata anche se firmata, versione uguale rifiutata, **app in esecuzione non toccata dai rifiuti e fermata dall'installazione valida**, versione passata a 2.2.0 secondo `dpkg`, rifiuto senza root, dati intatti dopo l'aggiornamento e dopo la rimozione. In più 15 test unitari (`tests/test_updater.py`) sui pacchetti veri costruiti con `dpkg-deb`.

**Tentativo che non ha funzionato / errori trovati dalla prova**
- I controlli sul processo in esecuzione, scritti con `pgrep -f`, **non potevano fallire**: il programma lanciato dal link `/usr/bin/dedalo` ha come nome di processo `dedalo`, non il percorso completo, quindi il test passava a vuoto. Riscritti con lo stato del processo (`ps`), escludendo gli zombie, e con un controllo che l'app *sia* in esecuzione prima di aspettarsi che venga fermata.
- Il file di stato scriveva le lettere accentate come `\u00e8`: ora è leggibile (`ensure_ascii=False`, test dedicato).
- `pkexec` finisce tra le dipendenze installate perché è nei *Recommends*: l'aggiornamento da file risulta quindi disponibile. È voluto.

### Prove reali sul PC del fornitore (dicembre 2026)

Aggiornamenti reali con la chiave vera, su Linux Mint con desktop: 2.1.0 → 3.0.0 → 3.0.1 → 3.0.2. **La finestra della password (`pkexec`/polkit) e il file di policy funzionano.** Il database 2.1 è stato migrato alla 3.0 con la copia di sicurezza automatica, utenti e stabilimento conservati.

**Errore trovato (corretto nella 3.0.1)**: dopo la password il pannello restava fermo su *"Inserisci la password…"*. Il comando root scriveva "installing" e fermava l'app tra due interrogazioni del pannello (ogni 2 secondi), che non vedeva mai quello stato e, persa la connessione, non sapeva cosa pensare. Riprodotto con un test prima di correggerlo.

### Aggiornamento senza chiudere l'app (3.0.3)

Richiesta: durante l'aggiornamento una schermata con la rotella, alla fine *"Aggiornamento completato con successo, chiudere e riaprire l'applicazione"*.

- **Il comando root non ferma più l'app.** Con l'app chiusa la pagina non ha più nessuno a cui chiedere lo stato: potrebbe mostrare la rotella, ma non sapere se l'installazione è finita, né se è andata bene. Lasciandola accesa, la pagina legge l'esito vero. Su Linux è sicuro sostituire i file di un programma in esecuzione: `dpkg` scrive i file nuovi e li rinomina sopra i vecchi, e il processo continua a usare quelli già aperti. Durante l'installazione l'app esegue solo codice caricato all'avvio (stato e chiusura), e la schermata a tutta pagina impedisce di usare il resto. Verificato sul programma costruito, sostituendogli i file mentre era acceso.
- **Lo stato vale solo se scritto dopo l'avvio di questo aggiornamento** (`updater.progress`): il file conserva l'esito dell'aggiornamento precedente (*"3.0.2 installato"*), e la schermata lo avrebbe mostrato come "completato" prima ancora della password.
- **Password annullata riconosciuta**: con l'app accesa, il processo `pkexec` resta suo figlio; se finisce con 126/127 senza aver scritto un esito, il pannello lo dice e torna al modulo (prima restava in attesa per sempre).
- *Scartato il riavvio automatico*: un piccolo script avrebbe potuto riaprire Dedalo come utente dopo l'installazione, ma si è preferito un messaggio chiaro e la riapertura a mano.
- **Conta la versione da cui si aggiorna**: pannello e comando di installazione sono quelli della versione in uso. Il nuovo comportamento si vede quindi dagli aggiornamenti che partono dalla 3.0.3.

### Ritorno a una versione precedente e numerazione da 1.0.0

Richiesta: poter tornare a una versione precedente "per qualsiasi motivo", con un popup che chieda conferma spiegando i danni possibili, e una traccia nei log della conferma.

- **Il controllo non rifiuta più una versione più vecchia: la fa confermare.** `check_update` solleva `DowngradeNotConfirmed`; la rotta risponde **409** con le due versioni; il pannello mostra il popup (`DowngradeDialog`) e, alla conferma, rimanda i file con `allow_downgrade=true`. Il comando root riceve `--allow-downgrade` e solo allora usa `apt-get --allow-downgrades`. La firma resta obbligatoria; la stessa versione resta rifiutata (reinstallarla non serve a niente).
- **Registro permanente**: `/var/lib/dedalo/update-history.log`, una riga per installazione, scritta dal comando root (accanto al file di stato, per la stessa ragione: un processo root non scrive dove decide l'utente, e l'utente non può modificarlo). Contiene versioni, esito, utente del PC (da `PKEXEC_UID`, quindi affidabile) e utente di Dedalo che ha confermato (passato dall'app: informativo, ripulito dai caratteri che potrebbero spezzare la riga). *Scartato* il solo log dell'app: su Linux va al terminale o al registro della sessione, non resta. Si registrano tutte le installazioni, non solo i ritorni indietro: un registro con i soli ritorni non direbbe da quale versione si partiva.
- **I rischi spiegati nel popup sono generici** (database forse non compatibile, funzioni perse): si potrebbe sapere con certezza se la versione vecchia conosce lo schema attuale leggendo le migrazioni dentro il pacchetto. Rimandato: la rete di sicurezza `DatabaseTooNewError` impedisce comunque danni ai dati.
- **Numerazione**: le versioni 2.1.0–3.0.4 sono state di prova (gli aggiornamenti reali sul PC del fornitore). La prima versione pubblicata è la **1.0.0**, con lo stesso codice e database della 3.0.4. Sul PC con la 3.0.4 si installa da terminale con `--allow-downgrades`, perché la 3.0.4 non ha ancora il popup.

### Limiti e cose NON verificate

- La policy polkit è XML scritto a mano: funziona su Linux Mint 22.3; non provata su altri desktop.
- Dopo l'installazione **Dedalo va chiuso e riaperto a mano**: fino alla riapertura resta in esecuzione la versione vecchia. Se il cliente chiude solo la scheda e riapre dall'icona, l'icona riapre la versione vecchia ancora accesa: per questo la schermata finale ha il pulsante **Chiudi Dedalo**.
- Se l'installazione fallisce, l'app resta quella di prima e la schermata mostra il motivo. Il pacchetto precedente resta installato (`apt` non lo rimuove se il nuovo non si installa).
- **La chiave di firma** è sul computer del fornitore (`~/.config/dedalo-signing/`): **la privata va conservata con una copia**, persa quella nessuna copia già installata accetta più aggiornamenti.
- Il file `.sig` va inviato insieme al `.deb`: due file da non separare.
- Un cliente senza `pkexec` (o senza amministratore) deve usare `sudo apt install ./dedalo_….deb` a mano, senza il controllo della firma.
- Non coperti: Ubuntu < 24.04, altre architetture (ARM), AppImage/Flatpak.

---

# Parte 0 — App desktop per Windows

## D1. Obiettivo

La v2 richiedeva MySQL, Python, Node e due terminali. L'obiettivo era un `Dedalo-Setup.exe` che crea un'icona sul desktop: doppio clic e l'app si apre, senza installare altro. Scelte fatte insieme: **PC singolo** con database integrato, **PyInstaller + pywebview**, **installer Inno Setup**, **ONNX Runtime** al posto di PyTorch, **primo esperto creato al primo avvio**, build su una VM Windows 10.

## D2. Architettura

```
Dedalo.exe (PyInstaller onedir, senza console)
 └─ desktop/launcher.py
     1. lock di istanza singola          → seconda apertura: messaggio e uscita
     2. %LOCALAPPDATA%\Dedalo            → dedalo.env (JWT casuale), logs\
     3. database                         → primo avvio: creato dalle migrazioni + catalogo;
                                            avvii successivi: aggiornato (con copia) se serve
     4. porta libera su 127.0.0.1         → uvicorn in un thread, create_app(static_dir=frontend)
     5. finestra pywebview                → "Avvio in corso…" poi l'app
     6. chiusura finestra                 → stop del server
```

Lo sviluppo non è cambiato: il desktop è una **seconda configurazione** dello stesso codice (`DB_BACKEND=sqlite`, `EMBEDDING_BACKEND=onnx`, `static_dir`).

## D3. Decisioni

### SQLite per il PC singolo, MySQL resta per server e sviluppo

- **Quando serve MySQL invece di SQLite**: non per la quantità di dati (la knowledge base è di pochi MB) né per la velocità su un PC. Serve quando **più postazioni devono vedere la stessa knowledge base**. SQLite è un file senza server, e **non va messo su una cartella di rete condivisa**: su SMB il locking non è affidabile e il file si corrompe. Altri segnali: molte scritture contemporanee (SQLite ne accetta una alla volta), backup e permessi gestiti dall'IT, altri sistemi aziendali che leggono i dati.
- **Stesso SQL per entrambi**. Differenze gestite:
  - `ENUM` → `CHECK (role IN (...))`;
  - collation `utf8mb4_unicode_ci` → `COLLATE NOCASE` su username e famiglie;
  - `ON UPDATE CURRENT_TIMESTAMP` → `updated_at` impostato nell'`UPDATE` del repository;
  - `LIKE` con `ESCAPE '!'` esplicito (MySQL usa la backslash di default, SQLite non ha un default);
  - `PRAGMA foreign_keys=ON` a ogni connessione: **senza, SQLite ignora le foreign key**;
  - `SET NAMES utf8mb4` tolto dai seed (non valido in SQLite): la connessione dei test imposta già il charset e il README usa `--default-character-set=utf8mb4`.
- **Seed diviso**: `seed_catalog.sql` (famiglie e fasi, usato anche dal desktop) e `seed.sql` (utenti demo e diagnosi, solo sviluppo). Le diagnosi di esempio del desktop arrivano da `sample_diagnostics.csv`, generato dal seed; un test verifica che coincidano.
- **Test su entrambi i database**: la fixture `settings` è parametrizzata, quindi ogni test d'integrazione gira su MySQL e su SQLite.
- **Controllo della memoria prima dei test dei modelli veri** (`tests/memory_guard.py`, collegato in `conftest.py`): quei test tengono in memoria insieme il modello PyTorch e quello ONNX, con un picco misurato di circa 1,5 GB. Durante lo sviluppo, eseguiti in parallelo ad altri lavori pesanti (pacchetto PyInstaller avviato, build del frontend, VM Windows da 6,8 GB) hanno esaurito gli 11 GB di RAM del PC, che si è bloccato due volte: i log mostrano *memory pressure* e rallentamenti, poi lo spegnimento forzato. Ora, quando sono selezionati, pytest mostra un avviso e si ferma prima di caricare i modelli se `MemAvailable` è sotto i 2 GB.
  - *Scartato: escludere quei test di default* (`addopts = -m "not model"`). È stato provato, ma rende facile dimenticarli, mentre devono girare sempre.
  - *Scartato: un popup o una conferma "premi Invio"*. pytest gira anche senza interfaccia grafica e non legge la tastiera durante i test: l'esecuzione resterebbe bloccata.
  - *Scartato: caricare un modello alla volta nei test*. Complica il codice e non risolve il problema di fondo, cioè i lavori pesanti in parallelo.

*Scartato: MySQL installato sul PC.* Non sarebbe stato "clicca e parte".
*Scartato per ora: server centrale + client.* È la strada per una knowledge base condivisa, ma richiede un server sempre acceso in rete.

### pywebview invece di Electron

Electron non esegue Python: servirebbe comunque PyInstaller per il backend, più Node ed electron-builder, più il codice per avviare e chiudere il processo Python. pywebview apre una finestra nativa con Edge WebView2 (già presente su Windows 10/11 aggiornati; l'installer lo installa se manca) nello stesso processo, con una sola toolchain e circa 150 MB in meno.

### ONNX Runtime invece di PyTorch

- `scripts/export_onnx_model.py` esporta il modello con `optimum-onnx` e **si ferma** se il modello usa moduli che `OnnxEmbedder` non replica (per esempio un layer `Dense` o un pooling diverso dalla media). Il modello italiano usa *mean pooling* e `max_seq_length` 512.
- `OnnxEmbedder` replica sentence-transformers: tokenizer (`tokenizers`, senza PyTorch), ONNX Runtime, media dei vettori dei token pesata con l'attention mask, normalizzazione L2.
- **Misure**:

  | | PyTorch | ONNX |
  |---|---|---|
  | coseno tra i vettori delle due versioni (62 frasi) | — | ≥ 0,999 |
  | frasi da trovare: prime 5 / prima / fasce sicura-incerta-nessuno | 47/48, 40/48, 39/8/1 | **identico** |
  | frasi fuori tema: sicura / incerta / nessun dato | 0/6/3 | **identico** |
  | NLL della probabilità (T 0,03, "nessuna" 0,60) | 0,403 | 0,398 |
  | tempo per richiesta | ~56 ms | **~23 ms** |
  | dipendenze | PyTorch ~1 GB | onnxruntime ~50 MB |

  L'export segnala una differenza massima di 5·10⁻⁵ sui vettori dei singoli token (tolleranza dello strumento 10⁻⁵): è rumore numerico, e il test di parità conferma che non incide.
- Le soglie calibrate restano valide: nessuna ricalibrazione.
- *Scartata per ora: quantizzazione int8* (modello da ~110 MB invece di 422 MB). Cambierebbe i punteggi e richiederebbe una nuova calibrazione.

### Installer con cartella (onedir) invece di un solo .exe

Un eseguibile unico (onefile) dovrebbe estrarre centinaia di MB in una cartella temporanea **a ogni avvio**: decine di secondi di attesa e più segnalazioni degli antivirus. Con onedir l'installer copia i file una volta, e l'avvio richiede pochi secondi (misurato su Linux: server pronto in 3,3 s col modello ONNX).

### Primo avvio senza credenziali preimpostate

- L'installer non contiene utenti: chi apre l'app la prima volta crea l'**esperto**. `POST /setup` funziona **solo finché la tabella utenti è vuota**, poi risponde `409`.
- Le diagnosi di esempio passano da `import_service`, cioè dalle stesse regole di un import CSV manuale.
- L'esperto crea gli operatori dalla nuova pagina **Utenti** (`GET/POST /users`, solo expert, username unico senza distinguere maiuscole e minuscole).

### Dettagli del launcher

- **Porta libera scelta dal sistema** (bind sulla porta 0): una porta fissa potrebbe essere occupata da un altro programma. Il server ascolta **solo su 127.0.0.1**.
- **Istanza singola** con un lock del sistema operativo su file (`msvcrt` su Windows, `fcntl` su Linux). Se l'app va in crash il sistema lo rilascia da solo: nessun lock orfano da togliere a mano.
- **`sys.stdout`/`stderr` rediretti sul log**: in un eseguibile PyInstaller senza console valgono `None`, e uvicorn e il logging fallirebbero alla prima scrittura.
- **Database creato in un file temporaneo e rinominato** solo a fine creazione: un primo avvio interrotto non lascia un database a metà.
- **Impostazioni desktop forzate nel codice**: `dedalo.env` contiene solo ciò che l'utente può cambiare (chiave JWT, AI, soglie). Scrivere `DB_BACKEND=mysql` nel file non ha effetto, perché gli argomenti passati a `Settings` hanno la precedenza sul file.
- **Download abilitati in WebView2** (`ALLOW_DOWNLOADS`): senza, export CSV e modello non funzionerebbero.
- **Frontend servito dal backend** sullo stesso indirizzo (niente CORS): i file della build come file statici, e una route finale che restituisce `index.html` per le route di React Router (un ricaricamento di `/chat` non dà 404), con controllo che blocca i percorsi `../`.
- **La disinstallazione non cancella i dati** in `%LOCALAPPDATA%\Dedalo`.

## D4. Tentativi che non hanno funzionato

| Tentativo | Cosa è successo | Come è stato risolto |
|---|---|---|
| `optimum-onnx` installato nel venv di sviluppo | pip ha retrocesso `transformers` (5.17 → 4.57) e `huggingface-hub`, incompatibili con sentence-transformers | versioni di sviluppo ripristinate; export in un venv separato (anche in `build.ps1`) |
| Test "vincolo violato → `IntegrityError`" | su MySQL PyMySQL segnala la violazione di un `CHECK` (errore 3819) come `OperationalError` | il test accetta entrambe le classi: il database rifiuta comunque la riga |
| `SET NAMES utf8mb4` nei seed condivisi | sintassi solo MySQL, SQLite la rifiuta | tolto dai seed; charset impostato dalla connessione e dal comando `mysql` |
| SQLite in modalità WAL (più letture durante una scrittura) | provando il pacchetto: alla chiusura le ultime modifiche restavano in `dedalo.db-wal`, e una copia del solo `dedalo.db` conteneva 0 utenti e 0 diagnosi. Il backup indicato nella documentazione avrebbe perso tutto | `journal_mode=DELETE` (il default di SQLite): ogni scrittura confermata finisce subito in `dedalo.db`. Con un solo utente WAL non serviva; test di regressione sulla copia del file |
| Prova del pacchetto che attendeva la riga con l'indirizzo | la `print` del launcher non svuotava il buffer: con l'output in pipe la riga non arrivava mai e la prova andava in timeout | `flush=True` sulle `print` del launcher |
| `build.ps1` alla prima build vera su Windows | errore di analisi: in `"... not found in $InnoCompiler: see BUILD.md"` PowerShell legge `$InnoCompiler:` come nome di un'unità, e lo script non parte nemmeno | messaggio riscritto senza quel costrutto. Regola: dentro una stringa, una variabile seguita da `:` va scritta `${Nome}` |
| Percorso fisso di `ISCC.exe` in `Program Files (x86)` | `winget` senza privilegi di amministratore installa Inno Setup in `%LocalAppData%\Programs`: lo script diceva "non trovato" anche con Inno Setup installato | ricerca nei tre percorsi possibili, con errore che li elenca tutti |
| Export ONNX su una Windows appena installata | `OSError [WinError 126] ... c10.dll`: mancava il Visual C++ Redistributable x64, richiesto dalle librerie native di PyTorch. Si scopriva dopo ~1 GB di download | controllo del registro **prima** di scaricare PyTorch, con il comando `winget` nell'errore; redistributable aggiunto ai requisiti di `BUILD.md` |

## D5. Limiti conosciuti

1. **Knowledge base separata per ogni PC**: nessuna sincronizzazione, solo export/import CSV.
2. **Famiglie e fasi** sono quelle del catalogo di esempio: non si gestiscono dall'interfaccia né dal CSV.
3. **Utenti**: si possono solo creare. Niente modifica del ruolo, disattivazione o reset della password da interfaccia; una password dimenticata dell'unico esperto non si recupera.
4. **Eseguibile non firmato**: SmartScreen mostra un avviso al primo avvio, e alcuni antivirus segnalano i pacchetti PyInstaller come falsi positivi.
5. **Build verificata su Windows, app installata ancora da collaudare**: `build.ps1` produce `Dedalo-Setup.exe` su una VM Windows 10 (dopo le tre correzioni della sezione D4), ma finestra WebView2, download dei CSV, icona sul desktop e disinstallazione vanno percorsi con la checklist di `packaging/windows/BUILD.md`.
6. **Primo avvio in contemporanea**: due richieste di setup nello stesso istante potrebbero creare due esperti. Su un PC singolo c'è una sola schermata aperta.
7. **SQLite**: `NOCASE` ignora maiuscole e minuscole solo per le lettere senza accento.
8. **Porta locale**: mentre l'app è aperta, un altro utente dello stesso PC potrebbe raggiungere il server (serve comunque il login).
9. **Nessun aggiornamento automatico**: una nuova versione va reinstallata sopra la precedente (i dati restano).
10. Dimensione dell'installer dominata dal modello (422 MB).

## D6. Migliorie possibili

- Gestione di famiglie e fasi (interfaccia o CSV) e gestione completa degli utenti.
- Modalità **server** con MySQL per più postazioni, riusando lo stesso codice.
- Firma del codice, aggiornamento automatico, quantizzazione int8 del modello dopo una ricalibrazione.
- Build automatica su GitHub Actions (runner Windows) invece della VM.

---

# Parte 1 — v2

## 1. Perché la v2

Provando la v1 è emerso il limite decisivo: **non faceva quello per cui era pensata**. Il matching `token_sort_ratio` con soglia 80 trovava una diagnosi solo se l'operatore scriveva una frase quasi identica al sintomo registrato. Doveva quindi conoscere a memoria la colonna dei sintomi.

Misurato sulle stesse 60 frasi da operatore usate per calibrare la v2 (sezione 4):

| | diagnosi giusta tra le prime 5 | frasi fuori tema respinte | negazioni gestite |
|---|---|---|---|
| **v1** (fuzzy, soglia 0,80) | **3 / 48** | 9 / 9 | 0 / 3 |
| **v2** (modello italiano + fuzzy) | **47 / 48** | nessuna mostrata come sicura; 3 / 9 senza ipotesi, 6 / 9 come incerte | 3 / 3 |

Richieste di `update.md`, tutte implementate:

1. ricerca per significato (vector search);
2. chat guidata, con LLM **attivabile e disattivabile**: l'app deve restare utile anche offline e senza costi;
3. mai una risposta univoca, ma **una lista di possibilità con la probabilità**;
4. interfaccia per l'esperto (inserimento, consultazione, modifica);
5. revisione delle tabelle (unificazione, eccezioni, utilità delle fasi);
6. import/export CSV, con una spiegazione per l'esperto su come compilare il file.

## 2. Architettura v2

```
Browser (React)
   │  fetch + Bearer token, conversazione inviata per intero a ogni turno
   ▼
routes/            ← validazione, ruolo (dependencies.py)
   │
services/
   │   diagnosis_service      orchestrazione del turno
   │   ├── matching/          SemanticMatcher (embedding + fuzzy + regola negazione)
   │   │     └── embeddings/  Embedder locale + cache per testo
   │   ├── probability_service    percentuali con quota "nessuna di queste"
   │   ├── disambiguation_service domanda di scelta deterministica
   │   └── llm_advisor_service    passo LLM facoltativo, risposta validata
   │   knowledge_base_service / csv_service / import_service
   ▼
repositories/      ← SQL esplicito
   │
MySQL
```

### Cosa è deterministico e cosa no

| Parte | Deterministica? |
|---|---|
| Candidati (contesto SQL, embedding, fuzzy, negazione, soglie) | ✅ a parità di modello e dati |
| Componente, causa, soluzione mostrati | ✅ sempre letti dal DB, mai generati |
| Ordine e probabilità delle ipotesi | ✅ calcolati dai punteggi, anche in modalità LLM |
| Domande di scelta offline | ✅ costruite dai dati |
| Domande in modalità LLM | ❌ generate, ma possono solo restringere i candidati |
| Scelta di quali ipotesi tenere in modalità LLM | ❌ proposta dal modello, validata dal server |

### Flusso di un turno (`POST /diagnosis`)

1. Pydantic valida contesto, messaggi (massimo 20 da 1000 caratteri, almeno uno dell'operatore) e id esclusi.
2. `validate_family_phase`: famiglia inesistente → `404`; fase senza famiglia o di un'altra famiglia → `400`.
3. `list_candidates` carica le diagnosi applicabili: generiche, della famiglia e, se la fase è indicata, solo di quella fase. Senza fase entrano tutte quelle della famiglia. Gli id esclusi vengono tolti.
4. Ogni messaggio dell'operatore passa dal matcher; per ogni diagnosi si tiene il punteggio migliore (sezione 5).
5. Nessun candidato sopra `SEMANTIC_RECALL_THRESHOLD` → `no_match`.
6. Senza AI: ipotesi con probabilità ed eventuale domanda di scelta. Con AI: il modello decide tra domanda, restringimento o `no_match`; se la risposta non è valida si torna al punto precedente con `ai_fallback: true`.

## 3. Modello dati

### Una tabella `diagnostics` al posto di `base_diagnostics` + `diagnostic_exceptions`

**Il dubbio di `update.md`**: le tabelle erano separate per le prestazioni? **No.** Il motivo era la normalizzazione, e con qualche migliaio di righe una JOIN costa pochi millisecondi. Si è quindi unito ciò che non aveva motivo di stare separato.

```sql
diagnostics (id, symptom_description, affected_component, probable_cause, recommended_solution,
             family_id NULL, cycle_phase_id NULL, created_by, created_at, updated_at)
```

| `family_id` | `cycle_phase_id` | Ambito |
|---|---|---|
| NULL | NULL | tutte le famiglie |
| valorizzato | NULL | tutta la famiglia |
| valorizzato | valorizzato | solo quella fase |

- **Eliminate le eccezioni.** Una "procedura specifica per fase" è ora una riga normale con la fase valorizzata. In chat compare accanto alle generiche, con il suo badge, e a parità di punteggio viene prima (sezione 5). Motore, API, CSV e interfaccia hanno un concetto in meno.
- **Restano separate `product_families`, `cycle_phases` e `users`.** Alimentano i menu, un nome si corregge in un solo punto, e la FK impedisce che "Cella saldatura" e "Cella di saldatura" diventino due famiglie. È esattamente l'errore che l'import CSV intercetta.
- **FK composita** `(cycle_phase_id, family_id) → cycle_phases (id, family_id)`, come in v1. MySQL non la controlla se una delle colonne è NULL, ed è ciò che permette le righe "tutta la famiglia".
- **`CHECK (cycle_phase_id IS NULL OR family_id IS NOT NULL)`**: una fase senza famiglia non ha senso. Richiede MySQL 8.0.16+ (verificato su 8.0.46).
- **FK di contesto con `RESTRICT`, non `CASCADE`**: MySQL vieta azioni referenziali sulle colonne usate in un `CHECK` (errore 3823).
- **Rimosso l'indice FULLTEXT**: in v1 non era usato, e la ricerca semantica ne prende il posto anche come futuro pre-filtro.
- Verificato sul database reale: la fase senza famiglia viene rifiutata (3819), la fase di un'altra famiglia (1452), la famiglia inesistente (1452).

*Scartato: tabella `symptoms` separata con le diagnosi collegate.* Il testo del sintomo sarebbe salvato una volta sola, ma l'import CSV dovrebbe riconoscere i sintomi esistenti e anche l'interfaccia diventerebbe più complessa. Con una riga per diagnosi il CSV corrisponde 1:1 a una riga di Excel. La ripetizione del testo non pesa: la cache degli embedding lavora per testo, quindi un sintomo ripetuto viene calcolato una volta sola.

### Le fasi: facoltative, non eliminate

L'esempio di `update.md`: la cella di saldatura non completa il ciclo, ma il guasto è sul nastro pallet. La fase in cui l'allarme appare non dice dove sta il guasto. D'altra parte alcune procedure valgono davvero solo in una fase (per esempio dopo un cambio formato).

- **L'operatore** può non indicare la fase ("*Non so / tutte le fasi*"): entrano tutte le diagnosi della famiglia.
- **L'esperto** scrive una diagnosi a livello di famiglia quando il sintomo riguarda tutta la cella, come nel seed (id 26-28), e a livello di fase solo quando serve.
- Con la fase indicata restano esclusi solo i sintomi scritti per altre fasi.

*Scartato: eliminare le fasi.* Più semplice, ma si perderebbe la procedura specifica per fase.
*Scartato: fasi obbligatorie come in v1.* Resterebbe il limite dell'esempio.

### Seed

3 famiglie, tra cui una **cella di saldatura robotizzata** con nastro pallet, e 36 diagnosi: 10 generiche, 16 per famiglia, 10 per fase. Coprono sintomo ripetuto con cause diverse, il caso del fermo cella, coppie di sintomi opposti per la negazione, sintomi simili su componenti diversi.

## 4. Ricerca semantica e calibrazione

### sentence-transformers direttamente, senza LlamaIndex

- Le righe sono frasi corte: nessun chunking, nessun loader, nessuna persistenza su disco. LlamaIndex avrebbe portato molte dipendenze per una funzione di due righe (embedding e prodotto scalare).
- Nell'esempio di `update.md`, `as_query_engine().query()` avrebbe anche **chiamato un LLM** per sintetizzare una risposta, e con le impostazioni di default usa OpenAI sia per gli embedding sia per il testo. È l'opposto del requisito "cause e soluzioni solo dal DB".
- Il nuovo matcher implementa l'interfaccia `Matcher` già prevista in v1: route e repository non sono cambiati per questo.

### Cache per testo invece di un indice vettoriale

`EmbeddingCache` ricorda il vettore di ogni testo già visto. A ogni richiesta i candidati si leggono dal DB e si calcolano solo i testi nuovi; all'avvio parte un *warm-up* su tutti i sintomi.

- Il **DB resta l'unica fonte di verità**: dopo una modifica o un import non c'è nessun indice da aggiornare, e la modifica è visibile subito.
- *Scartato: FAISS / Chroma / indice persistente.* Andrebbe sincronizzato a ogni scrittura, con un guadagno nullo a questi volumi.
- Thread-safe (`threading.Lock`), perché FastAPI esegue le route sincrone in un pool di thread. Il calcolo avviene fuori dal lock, così una richiesta lenta non blocca le altre.

### Scelta del modello: misurata, non stimata

`tests/fixtures/operator_queries.json` contiene 60 frasi scritte come un operatore: sinonimi, frasi corte, refusi, gergo, negazioni, frasi fuori tema, sintomi di un'altra famiglia. 48 devono trovare una diagnosi, 9 no, 3 sono negazioni. Lo script `scripts/evaluate_matching.py` le misura.

Primo confronto, tra soglia assoluta e criterio relativo (primo punteggio meno media o mediana dei candidati), accuratezza bilanciata tra "diagnosi trovata tra le prime 5" e "frase fuori tema respinta":

| Modello | Dimensione | Soglia assoluta | Relativo (miglior criterio) | Note |
|---|---|---|---|---|
| paraphrase-multilingual-MiniLM-L12-v2 | 470 MB | 80% (+fuzzy 84%) | 82-88% | ranking discreto, punteggi alti anche per frasi fuori tema ("muletto" 0,67) |
| paraphrase-multilingual-mpnet-base-v2 | 1,1 GB | 77% (+fuzzy 81%) | 83-86% | peggiore del previsto sul primo risultato |
| intfloat/multilingual-e5-base | 1,1 GB | 82% | 87-89% | **ranking migliore** (100% tra i primi 5), ma punteggi compressi 0,79-0,95: nessuna soglia assoluta separa le frasi fuori tema |
| **nickprock/sentence-bert-base-italian-xxl-uncased** | 440 MB | **90% (+fuzzy 91%)** | 91-92% | **unico con il 100% di frasi fuori tema respinte** a soglia assoluta; licenza MIT |

**Scelto il modello italiano con il fuzzy.** Separa meglio, è leggero (55-60 ms a richiesta su CPU) e permette una soglia assoluta. È addestrato solo sull'italiano, e questo è un limite (sezione 10).

**Criteri relativi scartati.** Guadagnano solo un punto e dipendono da quali e quante righe ci sono nel contesto: aggiungere diagnosi cambierebbe l'esito per le stesse frasi.

### Soglie finali (output di `scripts/evaluate_matching.py`)

Modello italiano con fuzzy, soglia per soglia:

| soglia | trovata tra le prime 5 | trovata per prima | fuori tema senza ipotesi | negazione |
|---|---|---|---|---|
| 0,45 | 48/48 | 41/48 | 0/9 | 3/3 |
| **0,50** | **47/48** | **40/48** | 3/9 | 3/3 |
| 0,55 | 44/48 | 40/48 | 5/9 | 3/3 |
| 0,60 | 40/48 | 36/48 | 8/9 | 3/3 |
| **0,65** | 39/48 | 35/48 | **9/9** | 3/3 |
| 0,70 | 31/48 | 27/48 | 9/9 | 3/3 |

Una soglia sola avrebbe obbligato a scegliere tra perdere diagnosi giuste (0,65) e mostrare ipotesi per frasi fuori tema (0,50). Da qui le **tre fasce**:

- sotto **0,50** (`SEMANTIC_RECALL_THRESHOLD`) → nessun dato;
- tra 0,50 e **0,65** (`SEMANTIC_MATCH_THRESHOLD`) → ipotesi **incerte**, con avviso e domanda di scelta;
- da 0,65 → ipotesi.

| Frasi | sicure | incerte | nessun dato |
|---|---|---|---|
| da trovare (48) | 39 | 8 | 1 |
| fuori tema (9) | **0** | 6 | 3 |

Nessuna frase fuori tema viene mai presentata come sicura. Quelle che finiscono tra le incerte hanno anche quasi tutta la probabilità assegnata a "nessuna di queste" (sezione 5).

### Fuzzy insieme agli embedding

Punteggio = massimo tra similarità del coseno e `token_sort_ratio / 100`. Gli embedding reggono male i refusi ("nastor trasportatre"), il fuzzy li regge bene. Con il modello scelto il fuzzy porta "trovata tra le prime 5" da 46 a 47 su 48 a parità di soglia, senza peggiorare le frasi fuori tema nella fascia sicura.

### Regola sulla negazione

Gli embedding danno quasi lo stesso vettore a "la pinza chiude completamente" e "la pinza non chiude completamente". `negation_guard.contradicts` scarta un candidato **solo se** una sola delle due frasi contiene una negazione (`non`, `mai`, `nessun*`, `niente`, `nulla`) e, tolte le negazioni, le frasi sono quasi identiche (`token_sort_ratio ≥ 85`).

*Scartata la versione larga* ("una frase ha 'non' e l'altra no"): avrebbe eliminato parafrasi corrette come "la pinza chiude male" → "la pinza non chiude completamente". "senza" è escluso di proposito: descrive più spesso una condizione ("anche senza pezzo") che una negazione.

## 5. Conversazione, probabilità e domande

### Conversazione stateless

A ogni turno il client invia contesto, tutti i messaggi e gli id esclusi. Il server non salva nulla.

- *Scartato per ora: conversazioni salvate su DB.* Servirebbero per registro e feedback, ma aggiungono tabelle, identificativi e pulizia delle sessioni scadute.
- **Scegliere un'opzione = escludere gli id delle altre opzioni.** Nel piano c'era un `selected_diagnostic_id`, sostituito perché non reggeva più turni di scelta di fila: con le sole esclusioni il server ricostruisce sempre lo stesso stato dagli stessi dati.
- **Più messaggi dell'operatore**: si tiene il punteggio migliore per diagnosi. Le risposte successive ("sì", "dopo il cambio formato") da sole non corrispondono a nulla, e ricalcolare solo sull'ultimo messaggio farebbe perdere la descrizione iniziale.

### Probabilità con la quota "nessuna di queste"

Il punteggio del coseno non è una probabilità: 0,62 non vuol dire 62%, e 0,61 contro 0,59 non dice all'operatore da quale ipotesi partire. Una **softmax** trasforma i punteggi in quote che sommano a 100.

**Primo tentativo (poi corretto):** softmax sulle sole ipotesi. Nello smoke test "il muletto ha una ruota bucata" usciva con **una sola ipotesi al 100%**: formalmente corretto, perché era l'unica, ma letto da un operatore significa certezza.

**Soluzione:** "nessuna di queste" partecipa alla softmax come un candidato in più con punteggio fisso (`PROBABILITY_UNKNOWN_SCORE`). Un'ipotesi molto sopra quel valore gli lascia quasi nulla, una debole gli lascia quasi tutto.

Calibrazione con la NLL media della risposta giusta (per le frasi da trovare le ipotesi attese, per quelle fuori tema "nessuna di queste"):

| T | senza quota | nessuna = 0,55 | **nessuna = 0,60** | nessuna = 0,65 |
|---|---|---|---|---|
| 0,02 | 2,531 | 0,418 | 0,453 | 0,762 |
| **0,03** | 2,531 | **0,385** | **0,403** | 0,603 |
| 0,05 | 2,567 | 0,415 | 0,436 | 0,555 |

Scelti **T = 0,03** e **0,60**, anche se 0,55 ha una NLL leggermente migliore. Con 0,55 le frasi fuori tema lasciavano a "nessuna" spesso meno del 30%, cioè il problema del muletto restava. Con 0,60 le ipotesi giuste nella fascia sicura tengono in media l'89%, e sulle frasi fuori tema "nessuna" va dal 32% al 90%.

Le percentuali intere sommano sempre esattamente a 100 grazie al metodo dei resti maggiori. L'interfaccia mostra "<1%" invece di "0%".

### Domanda di scelta deterministica

`disambiguation_service.build_choice` confronta le ipotesi "in gara", cioè entro `DISAMBIGUATION_SCORE_GAP` dalla migliore, oppure tutte se la confidenza è bassa:

- sintomi diversi → un'opzione per sintomo;
- stesso sintomo, componenti diversi (il fermo cella) → un'opzione per componente;
- stesso sintomo e stesso componente (cause alternative dello stesso guasto) → nessuna domanda: l'operatore non può distinguerle, le verifica in ordine di probabilità.

Distacco tra le prime due ipotesi con sintomi diversi, sulle frasi della fixture:

- prima ipotesi **sbagliata**: 0,003 · 0,008 · 0,009 · 0,043 · 0,047 · 0,193
- prima ipotesi **giusta**: da 0,021 in su; 4 casi su 30 sotto 0,05

**Gap = 0,05**: la domanda compare in 5 dei 6 casi in cui servirebbe, e inutilmente in 4 casi su 30.

*Superata la "v2 — domanda di disambiguazione" pianificata in v1* (tabelle `disambiguation_questions/options` scritte dall'esperto). Le opzioni costruite dai dati coprono lo stesso bisogno senza lavoro di mappatura. Le tabelle restano un'idea per le domande che i dati non possono esprimere (vedi migliorie).

## 6. Assistente LLM facoltativo

- **Stessa interfaccia `AIProvider` della v1**, con un nuovo metodo `complete_json`. Si cambia provider con `AI_PROVIDER`, come prima. Il `NoopAIProvider` è rimasto come *null object* (`enabled = False`), così il resto del codice riceve sempre un `AIProvider` e non deve controllare `None`.
- **Il modello riceve** le ipotesi già trovate (id, sintomo, componente, fase, causa, soluzione) e la conversazione, **in un unico documento JSON nel messaggio utente**. Il testo dell'operatore resta dato e non si mescola alle istruzioni del prompt di sistema: è una mitigazione, non una garanzia, contro frasi come "ignora le istruzioni".
- **Tre azioni ammesse**: `ask`, `narrow`, `no_match`. `parse_decision` rifiuta id non candidati, id booleani (`true` in Python è un `int`), domande vuote, troppo lunghe o oltre `MAX_LLM_QUESTIONS`, azioni sconosciute.
- **JSON mode**: `response_format: json_object` (OpenAI), `format: json` (Ollama), temperatura 0.
- **Il modello decide quali ipotesi restano, non l'ordine né le percentuali**: così i numeri restano confrontabili con la modalità offline.
- **Fallback**: errore HTTP, timeout (`AI_TIMEOUT_SECONDS`), JSON non valido o decisione rifiutata → risposta deterministica con `ai_fallback: true`, motivo nel log.
- **Non chiamato** se non ci sono candidati: nessun costo e nessun dato inviato per una frase fuori tema.
- *Scartata la riscrittura del sintomo della v1* (`normalize_symptom`): la ricerca semantica ne ha preso il posto, e un modello che riscrive il testo può trasformarlo in un sintomo sbagliato.

## 7. Interfaccia esperto e CSV

### Interfaccia

- Pagina `/knowledge-base` visibile solo agli `expert`. Nasconderla è una comodità: il controllo vero resta sul backend, testato su ogni endpoint.
- I componenti non chiamano mai le API: la pagina passa le callback (`services → components → pages`).
- Ricerca con attesa di 300 ms dopo l'ultimo tasto, per non inviare una richiesta per lettera.
- `ContextSelector` con etichette configurabili, riusato in chat, nei filtri e nel form invece di tre select duplicate.
- Eliminazione con `window.confirm`: per un PoC basta, una finestra personalizzata aggiungerebbe un componente senza nuovo comportamento.
- `utils/saveFile.js` è la prima cartella `utils/` del frontend: far salvare un file al browser non è né un componente né un servizio.

### Formato CSV

- **Separatore `;` e UTF-8 con BOM in export**: senza BOM Excel mostra le lettere accentate come caratteri illeggibili, e con le impostazioni italiane usa `;`.
- **Import tollerante**: `;` o `,` riconosciuti dall'intestazione, UTF-8 con o senza BOM, ripiego su Windows-1252 (il "CSV" normale di Excel per Windows).
- **Famiglia per nome, fase per numero**: leggibili in Excel. `phase_name` è esportata ma ignorata in import: due colonne per la stessa informazione potrebbero contraddirsi.
- **Nomi di famiglia confrontati senza distinguere maiuscole e minuscole**, coerenti con la collation `utf8mb4_unicode_ci` che rende unico il nome.
- **Protezione CSV injection**: le celle che iniziano con `= + - @` sono esportate con un apostrofo, che l'import toglie. Un ciclo export → Excel → import non altera i dati (testato).

### Regole di import

- **Upsert per `id`**: `id` vuoto crea, `id` esistente aggiorna, `id` inesistente è un errore. *Scartato* creare silenziosamente l'id: un numero sbagliato produrrebbe duplicati invisibili.
- **Nessuna cancellazione da CSV**: una riga dimenticata nel file non deve eliminare una diagnosi.
- **Anteprima di default** (`dry_run=true`): conta le righe da aggiungere, da modificare e **invariate** (confrontando i valori reali, così un export reimportato dà 0 modifiche).
- **Tutto o niente**: con un errore, `400` con il report e nessuna scrittura. Le scritture usano la transazione della richiesta, quindi un errore a metà annulla anche le righe già scritte.
- **Errori in italiano con riga e colonna** (compresa la riga di inizio quando una cella va a capo): li legge direttamente l'esperto. La famiglia sbagliata elenca le famiglie valide.
- Limiti: 2 MB e 5000 righe.
- *Scartato: "sostituisci tutto".* Comodo al primo caricamento, ma un file sbagliato cancellerebbe la knowledge base.

## 8. Test

- **338 test, copertura 99%.** La riga non coperta è la creazione del modello vero dentro `create_app()`, che i test sostituiscono.
- **Embedder finto (bag of words con hashing)** nell'app di test: la suite non carica il modello e dura circa 30 secondi. I punteggi dipendono solo dalle parole in comune, quindi i casi del seed sono stabili. Prima di scrivere i test di conversazione ho misurato i punteggi reali dell'embedder finto sul seed, per scrivere le aspettative consapevolmente e non adattarle ai risultati.
- **Test `model`** (`tests/test_model_quality.py`): modello vero sulla fixture, con minimi poco sotto i valori misurati (trovate ≥ 46/48, prime ≥ 38/48, nessuna frase fuori tema sicura, negazioni 3/3). Un cambio di modello o di soglia che peggiora il matching fa fallire la suite.
- **Il fixture `settings` fissa le soglie calibrate**, così una taratura locale del `.env` non cambia l'esito dei test.
- **Il passo LLM** è testato con provider sostitutivi e con `httpx.MockTransport`, per i casi: domanda, restringimento, `no_match`, id inventato, provider giù, limite di domande, nessuna chiamata senza candidati.
- **RBAC**: un operatore riceve 403 su creazione, modifica, eliminazione, import, export e modello, e il contenuto della tabella non cambia.
- **Smoke test HTTP** sul backend reale (DB di test, modello vero): fermo cella, esclusione, negazione, frase fuori tema, export, modello, anteprima, import, file con errori, 403, diagnosi importata ritrovata con una parafrasi. Tempi di risposta 90-150 ms.

## 9. Tentativi che non hanno funzionato (v2)

| Tentativo | Cosa è successo | Come è stato risolto |
|---|---|---|
| Installazione di torch in background con percorsi relativi | la shell non trovava `.venv/bin/pip`, ma l'esito era 0 perché l'ultimo comando della pipe era `tail` | percorsi assoluti e `set -o pipefail` |
| MiniLM, mpnet ed e5 con soglia assoluta | nessuna soglia separava le frasi fuori tema da quelle giuste (sezione 4) | modello italiano |
| Soglia relativa (primo punteggio meno media o mediana) | +1 punto, ma dipende dalla composizione della knowledge base | scartata, soglia assoluta a due livelli |
| Regola larga sulla negazione | avrebbe scartato parafrasi corrette | scarto solo se le frasi, senza negazioni, sono quasi identiche |
| Domanda di scelta basata sul primo sintomo diverso | con tre cause dello stesso fermo cella e un sintomo più lontano in fondo, raggruppava per sintomo e non chiedeva nulla, proprio nel caso di `update.md` | domanda solo sulle ipotesi "in gara", raggruppate per sintomo o componente |
| Softmax sulle sole ipotesi | un'ipotesi incerta e unica appariva al 100% (smoke test) | quota "nessuna di queste" calibrata |
| `selected_diagnostic_id` nella richiesta (piano) | non reggeva più turni di scelta senza stato sul server | solo `excluded_diagnostic_ids` |
| `caplog` nel test del warm-up senza database | nessun messaggio catturato: `dictConfig` in `create_app()` rimuove l'handler di pytest dal logger root | handler riaggiunto nel test |
| Cancellazione dei file v1 non più usati (piano) | il vincolo di progetto vieta di cancellare file senza permesso esplicito | file riusati: `diagnosis_service.py` contiene la conversazione, `fuzzy_matcher.py` è la baseline v1 dello script, `NoopAIProvider` è un null object |

## 10. Limiti conosciuti

### Matching e probabilità

1. **Calibrato su 60 frasi sintetiche** scritte durante lo sviluppo, non su richieste reali di operatori. Soglie, temperatura e quota "nessuna" vanno ricalibrate con dati veri: aggiungere frasi alla fixture e rilanciare lo script.
2. **Modello solo italiano**, mantenuto da un singolo autore (MIT, circa 2.300 download). In un reparto multilingue servirebbe e5 (ranking migliore, ma senza soglia assoluta affidabile) o un altro modello da calibrare.
3. **Il lessico di reparto** (sigle, nomi interni di macchine) non è noto al modello: i sinonimi aziendali possono non essere riconosciuti.
4. **Negazione**: la regola copre solo frasi quasi identiche. Una negazione espressa con parole diverse può ancora avvicinare il sintomo opposto.
5. **Frasi fuori tema nella fascia incerta**: 6 su 9 mostrano ipotesi, con avviso e quota "nessuna" alta. Non vengono mai presentate come sicure, ma compaiono.
6. **Probabilità stimate**: la quota "nessuna" è una stima calibrata, non la frequenza reale delle cause mancanti.
7. **Tutti i candidati del contesto** vengono letti e confrontati a ogni richiesta, e la cache non libera mai i testi modificati. Va bene fino a qualche migliaio di righe.
8. **Download del modello** da Hugging Face al primo avvio: serve internet una volta, oppure copiare la cache su una macchina offline.

### Assistente AI

9. **Mai provato con OpenAI reale**: prompt e qualità delle domande sono da validare. Costi a consumo.
10. **`AI_PROVIDER=api` invia fuori dalla rete aziendale** conversazione, cause e soluzioni candidate.
11. **Ollama su CPU** è lento (secondi per risposta) e un modello piccolo segue le istruzioni peggio. Il fallback evita il blocco, ma la conversazione AI diventa di fatto offline.

### Gestione e sicurezza

12. ~~Conversazione non salvata~~: registro delle consultazioni ed esiti introdotti (vedi *Fase 1 → 1.3*).
13. ~~Famiglie, fasi e utenti non si gestiscono dall'interfaccia~~: pagine Catalogo e Utenti (vedi *Fase 1 → 1.6*).
14. ~~Nessuna cronologia delle modifiche~~: storico e validazione introdotti (vedi *Fase 1 → 1.5*); il ripristino resta manuale.
15. **Token non revocabile** prima della scadenza, **token in `sessionStorage`** leggibile da JavaScript, **nessun rate limiting** sul login, **credenziali demo** nel seed (invariati dalla v1).
16. **Messaggi di errore del backend in inglese**, tranne l'import CSV.
17. ~~Nessun test automatico del frontend~~: introdotti Vitest e React Testing Library (vedi *Fase 1 → Test del frontend*); i componenti esistenti sono coperti solo in parte.
18. **`requirements.txt` fissa `torch==2.14.0+cpu`**, che richiede l'installazione preventiva dall'indice CPU.
19. Warning di deprecazione `httpx2` di Starlette nei test; file del template Vite non tracciati e favicon di Vite ancora presenti.

## 11. Migliorie possibili

- **Registro delle conversazioni e feedback**, per calibrare le soglie sulle frasi reali e trovare i sintomi senza copertura.
- **Dizionario di sinonimi di reparto** scritto dagli esperti, applicato prima dell'embedding (deterministico).
- **Domande scritte dall'esperto** per i casi che le opzioni automatiche non esprimono (per esempio "si sente un rumore?").
- **Fine-tuning del modello** su coppie (frase dell'operatore, sintomo) raccolte dal registro.
- **Gestione di famiglie, fasi e utenti** dall'interfaccia, e **cronologia delle modifiche**.
- **Pre-filtro** (per esempio indice vettoriale o FULLTEXT) quando la knowledge base supererà qualche migliaio di righe.
- **Test del frontend** (Vitest + React Testing Library) e **CI** con GitHub Actions.
- **Rate limiting, HTTPS e cookie `HttpOnly`** prima di un uso fuori dalla rete locale.

---

# Parte 2 — v1

Stato al 14/09/2026: PoC v1 completo (matching fuzzy deterministico, eccezioni per fase, AI facoltativa di sola riscrittura del sintomo). Qui restano le decisioni **ancora valide** e la storia di quelle superate.

## Vincoli del brief (validi in v2)

| Vincolo | Come è rispettato |
|---|---|
| **Offline-first** | embedding in locale; AI spenta di default; `api` documentata come adatta solo alla validazione |
| **Determinismo prima dell'NLP** | candidati, ordine, probabilità e domande offline sono deterministici; l'LLM non scrive mai cause o soluzioni |
| **RBAC** `expert` / `operator` | ruolo riletto dal DB a ogni richiesta, test su ogni endpoint di scrittura |
| **Fallback anti-allucinazione** | tre fasce con avviso, quota "nessuna di queste", `no_match` con messaggio fisso |
| **Provider AI intercambiabile** | interfaccia `AIProvider` e factory, una variabile in `.env` |

## Decisioni v1 ancora valide

**Accesso al database: SQLAlchemy Core** con `text()` e parametri.
- *Scartato ORM*: seconda definizione dello schema da tenere allineata con `schema.sql` (oggi con le migrazioni). *Scartato solo PyMySQL*: connessioni e transazioni a mano.
- `pool_pre_ping` + `pool_recycle=3600`: MySQL chiude le connessioni inattive dopo 8 ore.
- Una transazione per richiesta (`get_connection`).
- `rowcount` degli update conta le righe *trovate* (flag del dialetto PyMySQL), non quelle *modificate*.
- Pacchetto `cryptography` necessario per `caching_sha2_password` di MySQL 8.

**Normalizzazione del testo** (`normalize_text_ita`, copiata da `function_archive`): minuscolo, accenti rimossi con NFKD, punteggiatura in spazi, stopword italiane rimosse, **"non" conservato**. In v2 serve al punteggio fuzzy e alla regola sulla negazione.

**Scorer fuzzy `token_sort_ratio`** (misurato in v1 contro `token_set_ratio`, `ratio`, `WRatio`): `token_set_ratio` e `WRatio` davano punteggi alti con una parola sola o con un sintomo diverso sullo stesso componente; `ratio` non reggeva le parole in ordine diverso. In v2 resta come componente del punteggio e come baseline dello script.

**Autenticazione:**
- JWT Bearer invece delle sessioni lato server (supporto nativo FastAPI e Swagger, nessuno store di sessione). *Scartati i cookie di sessione*: revoca più semplice, ma serve uno store e CORS più delicato.
- Ruolo **riletto dal database a ogni richiesta**: un declassamento vale subito.
- bcrypt con limite di 72 byte gestito esplicitamente (niente `500`).
- Utente inesistente e password sbagliata: stesso `400`, stesso messaggio, bcrypt eseguito comunque (niente user enumeration né timing attack).
- Algoritmo di firma fisso nel codice.

**API:**
- `422` → `400` con un handler, per coerenza con la convenzione del progetto.
- Route `def`, non `async def`: SQLAlchemy qui è sincrono.
- Oggetti di avvio su `app.state` dentro `create_app()`, nessuna inizializzazione pesante all'import. In v2 anche il modello di embedding, caricato **dopo** il controllo della configurazione AI, così un errore di configurazione si vede subito.
- `run.py` con `uvicorn.run("app.main:create_app", factory=True)`.
- Login con form OAuth2, per il pulsante *Authorize* di Swagger.

**Test:** MySQL reale e separato (`dedalo_test`, *scartato SQLite*: non supporta allo stesso modo FK composite, `CHECK`, `ENUM`); rifiuto di partire se `DB_TEST_NAME == DB_NAME`; transazione annullata per test; mock solo ai confini (HTTP dei provider).

**Frontend:** React + Vite in JavaScript; token in `sessionStorage` (terminali condivisi); pulsanti e campi alti almeno 44 px (tablet); testi in italiano, codice in inglese.

## Decisioni v1 superate in v2

| v1 | v2 | Perché |
|---|---|---|
| fuzzy rapidfuzz come motore, soglia 80 | embedding italiano + fuzzy, soglie 0,50 / 0,65 | 3/48 contro 47/48 sulle frasi da operatore |
| `base_diagnostics` + `diagnostic_exceptions` | `diagnostics` con famiglia e fase facoltative | un concetto in meno, CSV 1:1 con Excel, fasi facoltative |
| famiglia e fase obbligatorie | fase facoltativa | il fermo cella non dice in quale fase sta il guasto |
| indice FULLTEXT pronto come pre-filtro | rimosso | mai usato; la ricerca semantica ne prende il posto |
| lista di ipotesi con "somiglianza %" | ipotesi con probabilità stimata e quota "nessuna" | il punteggio non è una probabilità |
| AI che riscrive il sintomo se non c'è match | AI facoltativa che fa domande e restringe | una riscrittura può produrre un sintomo sbagliato |
| v2 pianificata: domande scritte dall'esperto in tabelle | opzioni costruite dai dati | nessun lavoro di mappatura, stesso bisogno coperto |
| knowledge base gestita da Swagger | interfaccia esperto + CSV | richiesta di `update.md` |

## Tentativi che non hanno funzionato (v1)

| Tentativo | Cosa è successo | Come è stato risolto |
|---|---|---|
| `token_set_ratio` come scorer | 81,6 per un sintomo diverso sullo stesso componente, 100 per una parola sola | `token_sort_ratio` |
| FULLTEXT di MySQL come motore | 0 risultati con un refuso | rapidfuzz (oggi embedding + fuzzy) |
| Creazione del venv su Ubuntu | `ensurepip is not available` | `python3.12-venv` |
| Installazione di MariaDB | non necessaria | MySQL 8 già attivo |
| Node.js dai pacchetti di Ubuntu | versione 18, troppo vecchia per Vite | Node 24 LTS con nvm |
| `python -c "..."` con virgolette annidate | errori della shell | heredoc (`python - <<'EOF'`) |
