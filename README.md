# Dedalo

Assistente di troubleshooting guidato per impianti e linee produttive ad alta complessità meccatronica (**Proof of Concept**).

L'operatore sceglie la **linea** della sua postazione (e, se li conosce, il **componente** e il **modello** in lavorazione) e descrive il problema **con parole sue**. Dedalo cerca per significato nella knowledge base scritta dagli esperti e restituisce **i problemi compatibili con la probabilità stimata**, ciascuno con le sue **cause**, in ordine di quante volte hanno risolto, e le **soluzioni** di ogni causa. Quando i problemi sono vicini fa una domanda per restringerli.

Cause e soluzioni vengono **sempre dalla knowledge base**, mai generate. Se nulla è compatibile, l'app dice esplicitamente che non ci sono dati. Un assistente AI (LLM) può guidare la conversazione, ma è **facoltativo**: senza, l'app funziona offline e gratis.

> 📐 Decisioni di design, calibrazione, alternative scartate e limiti conosciuti sono in **[workflow_sviluppo.md](workflow_sviluppo.md)**. Questo README spiega come installare, avviare e usare il progetto.

> 🖥️ **Vuoi solo provare la demo su Windows?** Non serve installare nulla: vai nella sezione **[Releases](../../releases)** del repository, apri l'ultima release e scarica `Dedalo-Setup.exe` dagli *Assets*. Doppio clic sull'installer, poi sull'icona **Dedalo** creata sul desktop. Dettagli nella sezione [App desktop per Windows](#app-desktop-per-windows).

## Perché Dedalo

### Il problema

Le linee e le celle produttive ad alta complessità meccatronica non hanno quasi mai un manuale che spiega il funzionamento dell'intero impianto. I fornitori consegnano i manuali dei singoli componenti, più un manualetto generico scritto per le certificazioni di sicurezza: la conoscenza di come i pezzi lavorano *insieme*, e di cosa fare quando qualcosa si rompe, resta nella testa di poche persone.

Quando il guasto è complesso, o richiede di incrociare più variabili, la produzione si ferma finché non interviene un tecnico esperto — che è spesso impegnato altrove, e nel frattempo la linea resta ferma.

### Cosa cambia con Dedalo

Dedalo trasforma la conoscenza degli esperti in una knowledge base consultabile in linguaggio naturale, sempre disponibile all'operatore:

- **l'operatore ha una guida esperta sempre al suo fianco**, anche fuori dagli orari in cui l'esperto è raggiungibile;
- **il MTTD (mean time to detect) si riduce**: la diagnosi è a portata di chat, e l'operatore risolve da solo la maggior parte dei casi senza aspettare nessuno;
- **l'esperto viene interpellato solo quando serve davvero**, e può concentrarsi sui problemi nuovi invece di rispiegare gli stessi guasti ricorrenti.

### Come entra l'AI

La ricerca del problema giusto è **sempre semantica e deterministica**: un modello di embedding locale confronta il significato di quello che scrive l'operatore con i problemi registrati, senza bisogno di un LLM e senza inviare nulla fuori dalla macchina. Causa e soluzione mostrate arrivano **sempre e solo dalla knowledge base**: nessun testo viene mai generato.

Un LLM, facoltativo (vedi [Assistente AI](#assistente-ai-opzionale)), può aggiungersi sopra questo motore per rendere la conversazione più naturale: fa domande per restringere i problemi quando sono vicini tra loro, ma non decide mai da solo la risposta finale, e ogni sua risposta viene validata prima di essere mostrata. Spento, l'app resta comunque completa, offline e gratuita.

### Visione

Oggi ogni installazione di Dedalo ha una knowledge base separata, popolata da un solo esperto per volta. Il passo naturale successivo è una knowledge base condivisa tra più linee e stabilimenti, che cresce mano a mano che gli esperti la usano e la correggono — così l'AI ha sempre più contesto reale su cui basarsi, e ogni guasto risolto una volta diventa disponibile per tutti gli operatori, ovunque si ripresenti.

Le tappe tecniche già individuate per arrivarci sono in **[workflow_sviluppo.md](workflow_sviluppo.md)** (sezioni *Migliorie possibili*).

---

## Indice

- [Funzionalità](#funzionalità)
- [Perché Dedalo](#perché-dedalo)
- [Stack](#stack)
- [Struttura del progetto](#struttura-del-progetto)
- [Requisiti](#requisiti)
- [Installazione](#installazione)
- [Aggiornamento](#aggiornamento)
- [Avvio](#avvio)
- [Utenti di test](#utenti-di-test)
- [Uso](#uso)
- [Guida ai CSV per l'esperto](#guida-ai-csv-per-lesperto)
- [Installazione server](#installazione-server)
- [App desktop per Windows](#app-desktop-per-windows)
- [App desktop per Linux](#app-desktop-per-linux)
- [Configurazione](#configurazione)
- [Assistente AI (opzionale)](#assistente-ai-opzionale)
- [API](#api)
- [Test e calibrazione](#test-e-calibrazione)
- [Risoluzione dei problemi](#risoluzione-dei-problemi)

---

## Funzionalità

- **Anagrafica unica**: stabilimento, linee, stazioni (in ordine di flusso) e componenti; modelli di prodotto con le loro varianti e le linee su cui passano. Niente si cancella: si disattiva.
- **Knowledge base a problemi**: ogni problema ha più **cause**, ogni causa più **soluzioni**. Con i **flag** si dice dove può succedere: linee, componenti, modelli o singole varianti. Nessun flag = vale ovunque.
- **Ricerca semantica in locale**: modello di embedding italiano (sentence-transformers) più somiglianza fuzzy per i refusi. "Il robot appoggia il pezzo fuori posto" trova "Il robot non posiziona il pezzo correttamente".
- **Problemi con probabilità stimata**, compresa la quota "*nessuno di questi*", così un risultato debole non appare mai al 100%.
- **Cause in ordine di efficacia**: le cause che hanno risolto più spesso (esito "Risolto" degli operatori) vengono prima; a parità, l'ordine scritto dall'esperto.
- **Tre esiti**: risultati sicuri, risultati incerti (con avviso), nessun dato.
- **Domande di scelta deterministiche** costruite dai problemi trovati; "*Nessuna di queste*" esclude le opzioni proposte.
- **Regola sulla negazione**: "la pinza chiude completamente" non restituisce "la pinza non chiude completamente" (con un limite noto, vedi [workflow_sviluppo.md](workflow_sviluppo.md)).
- **Assistente AI facoltativo** (OpenAI o Ollama): pone domande e restringe i problemi, ma non scrive mai cause o soluzioni; se sbaglia o non risponde, subentra il flusso deterministico.
- **Due file CSV** compatibili con Excel, per l'anagrafica e per i problemi, con anteprima e salvataggio tutto-o-niente.
- **Registro delle ricerche e report**: esiti, conteggi per linea, problemi, cause e soluzioni che hanno risolto, ricerche senza risposta da trasformare in nuovi problemi.
- **Due ruoli (RBAC)**: `expert` gestisce anagrafica e knowledge base, `operator` consulta soltanto.

## Stack

| Livello | Tecnologia |
|---|---|
| Backend | Python 3.11+ (sviluppato con 3.12), FastAPI, Uvicorn |
| Database | MySQL 8.0.16+ / MariaDB 10.2+ (sviluppo, server) oppure SQLite (app desktop), accesso con SQLAlchemy Core |
| Ricerca | sentence-transformers + PyTorch CPU, modello `nickprock/sentence-bert-base-italian-xxl-uncased` (licenza MIT), rapidfuzz |
| Autenticazione | JWT (PyJWT) + bcrypt |
| AI (opzionale) | httpx verso API compatibili OpenAI oppure Ollama |
| Frontend | React 19 + Vite, JavaScript, react-router-dom |
| Test | pytest, pytest-cov, pytest-mock; frontend: Vitest, React Testing Library, jsdom |

## Struttura del progetto

```
dedalo/
├── database/
│   ├── seed.sql                    # i due utenti demo (sviluppo e test)
│   ├── sample_registry.csv         # anagrafica di esempio: 3 linee, stazioni, componenti, modelli e varianti
│   ├── sample_problems.csv         # 20 problemi di esempio sull'anagrafica qui sopra
│   └── modello_intervista.md       # traccia per raccogliere i problemi con gli esperti
├── backend/
│   ├── migrations/                 # schema del database: migrazioni Alembic (MySQL e SQLite)
│   ├── alembic.ini                 # configurazione della riga di comando alembic
│   ├── migrate.py                  # porta il database configurato all'ultima versione dello schema
│   ├── app/
│   │   ├── main.py                 # create_app(): assembla l'applicazione
│   │   ├── config.py               # lettura centralizzata di .env
│   │   ├── version.py              # numero di versione, scritto solo qui
│   │   ├── db.py / dependencies.py / logging_config.py
│   │   ├── db_migrations.py        # applica le migrazioni, adotta i database creati prima di Alembic
│   │   ├── routes/                 # endpoint HTTP (sottili): registry, problems, chat, setup, users, auth, system
│   │   ├── schemas/                # validazione input/output (Pydantic)
│   │   ├── services/
│   │   │   ├── embeddings/         # interfaccia Embedder, modello locale, cache per testo
│   │   │   ├── matching/           # matcher semantico, fuzzy (baseline), regola negazione
│   │   │   ├── ai/                 # interfaccia AIProvider + backend none/api/local
│   │   │   ├── registry_service.py         # regole dell'anagrafica
│   │   │   ├── problem_service.py          # problemi, flag, convalida, storico
│   │   │   ├── problem_scope.py            # quando un problema vale (logica pura)
│   │   │   ├── cause_ranking.py            # ordine delle cause (logica pura)
│   │   │   ├── chat_service.py             # conversazione
│   │   │   ├── chat_log_service.py / chat_report_service.py   # registro delle ricerche e report
│   │   │   ├── registry_csv.py / problems_csv.py              # lettura e scrittura dei due CSV
│   │   │   ├── registry_import_service.py / problem_import_service.py
│   │   │   └── ...
│   │   ├── repositories/           # query SQL
│   │   └── utils/                  # funzioni generiche copiate da function_archive
│   ├── desktop/                    # app desktop: avvio, SQLite, primo avvio, aggiornamento da file (Linux)
│   ├── scripts/evaluate_matching.py          # calibrazione di modello e soglie
│   ├── scripts/export_calibration_fixture.py # frasi di prova dalle ricerche reali di un cliente
│   ├── scripts/export_onnx_model.py          # esporta il modello in ONNX per l'app desktop
│   ├── tests/                      # suite pytest + fixtures/problem_queries.json
│   ├── run.py                      # unico punto di avvio del server
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── services/api.js         # unico ponte verso il backend
│   │   ├── components/             # mattoncini: anagrafica, modulo del problema e flag, chat, report, CSV
│   │   ├── pages/                  # Login, Setup, Chat, KnowledgeBase, Registry, Report, Users, Password, About
│   │   ├── utils/                  # registry.js (anagrafica), lineMemory.js (linea del PC), download, id conversazione
│   │   ├── testing/registry.js     # anagrafica di prova condivisa dai test
│   │   ├── styles/app.css
│   │   ├── App.jsx                 # routing e sessione
│   │   └── main.jsx
│   ├── vitest.setup.js             # preparazione comune dei test
│   └── package.json
├── packaging/windows/              # PyInstaller, Inno Setup, build.ps1 e guida BUILD.md
├── packaging/linux/                # pacchetti .deb, firma degli aggiornamenti e guida BUILD.md
├── docker/                         # installazione server: Dockerfile, nginx, .env.example, backup/ripristino
├── docker-compose.yml              # MySQL + backend + nginx (HTTPS), vedi DEPLOY.md
├── DEPLOY.md                       # guida all'installazione server on-premise
├── README.md
└── workflow_sviluppo.md
```

## Requisiti

- **Python 3.11+** con il modulo `venv` (su Ubuntu: `python3.12-venv`).
- **MySQL 8.0.16+** oppure **MariaDB 10.2+**: servono i vincoli `CHECK`.
- **Node.js `^20.19` oppure `>=22.12`** (sviluppato con Node 24 LTS installato con [nvm](https://github.com/nvm-sh/nvm); il `nodejs` di Ubuntu 24.04 è troppo vecchio).
- **Circa 2 GB di disco** per PyTorch CPU e il modello, e **almeno 2 GB di RAM libera** per il backend. La GPU non serve.
- **Internet solo al primo avvio**, per scaricare il modello (~450 MB) da Hugging Face. Poi tutto funziona offline.

## Installazione

Tutti i comandi partono dalla root del progetto, se non indicato diversamente.

### 1. Database

```bash
sudo mysql
```

```sql
CREATE DATABASE dedalo      CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE dedalo_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'dedalo'@'localhost' IDENTIFIED BY 'scegli_una_password';
GRANT ALL PRIVILEGES ON dedalo.*      TO 'dedalo'@'localhost';
GRANT ALL PRIVILEGES ON dedalo_test.* TO 'dedalo'@'localhost';
FLUSH PRIVILEGES;
```

Le tabelle non si creano qui: le crea `migrate.py` dopo l'installazione del backend (passo 2), perché lo schema vive nelle migrazioni. Il database `dedalo_test` resta vuoto: i test lo ricostruiscono a ogni esecuzione.

### 2. Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

**PyTorch va installato per primo, dall'indice CPU.** Il pacchetto di default include CUDA e pesa diversi GB, inutili senza una GPU compatibile. `requirements.txt` fissa `torch==2.14.0+cpu`, versione che esiste solo in quell'indice: se lo salti, il secondo comando fallisce.

Poi apri `backend/.env` e imposta almeno:

- `DB_USER` e `DB_PASSWORD`;
- `JWT_SECRET_KEY`, generata con `python3 -c "import secrets; print(secrets.token_hex(32))"`.

Il file `.env` è ignorato da Git e **non va mai committato**.

**Tabelle e utenti demo** (dalla cartella `backend/`, con `.env` già compilato):

```bash
.venv/bin/python migrate.py
mysql --default-character-set=utf8mb4 -u dedalo -p dedalo < ../database/seed.sql
```

- `migrate.py` crea tutte le tabelle applicando le migrazioni in `backend/migrations/`, sul database indicato in `.env`. Rilanciarlo non cambia nulla se il database è già aggiornato.
- `seed.sql` è facoltativo: crea i due utenti demo. `--default-character-set=utf8mb4` evita che le lettere accentate vengano salvate male.
- **Dati di esempio**: entra come `expert_demo`, poi carica `database/sample_registry.csv` dalla pagina **Anagrafica** e `database/sample_problems.csv` dalla pagina **Knowledge base** (*Controlla file*, poi *Importa*). I problemi importati entrano in revisione: convalidali per vederli in chat.
- Per controllare che i vincoli siano stati applicati: `SHOW CREATE TABLE components;` deve mostrare `uq_components_line_code` e `fk_components_station`.

### 3. Frontend

```bash
cd frontend
npm ci
```

`frontend/.env` serve solo se il backend non è su `http://127.0.0.1:8000` (vedi `frontend/.env.example`).

## Aggiornamento

### Database esistente

Dopo ogni aggiornamento del codice, dalla cartella `backend/`:

```bash
mysqldump --default-character-set=utf8mb4 --no-tablespaces -u dedalo -p dedalo > ../dedalo-backup-$(date +%Y%m%d).sql
.venv/bin/python migrate.py
```

- **Prima il backup**: MySQL non annulla una modifica di schema riuscita a metà. Se qualcosa va storto, si ripristina con `mysql ... dedalo < dedalo-backup-<data>.sql`.
- `migrate.py` applica solo le migrazioni mancanti.
- Un database creato **prima** delle migrazioni (con il vecchio `schema.sql` della v2) viene riconosciuto e **adottato**: è marcato come versione iniziale e poi aggiornato. Per questo si usa `migrate.py` e non `alembic upgrade head`, che su quel database fallirebbe ("table already exists").
- Un database con tabelle della v1, o con tabelle v2 incomplete, viene rifiutato: il comando termina con un errore che lo spiega e non modifica nulla.
- L'app desktop fa tutto questo da sola all'avvio, con una copia del file prima di aggiornare (vedi [Dove sono i dati](#dove-sono-i-dati)).

### Da 2.x a 3.0

La 3.0 sostituisce famiglie, fasi, impianti e diagnosi con l'anagrafica unica e i problemi con cause e soluzioni.

- **I dati della knowledge base 2.x non vengono convertiti**: la migrazione `0009` cancella famiglie, fasi, stazioni, macchine, componenti, diagnosi e il vecchio registro delle ricerche. Restano gli **utenti** e lo **stabilimento**. Scelta presa perché i dati 2.x erano di prova e la struttura nuova non corrisponde a quella vecchia (le famiglie non sono modelli).
- Se una knowledge base 2.x va conservata: prima di aggiornare esportala in CSV dalla versione 2.x, poi riscrivila nel formato dei problemi.
- Le variabili `PLANT_*` / `LINE_*` di `.env` non servono più (stabilimento e linee si correggono dalla pagina Anagrafica): se restano nel file vengono ignorate.

## Avvio

**Backend:**

```bash
cd backend
.venv/bin/python run.py
```

Al primo avvio il modello viene scaricato (qualche minuto). Agli avvii successivi il backend carica il modello e calcola i vettori di tutte le descrizioni dei problemi in pochi secondi, prima di accettare richieste.

- API: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs

Per garantire che non parta nessuna connessione verso Hugging Face (dopo il primo download): `HF_HUB_OFFLINE=1 .venv/bin/python run.py`.

**Frontend (sviluppo):**

```bash
cd frontend
npm run dev
```

Apri **http://localhost:5173**. Build di produzione: `npm run build` (file in `frontend/dist/`), prova con `npm run preview`.

## Utenti di test

| Ruolo | Username | Password | Cosa può fare |
|---|---|---|---|
| `expert` | `expert_demo` | `expert123` | chat, anagrafica, knowledge base, CSV, report, utenti |
| `operator` | `operator_demo` | `operator123` | solo chat |

⚠️ Credenziali **solo per lo sviluppo locale**: vanno rimosse prima di qualsiasi uso reale.

## Uso

### Chat (entrambi i ruoli)

1. Scegli la **linea** della postazione. È obbligatoria e **resta impostata su quel PC** (salvata nel browser) finché non la cambi.
2. Facoltativi, se li conosci: il **componente** (l'elenco mostra solo quelli della linea, raggruppati per stazione), il **modello** (solo quelli lavorati sulla linea) e la **variante**. Lasciati su "Tutti", il problema viene cercato su tutti.
3. Descrivi il problema con parole tue e premi Invio (Shift+Invio va a capo).
4. Leggi la risposta:
   - **problemi**, ordinati per probabilità stimata. Per ognuno, le **cause** in ordine (con "*ha risolto N volte*" quando c'è uno storico) e sotto ogni causa le **soluzioni**. In fondo, la quota "*Nessuno di questi problemi*";
   - **"Nessuna corrispondenza sicura"** (riquadro giallo): i problemi sono solo simili a quanto descritto, da verificare con attenzione;
   - **"Nessun dato disponibile"**: nulla di compatibile, nessuna procedura suggerita.
5. Se compare una **domanda di scelta**, tocca l'opzione giusta: i problemi delle altre opzioni vengono esclusi. "*Nessuna di queste*" li esclude tutti.
6. Con l'assistente AI attivo può comparire una **domanda aperta**: rispondi nella casella di testo.
7. Sotto la risposta, **Com'è andata?**: con *Risolto così* scegli **problema, causa e soluzione** che hanno funzionato; oppure *Non risolto* o *Ho chiamato l'esperto*, con una nota facoltativa. Si può cambiare: vale l'ultimo esito dato. Le cause indicate qui decidono l'ordine mostrato agli operatori successivi.
8. "*Nuova conversazione*" azzera la chat. Anche cambiare linea, componente, modello o variante avvia una nuova conversazione.

**Quando un problema viene proposto.** Solo se è **convalidato** e se i suoi flag lo permettono:

| Flag del problema | Vale per |
|---|---|
| nessuna linea | tutte le linee |
| linea spuntata, nessun suo componente | tutta la linea, anche i componenti aggiunti in futuro |
| linea con alcuni componenti spuntati | solo quei componenti (se l'operatore non sceglie il componente, il problema resta valido) |
| nessun modello ("TUTTI") | tutti i modelli, anche futuri |
| modello spuntato | tutte le sue varianti |
| variante spuntata | solo quella variante (se l'operatore sceglie solo il modello, resta valido) |

**Registro delle ricerche.** Ogni conversazione viene registrata: testi dell'operatore, problemi mostrati, esito con causa e soluzione, contesto e (salvo `LOG_USER_ID=false`) l'utente. **I testi restano a tempo indeterminato**, finché un esperto non li analizza ed elimina una ricerca alla volta: scartandola, oppure creando da essa un nuovo problema. Prima di eliminarla, la ricerca viene sommata ai **contatori d'uso**, che non si cancellano mai: report e ordine delle cause non cambiano. Valutate con i vostri referenti le implicazioni su privacy e controllo dei lavoratori (questa non è una consulenza legale).

Esempi con i dati di esempio (modalità offline):

| Contesto | Testo | Risultato |
|---|---|---|
| L01 | `il robot appoggia il pezzo fuori posto` | "Il robot non posiziona il pezzo correttamente", con le sue tre cause |
| L01, componente R20 | `il robot appoggia il pezzo fuori posto` | non lo propone: il problema è segnato solo sui robot R10 |
| L02 | `il tornio vibra molto quando sgrossa` | "Il tornio va in allarme di vibrazione durante la sgrossatura" |
| L03 | `il tornio vibra durante la sgrossatura` | nessun risultato sicuro: quel problema è della linea L02 |
| qualsiasi | `il caffè della macchinetta è freddo` | Nessun dato disponibile |

### Anagrafica (solo `expert`)

Link **Anagrafica** nella barra in alto.

- **Stabilimento**: codice e nome, solo come intestazione della knowledge base. Si corregge quando serve.
- **Linee**: codice unico e nome. Il codice si cambia **solo da qui**, mai dal CSV.
- **Stazioni** della linea scelta, in **ordine di flusso**. Codice unico **dentro la linea** (ST01 può esistere su più linee). Dopo la creazione, confermata da un avviso, **non si modificano**: si possono solo disattivare.
- **Componenti** (macchine) di una stazione: codice unico dentro la linea (R10 può esistere su più linee), nome, **tipo** (testo libero, con i tipi già usati come suggerimento) e **costruttore/modello** (per riconoscere la stessa macchina su altre linee). Codice e stazione non cambiano più; nome, tipo e costruttore sì.
- **Modelli e varianti**: il modello è il nome comune (es. *Motore 4500*), la variante ha un codice unico (es. *M-4500*) e le **linee su cui passa**.
- Niente si cancella: si **disattiva**. Un elemento disattivato sparisce dalle scelte, resta nello storico, e il suo codice non si riusa.
- **CSV dell'anagrafica**: vedi la [guida](#guida-ai-csv-per-lesperto).

### Knowledge base (solo `expert`)

Link **Knowledge base** nella barra in alto.

- **Elenco dei problemi** con cause, numero di soluzioni e *dove vale* (per esempio *L01 (R20), L02 · Motore 4500*). Filtro per stato e **ricerca** su problema, cause e soluzioni.
- **Nuovo problema** / **Modifica**, nell'ordine in cui l'esperto ci ragiona:
  1. il **problema**, con le parole dell'operatore;
  2. le **cause**, una per riga (*+ Aggiungi una causa*);
  3. le **soluzioni** di ogni causa (*+ Aggiungi una soluzione a questa causa*);
  4. **linee e componenti**: i componenti compaiono solo sotto una linea spuntata, con *spunta tutta la stazione*; togliendo la linea si tolgono anche i suoi componenti;
  5. **modelli**: "TUTTI" è spuntato di default e i modelli sotto appaiono spuntati; togliendo la spunta a un modello o a una variante, il problema vale per tutti gli altri. Compaiono solo i modelli lavorati sulle linee spuntate.
- **Salva** apre sempre la domanda *Convalidare il problema?*: **Convalida subito** (gli operatori lo vedono da adesso) oppure **Lascia in revisione** (bozza, non compare in chat). Modificare un problema lo **sostituisce per intero**.
- **Valida** sulle bozze: qualsiasi esperto, anche l'autore.
- **Storico**: ogni creazione, modifica, convalida, import ed eliminazione lascia una copia completa del problema con autore e data. Resta anche dopo l'eliminazione.
- **Elimina** chiede conferma.
- **CSV dei problemi**: vedi la [guida](#guida-ai-csv-per-lesperto).

### Report (solo `expert`)

Link **Report** nella barra in alto.

- **Indicatori** (filtri per periodo e linea): ricerche, quota per esito, quota "nessun dato", **ricerche per linea**, **problemi risolti più spesso** con le **cause e soluzioni** che li hanno risolti, problemi convalidati mai usati. Comprendono anche le ricerche già eliminate, tramite i contatori d'uso.
- **Ricerche da analizzare**: di default solo quelle **senza risposta sicura** ("nessun dato" o confidenza bassa), cioè i buchi della knowledge base. Togliendo la spunta compaiono tutte.
- **Crea problema da questa ricerca**: apre il modulo già compilato con la frase dell'operatore, la sua linea e il suo componente; al salvataggio la ricerca viene conteggiata ed **eliminata** nella stessa operazione. **Scarta**: la conteggia e la elimina senza creare nulla.
- **Esporta in CSV** prima di eliminare (serve anche alla [calibrazione con i dati reali](#con-i-dati-reali-di-un-cliente)): delle ricerche eliminate restano solo i conteggi, senza i testi.

### Utenti e password

- **Utenti** (solo `expert`): crea operatori ed esperti, **Reimposta password** (password dimenticata), **Disattiva** / **Riattiva**. Gli utenti non si eliminano: le loro ricerche e modifiche restano attribuite. Un utente disattivato perde l'accesso alla richiesta successiva, anche con la sessione aperta. Non si può disattivare il proprio account né l'ultimo esperto attivo.
- **Password** (link in alto, tutti): ognuno cambia la propria, reinserendo quella attuale.
- **Tentativi di accesso falliti**: nessun blocco. Dal 5° tentativo fallito con lo stesso username il messaggio di errore lo segnala, e al primo accesso riuscito compare un avviso, una sola volta. Il conteggio è in memoria: si azzera al riavvio del backend.

## Guida ai CSV per l'esperto

Due file, entrambi compatibili con Excel: **prima l'anagrafica, poi i problemi**, perché le colonne del file dei problemi devono corrispondere all'anagrafica.

### Procedura (vale per entrambi)

1. Scarica il file dalla pagina: **Esporta anagrafica** (vale anche come modello; con l'anagrafica vuota contiene righe di esempio) oppure, per i problemi, **Scarica modello** (ha già una colonna per ogni linea, componente, modello e variante attivi) o **Esporta problemi attuali**.
2. Aprilo con Excel, compila e salva con *File → Salva con nome → CSV UTF-8*.
3. Carica il file e premi **Controlla file**: non viene salvato nulla, vedi quanti elementi verranno aggiunti, modificati o lasciati invariati, gli **errori** riga per riga e gli **avvisi**.
4. Se non ci sono errori, premi **Importa**.

### Anagrafica

Una riga per elemento, con il tipo nella prima colonna:

```csv
tipo;linea;stazione;componente;variante;nome;ordine;tipo_componente;costruttore_modello;L01;L02
LINEA;L01;;;;Linea Assemblaggio 1;;;;;
STAZIONE;L01;ST01;;;Avvitatura motore;10;;;;
COMPONENTE;L01;ST01;R10;;Robot avvitatore;;robot;Fanuc M-20iD;;
VARIANTE;;;;M-4500;Motore 4500;;;;1;0
```

| Tipo | Colonne da compilare |
|---|---|
| `LINEA` | `linea` (codice), `nome` |
| `STAZIONE` | `linea`, `stazione` (codice), `nome`, `ordine` (posizione nel flusso, intero da 0) |
| `COMPONENTE` | `linea`, `stazione`, `componente` (codice), `nome`; facoltativi `tipo_componente` e `costruttore_modello` |
| `VARIANTE` | `variante` (codice), `nome` = **nome del modello**; nelle colonne delle linee (dopo quelle fisse) `1` = la variante passa su quella linea, `0` o vuoto = no |

- Il **codice** identifica l'elemento: un codice nuovo lo **aggiunge**, uno esistente con dati diversi lo **modifica**, e l'anteprima lo mostra come avviso con valore vecchio → nuovo. Si possono modificare: nome della linea; nome, tipo e costruttore del componente; modello e linee di una variante. Un modello che non esiste ancora viene creato.
- Una riga può riferirsi a linee e stazioni create **nello stesso file**, anche più in basso.
- Una linea **senza colonna** nel file lascia com'è il collegamento con la variante: cambiano solo le linee con `1` o `0`.
- **Vince l'anagrafica** (errore, file rifiutato): una stazione esistente con nome o ordine diversi, un componente spostato di stazione, una linea o stazione che non esiste né nel file né nell'anagrafica, un elemento nuovo sotto una linea o stazione disattivata, lo stesso elemento due volte nel file.
- Il CSV **non cancella e non disattiva** mai nulla.

### Problemi

Una riga per problema. Il formato:

```csv
id problema;descrizione problema;Causa 1;Soluzione 11;Soluzione 12;Causa 2;Soluzione 21;L01;L02;L01 – ST01 – R10;Motore 4500;Motore 4500 – M-4500
;Il robot non posiziona il pezzo correttamente;Il pezzo non è stato preso correttamente;Regolare la stazione precedente;Serrare le chele;Il centraggio è sbagliato;Verificare i centraggi;1;1;1;0;0
```

- **Cause e soluzioni si leggono per posizione**: ogni colonna "Soluzione…" appartiene alla colonna "Causa…" più vicina alla sua sinistra, qualunque sia il nome. Il numero di cause e soluzioni è libero; le celle vuote vengono saltate.
- Una **soluzione senza la sua causa**, una **causa senza soluzioni** o un problema **senza cause** sono errori.
- **Colonne dei flag** (`1` = sì, `0` o vuoto = no; colonna assente = `0`):
  - `L01` = linea;
  - `L01 – ST01 – R10` = componente (linea, stazione e componente devono corrispondere all'anagrafica);
  - `Motore 4500` = modello, tutte le varianti;
  - `Motore 4500 – M-4500` = variante.
  - Maiuscole, spazi e tipo di trattino non contano (va bene anche ` - `).
  - Le regole sono quelle della [chat](#chat-entrambi-i-ruoli): nessuna linea a 1 = tutte le linee; un componente a 1 vuole a 1 anche la sua linea.
- Un'intestazione che non corrisponde all'anagrafica fa rifiutare il file: il messaggio indica quella giusta, se la trova (per esempio un componente scritto con la stazione sbagliata).
- **id problema**: vuoto = **nuovo** problema; un id esistente lo **sostituisce per intero**; un id inesistente è un errore. Una riga identica al problema salvato non cambia nulla.
- I problemi nuovi e modificati entrano **in revisione**: un caricamento in blocco va controllato prima di arrivare agli operatori.
- Le **descrizioni molto simili** a un altro problema del file o della knowledge base sono segnalate come avviso (non bloccano): se è lo stesso problema, aggiungi lì le cause.
- Non si mette un nuovo flag su un elemento disattivato; quelli già presenti restano.

Per il primo caricamento con gli esperti c'è una traccia di intervista: [database/modello_intervista.md](database/modello_intervista.md).

### Regole comuni

- **Un solo errore blocca tutto il file**: non viene salvato nulla.
- I file **non cancellano mai nulla**: ciò che manca dal file resta invariato.
- **Virgole e punti e virgola nelle frasi**: l'export mette **ogni cella tra virgolette**, così una virgola dentro una frase non viene mai letta come separatore. Se apri il file con *Dati → Da testo/CSV* (Excel) o con la finestra di importazione di LibreOffice, scegli come separatore **solo il punto e virgola** e come delimitatore di testo il **doppio apice** (`"`). Se modifichi e salvi di nuovo da Excel, il file va bene anche senza virgolette.
- Separatore `;` o `,`, codifica UTF-8 (accettato anche il CSV di Excel per Windows), massimo 2 MB e 5000 righe.
- Un testo che inizia con `=`, `+`, `-` o `@` viene esportato con un apostrofo davanti, così Excel non lo esegue come formula. In import l'apostrofo viene tolto.

## Installazione server

Per una knowledge base condivisa da più postazioni della rete aziendale: **Docker Compose** con MySQL, backend e nginx in HTTPS. Guida completa (certificati, aggiornamenti, backup e ripristino, privacy, server senza internet) in **[DEPLOY.md](DEPLOY.md)**.

```bash
cp docker/.env.example docker/.env      # compila le password e JWT_SECRET_KEY
# certificato in docker/nginx/certs/dedalo.crt + dedalo.key (vedi DEPLOY.md)
docker compose --env-file docker/.env up -d --build
```

## App desktop per Windows

Dedalo esiste anche come **app desktop per un singolo PC**: un installer `Dedalo-Setup.exe` crea l'icona sul desktop, e con un doppio clic si apre una finestra con l'app completa. Non servono MySQL, Python né Node sul PC dell'utente.

**Per provarla senza compilare nulla**: scarica l'installer già pronto dalla sezione **[Releases](../../releases)** del repository (asset `Dedalo-Setup.exe` dell'ultima release), ed esegui la procedura descritta in [Primo avvio](#primo-avvio) più sotto.

| | Sviluppo / server | App desktop |
|---|---|---|
| Database | MySQL | SQLite, un file per PC |
| Modello di embedding | PyTorch (sentence-transformers) | lo stesso modello in ONNX Runtime, senza PyTorch |
| Interfaccia | browser, `npm run dev` | finestra nativa (Edge WebView2) |
| Utenti | utenti demo del seed | il primo esperto si crea al primo avvio |
| Knowledge base | condivisa da chi usa il server | **separata per ogni PC** (si trasferisce con i due CSV) |

### Costruire l'installer

Va fatto su **Windows**: la guida con i comandi da copiare è in [packaging/windows/BUILD.md](packaging/windows/BUILD.md). In breve, sul PC Windows:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 -Version 1.0.0
```

### Primo avvio

1. Doppio clic sull'icona **Dedalo**.
2. Schermata *Benvenuto in Dedalo*: username e password del primo **esperto**, lo **stabilimento** (codice e nome, si correggono anche dopo) e se caricare i **dati di esempio** (3 linee con stazioni e componenti, modelli e 20 problemi già convalidati).
3. L'esperto crea linee, stazioni, componenti e modelli dalla pagina **Anagrafica** (o li carica da CSV): agli operatori serve almeno una linea per usare la chat.
4. L'esperto crea gli account degli operatori dalla pagina **Utenti**.

### Dove sono i dati

| Cosa | Percorso |
|---|---|
| Knowledge base e utenti | `%LOCALAPPDATA%\Dedalo\dedalo.db` |
| Copie automatiche prima di un aggiornamento | `%LOCALAPPDATA%\Dedalo\dedalo.db.bak-<data>-<ora>` |
| Configurazione | `%LOCALAPPDATA%\Dedalo\dedalo.env` |
| Log | `%LOCALAPPDATA%\Dedalo\logs\dedalo.log` |

- **Backup**: con Dedalo chiuso, copia `dedalo.db`.
- **Aggiornamento di versione**: al primo avvio dopo l'installazione di una nuova versione, se lo schema del database è cambiato, Dedalo copia `dedalo.db` in `dedalo.db.bak-<data>-<ora>` e poi lo aggiorna (il log riporta il percorso della copia). Se l'aggiornamento fallisce, la finestra mostra il motivo e dove si trova la copia. Le copie non vengono mai cancellate in automatico.
- **Assistente AI**: con Dedalo chiuso, apri `dedalo.env` e segui le istruzioni nel file (per esempio OpenAI).
- **Disinstallazione**: rimuove il programma ma **non** la cartella dei dati, così la knowledge base non si perde per errore.

### Provare l'app desktop su Linux

Serve il modello esportato in ONNX e il frontend costruito in modalità desktop:

```bash
cd backend
python3 -m venv .venv-export
.venv-export/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv-export/bin/pip install optimum-onnx onnxruntime
.venv-export/bin/python scripts/export_onnx_model.py
(cd ../frontend && npm run build -- --mode desktop)
DEDALO_DATA_DIR=/tmp/dedalo-prova .venv/bin/python -m desktop --browser
```

Il venv di export è separato perché `optimum-onnx` richiede una versione di `transformers` incompatibile con quella di sviluppo. `--browser` apre l'app nel browser invece della finestra; `DEDALO_DATA_DIR` usa una cartella dati di prova.

## App desktop per Linux

La stessa app del PC singolo (SQLite locale, nessun server), come pacchetto `.deb` per **Ubuntu 24.04+, Linux Mint 22+ e Debian recenti**. Si apre nel **browser predefinito** (non ha una finestra propria: le librerie grafiche del sistema non si possono includere nel programma). Come si costruisce e come si inviano gli aggiornamenti: [packaging/linux/BUILD.md](packaging/linux/BUILD.md).

### Installazione

Con i due file `dedalo-modello_1.0.0_all.deb` e `dedalo_<versione>_amd64.deb` nella stessa cartella:

```bash
sudo apt install ./dedalo-modello_1.0.0_all.deb ./dedalo_1.0.0_amd64.deb
```

L'icona **Dedalo** compare nel menu delle applicazioni. Il modello (circa 420 MB) è un pacchetto a parte perché cambia quasi mai: **un aggiornamento non lo include**.

### Uso

- **Avvio**: l'icona (o `dedalo` da terminale). Dedalo parte e apre il browser su un indirizzo locale (`http://127.0.0.1:<porta>`). Se lo riavvii mentre è già acceso, riapre quello già in funzione.
- **Chiusura**: chiudere la scheda **non** ferma Dedalo. Usa **Informazioni → Chiudi Dedalo**.
- **Dati**: `~/.local/share/dedalo` (database e configurazione in `dedalo.env`). **Installare, aggiornare o rimuovere il programma non li tocca mai.** Backup: con Dedalo chiuso, copia `dedalo.db`.
- **Messaggi del programma** (utili se qualcosa non parte): avviato con `dedalo` da terminale compaiono nel terminale; avviato dall'icona finiscono nel registro della sessione grafica. Su Linux non c'è un file di log in `logs/`, a differenza di Windows.

### Aggiornamento

Il fornitore invia **due file**: `dedalo_<versione>_amd64.deb` e `dedalo_<versione>_amd64.deb.sig` (la firma).

1. In Dedalo, **Informazioni → Aggiorna da file** (solo esperti): scegli i due file e premi **Installa l'aggiornamento**.
2. Dedalo controlla la **firma**: un file danneggiato, o non inviato dal fornitore, viene rifiutato senza installare nulla. Rifiuta anche la stessa versione già installata. Una versione **più vecchia** si può installare solo dopo una conferma (vedi sotto).
3. Il sistema chiede la **password di amministratore**. Se annulli, il pannello lo dice e non succede nulla.
4. Compare una schermata con una **rotella**, *Aggiornamento in corso*: il pacchetto viene installato (circa un minuto) mentre Dedalo resta aperto. Non chiudere la pagina.
5. Alla fine compare **"Aggiornamento completato con successo, chiudere e riaprire l'applicazione"**: premi **Chiudi Dedalo**, poi riaprilo dall'icona. Al primo avvio la nuova versione aggiorna da sola i dati, dopo aver fatto una **copia di sicurezza** del database (`dedalo.db.bak-<data>-<ora>`, nella cartella dei dati). Se l'installazione fallisce, la schermata mostra il motivo e resta in uso la versione di prima.

**Tornare a una versione precedente.** Scegliendo un pacchetto più vecchio di quello in uso, Dedalo apre un popup che spiega i rischi e chiede conferma (*Installa comunque la versione…*). I rischi: se la versione in uso ha aggiornato la struttura del database, quella vecchia **non si avvia** finché non si ripristina la copia di sicurezza del database (perdendo i dati inseriti dopo) o non si reinstalla la versione nuova; le funzioni arrivate dopo non sono più disponibili. Prima di confermare conviene copiare la cartella dei dati.

**Registro degli aggiornamenti**: ogni installazione fatta da Dedalo aggiunge una riga a `/var/lib/dedalo/update-history.log`, scritto dal comando di installazione come amministratore (l'utente non può modificarlo). Ogni riga riporta data, versione di partenza e di arrivo, esito, utente del PC e utente di Dedalo che ha confermato; un ritorno indietro è marcato **RITORNO A VERSIONE PRECEDENTE CONFERMATO**. Le installazioni fatte da terminale con `apt` non passano da Dedalo e non compaiono nel registro.

**Numerazione.** Le versioni pubblicate partono da **1.0.0**. Le versioni dalla 2.1.0 alla 3.0.4 sono state di prova, usate per mettere a punto gli aggiornamenti; un PC con una di queste installata passa alla 1.0.0 da terminale: `sudo apt install --allow-downgrades ./dedalo_1.0.0_amd64.deb` (la 1.0.0 ha lo stesso codice e lo stesso database della 3.0.4).

Da terminale, in alternativa: `sudo apt install ./dedalo_<nuova-versione>_amd64.deb` (senza il controllo della firma: usalo solo con file di cui ti fidi).

Se dopo un aggiornamento qualcosa non va, il database di prima è nella copia di sicurezza. Se una versione più vecchia trova un database aggiornato da una più nuova, si rifiuta di avviarsi ("i dati sono stati aggiornati da una versione più recente") **senza modificare i dati**.

## Configurazione

### Backend: `backend/.env`

Template commentato in [backend/.env.example](backend/.env.example). Le variabili d'ambiente del sistema hanno la precedenza sul file.

| Variabile | Default | Descrizione |
|---|---|---|
| `DB_HOST` / `DB_PORT` | `localhost` / `3306` | server MySQL |
| `DB_USER` / `DB_PASSWORD` | — (obbligatorie) | credenziali MySQL |
| `DB_NAME` | `dedalo` | database dell'applicazione |
| `DB_TEST_NAME` | `dedalo_test` | database dei test; **deve** essere diverso da `DB_NAME` |
| `DB_BACKEND` | `mysql` | `mysql` oppure `sqlite` (l'app desktop lo imposta da sola) |
| `SQLITE_PATH` | `dedalo.db` | file del database, solo con `DB_BACKEND=sqlite` |
| `JWT_SECRET_KEY` | — (obbligatoria) | chiave di firma dei token |
| `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | `HS256` / `480` | firma e durata del token |
| `EMBEDDING_BACKEND` | `sentence-transformers` | `sentence-transformers` (PyTorch) oppure `onnx` (modello esportato) |
| `EMBEDDING_MODEL` | `nickprock/sentence-bert-base-italian-xxl-uncased` | modello di embedding locale |
| `ONNX_MODEL_DIR` | `backend/models/sentence-bert-base-italian-xxl-uncased` | cartella del modello esportato, solo con `EMBEDDING_BACKEND=onnx` |
| `SAMPLE_REGISTRY_CSV` / `SAMPLE_PROBLEMS_CSV` | vuote | anagrafica e problemi proposti come dati di esempio al primo avvio (vuote = opzione non disponibile; l'app desktop le imposta da sola) |
| `IMPORT_DUPLICATE_THRESHOLD` | `0.92` | somiglianza (0-1) da cui l'anteprima dell'import segnala due descrizioni di problema quasi uguali; solo avvisi, da calibrare sui testi reali |
| `LOGIN_WARN_THRESHOLD` | `5` | tentativi falliti con lo stesso username dopo i quali compare l'avviso (non blocca mai) |
| `LOG_USER_ID` | `true` | `false` = il registro delle ricerche non salva chi ha fatto la ricerca (opzione privacy) |
| `EMBEDDING_QUERY_PREFIX` / `EMBEDDING_DOCUMENT_PREFIX` | vuote | prefissi richiesti da alcuni modelli (es. e5: `query: ` / `passage: `) |
| `SEMANTIC_USE_FUZZY` | `true` | usa anche la somiglianza fuzzy (aiuta con i refusi) |
| `SEMANTIC_RECALL_THRESHOLD` | `0.50` | sotto questo punteggio un problema non viene mostrato |
| `SEMANTIC_MATCH_THRESHOLD` | `0.65` | da qui in su la risposta è "sicura"; tra le due soglie è "incerta" |
| `DISAMBIGUATION_SCORE_GAP` | `0.05` | due problemi più vicini di così provocano una domanda di scelta |
| `PROBABILITY_TEMPERATURE` | `0.03` | quanto la probabilità premia il punteggio migliore |
| `PROBABILITY_UNKNOWN_SCORE` | `0.60` | punteggio della quota "nessuno di questi problemi" |
| `MAX_CANDIDATES` | `5` | problemi mostrati al massimo |
| `AI_PROVIDER` | `none` | `none`, `api` oppure `local` |
| `MAX_LLM_QUESTIONS` | `3` | domande che l'assistente AI può fare in una conversazione |
| `AI_TIMEOUT_SECONDS` | `30` | oltre questo tempo la risposta passa al flusso offline |
| `AI_API_URL` / `AI_API_KEY` / `AI_API_MODEL` | vuote | solo con `AI_PROVIDER=api` |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `http://localhost:11434` / vuota | solo con `AI_PROVIDER=local` |
| `CORS_ORIGINS` | `http://localhost:5173` | indirizzi del frontend autorizzati, separati da virgola |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `APP_HOST` / `APP_PORT` / `APP_RELOAD` | `127.0.0.1` / `8000` / `false` | server |

> Le soglie sono calibrate sui dati di esempio. Con dati reali, prima di cambiarle rilancia lo script di calibrazione (vedi [Test e calibrazione](#test-e-calibrazione)).

### Frontend: `frontend/.env`

| Variabile | Default | Descrizione |
|---|---|---|
| `VITE_API_URL` | `http://127.0.0.1:8000` | indirizzo del backend (pubblico: mai segreti qui) |

## Assistente AI (opzionale)

Con `AI_PROVIDER=none` (default) la chat è **completamente deterministica e offline**. Con un provider attivo, a ogni turno il modello riceve i problemi già trovati nel database (con le loro cause e soluzioni) e la conversazione, e può soltanto:

- **fare una domanda** all'operatore (al massimo `MAX_LLM_QUESTIONS`);
- **restringere** i problemi a quelli compatibili con le risposte;
- **dichiarare** che nessun problema è compatibile.

Il backend valida ogni risposta: un id inventato, una domanda oltre il limite, un JSON malformato, un timeout o un errore fanno scattare la **risposta offline**, e l'interfaccia lo segnala. Ordine e probabilità dei problemi, e ordine delle cause, sono sempre calcolati dai dati, mai dal modello.

| `AI_PROVIDER` | Cosa fa | Note |
|---|---|---|
| `none` (default) | nessuna AI | nessun testo lascia la macchina, nessun costo |
| `api` | API compatibile OpenAI (`POST {AI_API_URL}/chat/completions`, JSON mode) | ⚠️ **a pagamento**, e la conversazione con problemi, cause e soluzioni candidati **esce dalla rete aziendale**: solo per la demo, mai con dati di produzione |
| `local` | modello servito da [Ollama](https://ollama.com) | gratuito, i dati restano in azienda; su CPU le risposte richiedono diversi secondi |

OpenAI per la demo:

```ini
AI_PROVIDER=api
AI_API_URL=https://api.openai.com/v1
AI_API_KEY=sk-...
AI_API_MODEL=gpt-4o-mini
```

Ollama:

```bash
ollama pull qwen2.5:3b
```

```ini
AI_PROVIDER=local
OLLAMA_MODEL=qwen2.5:3b
AI_TIMEOUT_SECONDS=60
```

Se manca una variabile obbligatoria per il provider scelto, il backend **non si avvia** e indica quale.

## API

Documentazione interattiva su http://127.0.0.1:8000/docs. Tutti gli endpoint tranne login, `/setup` e `/about` richiedono `Authorization: Bearer <token>`.

| Metodo | Endpoint | Ruolo | Descrizione |
|---|---|---|---|
| POST | `/auth/login` | pubblico | login con form `username` e `password` |
| GET | `/auth/me` | tutti | utente corrente |
| POST | `/auth/password` | tutti | cambia la propria password (`current_password`, `new_password`) |
| GET | `/setup/status` | pubblico | `{"needs_setup": true}` se non esiste ancora nessun utente, e se i dati di esempio sono disponibili |
| POST | `/setup` | pubblico, **solo senza utenti** | crea il primo esperto e lo stabilimento (`plant_code`, `plant_name`: entrambi o nessuno) ed eventualmente carica i dati di esempio (`load_sample_diagnostics`) |
| GET | `/registry` | tutti | tutta l'anagrafica, elementi disattivati compresi |
| PUT | `/registry/plant` | expert | imposta o corregge lo stabilimento |
| POST / PUT | `/registry/lines`, `/registry/lines/{line_id}` | expert | crea una linea; ne modifica codice, nome e stato |
| POST / PUT | `/registry/stations`, `/registry/stations/{station_id}` | expert | crea una stazione; la modifica solo per attivarla o disattivarla |
| POST / PUT | `/registry/components`, `/registry/components/{component_id}` | expert | crea un componente; ne modifica nome, tipo, costruttore e stato |
| POST / PUT | `/registry/models`, `/registry/models/{model_id}` | expert | crea un modello; ne modifica nome e stato |
| POST / PUT | `/registry/variants`, `/registry/variants/{variant_id}` | expert | crea una variante con le sue linee; ne modifica modello, linee e stato |
| GET | `/registry/export` | expert | anagrafica in CSV (anche come modello) |
| POST | `/registry/import?dry_run=true` | expert | import dell'anagrafica (`multipart/form-data`, campo `file`); `dry_run=false` scrive |
| GET | `/problems?search=&validation_status=` | tutti | problemi con cause, soluzioni e flag |
| GET | `/problems/{problem_id}` | tutti | un problema |
| POST | `/problems?source_conversation_id=` | expert | crea; con `source_conversation_id` elimina nella stessa transazione la ricerca da cui nasce |
| PUT | `/problems/{problem_id}` | expert | sostituisce il problema per intero |
| POST | `/problems/{problem_id}/validate` | expert | convalida una bozza |
| GET | `/problems/{problem_id}/history` | expert | storico, anche di un problema eliminato |
| DELETE | `/problems/{problem_id}` | expert | elimina (lo storico resta) |
| GET | `/problems/export` / `/problems/import-template` | expert | problemi in CSV / modello con le colonne dell'anagrafica |
| POST | `/problems/import?dry_run=true` | expert | import dei problemi; `dry_run=false` scrive |
| POST | `/chat` | tutti | un turno della conversazione (con `conversation_id` viene registrato) |
| POST | `/chat/sessions/{conversation_id}/outcome` | tutti | esito: `open`, `resolved` (+ `resolved_problem_id`, `resolved_cause_position`, `resolved_solution_position`), `not_resolved`, `escalated`, nota facoltativa; sovrascrive il precedente |
| GET | `/chat/sessions?date_from=&date_to=&line_id=&component_id=&unanswered_only=` | expert | ricerche registrate con i turni |
| GET | `/chat/sessions/{conversation_id}` | expert | una ricerca con i turni |
| GET | `/chat/sessions/export?date_from=&date_to=` | expert | ricerche in CSV, una riga per turno |
| DELETE | `/chat/sessions/{conversation_id}` | expert | somma la ricerca ai contatori d'uso e la elimina |
| GET | `/chat/reports/unanswered?date_from=&date_to=&line_id=&component_id=` | expert | ricerche ancora registrate finite in "nessun dato" o a confidenza bassa |
| GET | `/chat/reports/usage?date_from=&date_to=&line_id=` | expert | indicatori d'uso (contatori + ricerche ancora registrate) |
| GET | `/users` | expert | elenco utenti |
| POST | `/users` | expert | crea un utente (`operator` o `expert`) |
| PUT | `/users/{user_id}/password` | expert | reimposta la password di un utente |
| PUT | `/users/{user_id}/active` | expert | disattiva o riattiva (409 per sé stessi e per l'ultimo esperto attivo) |
| GET | `/about` | pubblico | versione e funzioni dell'app desktop disponibili |
| POST | `/app/shutdown` | tutti | chiude l'app desktop (404 su un server) |
| POST / GET | `/app/update`, `/app/update/status` | expert | aggiornamento da file firmato dell'app Linux (404 su un server); una versione più vecchia risponde 409 finché non viene rimandata con `allow_downgrade=true` |

Un turno della chat. Il server non conserva la conversazione: il client invia ogni volta tutti i messaggi e i problemi esclusi dalle scelte.

```json
POST /chat
{
  "line_id": 1,
  "component_id": null,
  "model_id": 100,
  "variant_id": null,
  "conversation_id": "3b241101-e2bb-4255-8caf-4136c566a962",
  "messages": [{ "role": "operator", "content": "il robot appoggia il pezzo fuori posto" }],
  "excluded_problem_ids": []
}
```

Risposta (abbreviata):

```json
{
  "status": "hypotheses",
  "confidence": "high",
  "mode": "deterministic",
  "ai_fallback": false,
  "hypotheses": [
    {
      "problem_id": 1,
      "description": "Il robot non posiziona il pezzo correttamente",
      "score": 0.778,
      "probability": 88,
      "causes": [
        { "position": 3, "description": "Il robot è andato a sbattere e ha perso i riferimenti", "resolved_count": 2,
          "solutions": [{ "position": 1, "description": "..." }] }
      ]
    }
  ],
  "unknown_probability": 5,
  "follow_up": null
}
```

- `line_id` è obbligatorio; `component_id`, `model_id` e `variant_id` sono facoltativi (`variant_id` richiede `model_id`). Un componente di un'altra linea, un modello o una variante non lavorati su quella linea, o un elemento disattivato danno 400; un elemento inesistente dà 404.
- `conversation_id` (UUID generato dal client a ogni nuova conversazione) è facoltativo: senza, la risposta è identica e non si registra nulla. Un errore nella scrittura del registro non fa mai fallire la risposta.
- `status`: `hypotheses` oppure `no_match`. Chi usa l'API deve sempre decidere in base a questo campo.
- `confidence`: `high` o `low`. `mode`: `deterministic` o `llm`.
- Le `probability` dei problemi più `unknown_probability` sommano a 100. Le cause arrivano già in ordine; `position` è il loro numero.
- `follow_up.type`: `choice` (opzioni con `problem_ids`; scegliere un'opzione = aggiungere gli id delle altre a `excluded_problem_ids`) oppure `question` (domanda del modello, da rimandare come messaggio `assistant` insieme alla risposta dell'operatore).

**Codici di stato:**

| Codice | Significato |
|---|---|
| `200` | ok, anche per `no_match` e per l'anteprima di un import |
| `201` | risorsa creata |
| `400` | richiesta non valida: body malformato, elemento disattivato, componente senza la sua linea, contesto della chat incoerente, CSV con errori (il report è in `detail`) |
| `401` | token mancante, scaduto o non valido |
| `403` | ruolo insufficiente |
| `404` | risorsa non trovata |
| `409` | codice o nome già usato, username già esistente, primo avvio già completato |

## Test e calibrazione

### Backend

Ogni test che usa il database gira **due volte**: su MySQL (`dedalo_test`, svuotato e ricostruito con le migrazioni e `seed.sql` a ogni esecuzione; `dedalo` non viene mai toccato) e su SQLite (un file temporaneo). Nel nome del test compare `[mysql]` o `[sqlite]`. L'app di test usa un embedder finto, quindi la suite è veloce. Le regole dei flag e l'ordine delle cause sono provati anche come logica pura, senza database.

I 12 test marcati `model` caricano il modello vero (PyTorch e ONNX) su un database SQLite temporaneo con i dati di esempio: picco di circa 1,5 GB di RAM, qualche minuto. Lanciati mentre altri programmi occupavano gran parte della RAM, i test con il modello hanno bloccato il PC per memoria esaurita. Per questo, quando fanno parte dei test selezionati:

- all'avvio compare l'avviso *"i test che verranno eseguiti richiedono parecchia memoria…"*;
- pytest controlla la RAM disponibile e, se è **sotto i 2 GB**, si ferma **prima** di caricare i modelli, spiegando cosa fare.

Quelli su ONNX vengono saltati finché il modello non è esportato.

```bash
cd backend
.venv/bin/python -m pytest                                      # tutta la suite, con avviso e controllo della memoria
.venv/bin/python -m pytest -m "not model"                       # solo i test senza modello vero
.venv/bin/python -m pytest --cov=app --cov=desktop --cov-report=term-missing  # con copertura
```

Nessun test chiama servizi esterni: i provider AI sono testati con un trasporto HTTP simulato.

### Calibrazione del matching

`tests/fixtures/problem_queries.json` contiene 46 frasi scritte come un operatore sui 20 problemi di esempio, con l'esito atteso: 34 parafrasi, 8 frasi senza risposta (argomenti estranei o problema cercato sulla linea sbagliata) e 4 negazioni. Il contesto (linea, componente, modello, variante) è scritto con i codici. Lo script misura il modello su quelle frasi, con lo stesso filtro della chat, su un database SQLite temporaneo con i dati di esempio (non serve MySQL):

```bash
cd backend
.venv/bin/python -m scripts.evaluate_matching                   # modello configurato
.venv/bin/python -m scripts.evaluate_matching --models intfloat/multilingual-e5-base --details
```

Stampa il confronto con il motore fuzzy, la tabella soglia per soglia, la distribuzione nelle tre fasce, la calibrazione delle probabilità e i distacchi tra i primi due problemi. Ultima misura (03/12/2026, modello predefinito): problema giusto tra i primi 3 in 34/34, primo in 33/34, nessuna frase estranea come risultato sicuro, negazioni 3/4. Il caso di negazione non riconosciuto è segnato nella fixture con `known_limit` e i test lo saltano (vedi i limiti in [workflow_sviluppo.md](workflow_sviluppo.md)).

#### Con i dati reali di un cliente

Le soglie predefinite sono calibrate sulle frasi di esempio. Con un cliente si ricalibrano sulle ricerche vere, quelle marcate **Risolto** con il problema giusto:

```bash
cd backend
# 1. fixture del cliente dalle ricerche ancora registrate e/o dai CSV esportati dalla pagina Report
.venv/bin/python -m scripts.export_calibration_fixture --from-log --from-csv dedalo_ricerche.csv \
    --output ../calibrazione/cliente.json
# 2. valutazione sul database del cliente (MySQL per nome, oppure il file SQLite di un'installazione desktop)
.venv/bin/python -m scripts.evaluate_matching --fixture ../calibrazione/cliente.json --database dedalo
.venv/bin/python -m scripts.evaluate_matching --fixture ../calibrazione/cliente.json --sqlite ~/.local/share/dedalo/dedalo.db
```

- La fixture di esempio dei test non viene mai toccata (lo script rifiuta di sovrascriverla). La cartella `calibrazione/` è esclusa da Git: contiene le frasi degli operatori.
- Entrano solo le ricerche *Risolto* con il problema indicato; gli altri esiti non dicono con certezza se il problema giusto c'era.
- Quando ricalibrare: a ogni blocco consistente di nuovi problemi, oppure ogni circa 200 nuove ricerche risolte. Aggiorna le soglie in `.env` (o `docker/.env`) e annota data e valori nel registro delle calibrazioni (vedi [DEPLOY.md](DEPLOY.md#10-registro-delle-calibrazioni)).

## Risoluzione dei problemi

| Problema | Soluzione |
|---|---|
| `No matching distribution found for torch==2.14.0+cpu` | installa prima PyTorch dall'indice CPU (vedi [Backend](#2-backend)) |
| Il download di PyTorch pesa diversi GB | stai installando la versione CUDA: annulla e usa `--index-url https://download.pytorch.org/whl/cpu` |
| Il primo avvio resta fermo per minuti | è il download del modello da Hugging Face: succede solo la prima volta |
| `We couldn't connect to 'https://huggingface.co'` all'avvio | il modello non è ancora in cache e manca internet: avvia una volta con la rete |
| Il backend occupa ~1-2 GB di RAM | normale: è il modello di embedding caricato in memoria |
| `ensurepip is not available` | `sudo apt install python3.12-venv`, poi `python3 -m venv --clear .venv` |
| `node: command not found` in un nuovo terminale | riapri il terminale oppure `source ~/.nvm/nvm.sh` |
| "Server non raggiungibile" nel frontend | backend spento, oppure `VITE_API_URL` sbagliato |
| Errore CORS nel browser | aggiungi l'indirizzo del frontend a `CORS_ORIGINS` e riavvia |
| `Unknown column` / `Table 'problems' doesn't exist` | database non aggiornato: lancia `migrate.py` (vedi [Aggiornamento](#aggiornamento)) |
| `table ... already exists` con `alembic upgrade head` | il database è stato creato prima delle migrazioni: usa `.venv/bin/python migrate.py`, che lo adotta |
| `Database not migrated: ... v1 tables` / `only part of the Dedalo v2 tables` | il database non è né vuoto né v2: `migrate.py` non lo modifica. La v1 non si migra: ricrea il database da vuoto |
| `ONNX model not found` | esporta il modello (vedi [Provare l'app desktop su Linux](#provare-lapp-desktop-su-linux)) oppure usa `EMBEDDING_BACKEND=sentence-transformers` |
| `AI_PROVIDER=... requires these variables in .env` | imposta le variabili indicate oppure `AI_PROVIDER=none` |
| Le risposte riportano "Assistente AI non disponibile" | provider irraggiungibile, lento (`AI_TIMEOUT_SECONDS`) o risposta non valida: il motivo è nel log del backend |
| `DB_TEST_NAME must differ from DB_NAME` nei test | protezione voluta |
| Warning `StarletteDeprecationWarning ... httpx2` nei test | viene da una libreria, per ora non serve fare nulla |
