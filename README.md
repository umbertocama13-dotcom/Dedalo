# Dedalo

Assistente di troubleshooting guidato per impianti e linee produttive ad alta complessità meccatronica (**Proof of Concept**).

L'operatore sceglie la **famiglia di prodotto** (e la **fase del ciclo**, se la conosce) e descrive il sintomo **con parole sue**. Dedalo cerca per significato nella knowledge base scritta dagli esperti e restituisce **una lista di ipotesi con la probabilità stimata**: componente, causa e soluzione. Quando le ipotesi sono vicine fa una domanda per restringerle.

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

La ricerca del sintomo giusto è **sempre semantica e deterministica**: un modello di embedding locale confronta il significato di quello che scrive l'operatore con i sintomi registrati, senza bisogno di un LLM e senza inviare nulla fuori dalla macchina. Causa e soluzione mostrate arrivano **sempre e solo dalla knowledge base**: nessun testo viene mai generato.

Un LLM, facoltativo (vedi [Assistente AI](#assistente-ai-opzionale)), può aggiungersi sopra questo motore per rendere la conversazione più naturale: fa domande per restringere le ipotesi quando sono vicine tra loro, ma non decide mai da solo la diagnosi finale, e ogni sua risposta viene validata prima di essere mostrata. Spento, l'app resta comunque completa, offline e gratuita.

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
- [Guida al CSV per l'esperto](#guida-al-csv-per-lesperto)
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

- **Ricerca semantica in locale**: modello di embedding italiano (sentence-transformers) più somiglianza fuzzy per i refusi. "La cella si pianta a metà ciclo" trova "La cella di saldatura non completa il ciclo ed entra in allarme".
- **Ipotesi con probabilità stimata**, compresa la quota "*nessuna di queste ipotesi*", così un'ipotesi debole non appare mai al 100%.
- **Tre esiti**: ipotesi sicure, ipotesi incerte (con avviso), nessun dato.
- **Domande di scelta deterministiche** costruite dai dati (sintomo o componente); "*Nessuna di queste*" esclude le opzioni proposte.
- **Regola sulla negazione**: "la pinza chiude completamente" non restituisce "la pinza non chiude completamente".
- **Fasi facoltative**: una diagnosi può valere per tutte le famiglie, per una famiglia o per una sola fase.
- **Assistente AI facoltativo** (OpenAI o Ollama): pone domande e restringe le ipotesi, ma non scrive mai cause o soluzioni; se sbaglia o non risponde, subentra il flusso deterministico.
- **Interfaccia esperto**: elenco con filtri e ricerca, creazione, modifica, eliminazione.
- **Import/export CSV** compatibile con Excel, con anteprima e salvataggio tutto-o-niente.
- **Due ruoli (RBAC)**: `expert` gestisce la knowledge base, `operator` consulta soltanto.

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
│   ├── seed_catalog.sql            # 3 famiglie e le loro fasi
│   ├── seed.sql                    # utenti demo + 36 diagnosi (sviluppo e test)
│   └── sample_diagnostics.csv      # le stesse 36 diagnosi, caricabili al primo avvio dell'app desktop
├── backend/
│   ├── migrations/                 # schema del database: migrazioni Alembic (MySQL e SQLite)
│   ├── alembic.ini                 # configurazione della riga di comando alembic
│   ├── migrate.py                  # porta il database configurato all'ultima versione dello schema
│   ├── app/
│   │   ├── main.py                 # create_app(): assembla l'applicazione
│   │   ├── config.py               # lettura centralizzata di .env
│   │   ├── db.py / dependencies.py / logging_config.py
│   │   ├── db_migrations.py        # applica le migrazioni, adotta i database creati prima di Alembic
│   │   ├── routes/                 # endpoint HTTP (sottili)
│   │   ├── schemas/                # validazione input/output (Pydantic)
│   │   ├── services/
│   │   │   ├── embeddings/         # interfaccia Embedder, modello locale, cache per testo
│   │   │   ├── matching/           # matcher semantico, fuzzy (baseline v1), regola negazione
│   │   │   ├── ai/                 # interfaccia AIProvider + backend none/api/local
│   │   │   ├── diagnosis_service.py        # conversazione
│   │   │   ├── disambiguation_service.py   # domanda di scelta deterministica
│   │   │   ├── llm_advisor_service.py      # passo LLM con validazione
│   │   │   ├── probability_service.py      # percentuali
│   │   │   ├── knowledge_base_service.py   # CRUD ed export
│   │   │   ├── csv_service.py / import_service.py
│   │   │   └── ...
│   │   ├── repositories/           # query SQL
│   │   └── utils/                  # funzioni generiche copiate da function_archive
│   ├── desktop/                    # launcher dell'app desktop (finestra, SQLite, primo avvio)
│   ├── scripts/evaluate_matching.py  # calibrazione di modello e soglie
│   ├── scripts/export_onnx_model.py  # esporta il modello in ONNX per l'app desktop
│   ├── tests/                      # suite pytest + fixtures/operator_queries.json
│   ├── run.py                      # unico punto di avvio del server
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── services/api.js         # unico ponte verso il backend
│   │   ├── components/             # TopBar, ContextSelector, StationMachineSelector, ChatInput, ChatMessageList, DiagnosisResult,
│   │   │                           # ChoiceOptions, DiagnosticsTable, DiagnosticForm, ComponentPicker, AssetForm, ComponentForm,
│   │   │                           # AssetTree, InstallationFields, InstallationForm, CsvGuide, CsvImportPanel, LoginForm
│   │   ├── pages/                  # LoginPage, SetupPage, ChatPage, KnowledgeBasePage, AssetsPage, UsersPage
│   │   ├── utils/                  # saveFile.js (download), assetTree.js (gerarchia degli impianti)
│   │   ├── styles/app.css
│   │   ├── App.jsx                 # routing e sessione
│   │   └── main.jsx
│   ├── vitest.setup.js             # preparazione comune dei test (matcher, pulizia tra un test e l'altro)
│   └── package.json
├── packaging/windows/              # PyInstaller, Inno Setup, build.ps1 e guida BUILD.md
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

**Tabelle e dati di esempio** (dalla cartella `backend/`, con `.env` già compilato):

```bash
.venv/bin/python migrate.py
mysql --default-character-set=utf8mb4 -u dedalo -p dedalo < ../database/seed_catalog.sql
mysql --default-character-set=utf8mb4 -u dedalo -p dedalo < ../database/seed.sql
```

- `migrate.py` crea tutte le tabelle applicando le migrazioni in `backend/migrations/`, sul database indicato in `.env`. Rilanciarlo non cambia nulla se il database è già aggiornato.
- I due seed sono facoltativi (famiglie, fasi, utenti demo e 36 diagnosi). L'ordine conta: `seed.sql` usa le famiglie create da `seed_catalog.sql`. `--default-character-set=utf8mb4` evita che le lettere accentate vengano salvate male.
- Per controllare che i vincoli siano stati applicati: `SHOW CREATE TABLE diagnostics;` deve mostrare `chk_diagnostics_phase_requires_family` e `fk_diagnostics_phase_family`.

### 3. Frontend

```bash
cd frontend
npm ci
```

`frontend/.env` serve solo se il backend non è su `http://127.0.0.1:8000` (vedi `frontend/.env.example`).

## Aggiornamento

### Database esistente (v2 e successive)

Dopo ogni aggiornamento del codice, dalla cartella `backend/`:

```bash
mysqldump --default-character-set=utf8mb4 -u dedalo -p dedalo > ../dedalo-backup-$(date +%Y%m%d).sql
.venv/bin/python migrate.py
```

- **Prima il backup**: MySQL non annulla una modifica di schema riuscita a metà. Se qualcosa va storto, si ripristina con `mysql ... dedalo < dedalo-backup-<data>.sql`.
- `migrate.py` applica solo le migrazioni mancanti e non tocca i dati.
- Un database v2 creato **prima** delle migrazioni (con il vecchio `schema.sql`) viene riconosciuto e **adottato**: è marcato come versione iniziale e poi aggiornato, senza ricrearlo. Per questo si usa `migrate.py` e non `alembic upgrade head`, che su quel database fallirebbe ("table already exists").
- Un database che non è né vuoto né v2 (per esempio con tabelle v1) viene rifiutato: il comando termina con un errore che lo spiega e non modifica nulla.
- L'app desktop fa tutto questo da sola all'avvio, con una copia del file prima di aggiornare (vedi [Dove sono i dati](#dove-sono-i-dati)).

### Da v1

La v2 sostituisce le tabelle `base_diagnostics` e `diagnostic_exceptions` con un'unica tabella `diagnostics`. Non esiste una migrazione automatica: il PoC contiene solo dati di esempio.

1. Se hai inserito diagnosi a mano in v1, annotale prima di procedere.
2. Ricrea il database da vuoto: in `sudo mysql` esegui `DROP DATABASE dedalo;` e il `CREATE DATABASE dedalo ...` della sezione [Database](#1-database) (⚠️ cancella tutti i dati), poi i comandi di *Tabelle e dati di esempio* della sezione [Backend](#2-backend).
3. Installa le nuove dipendenze (sezione [Backend](#2-backend), comandi `pip`).
4. In `backend/.env` elimina `MATCH_SCORE_THRESHOLD` (non più usata) e, se vuoi, copia le nuove variabili da `.env.example`. Senza, valgono i default calibrati.

## Avvio

**Backend:**

```bash
cd backend
.venv/bin/python run.py
```

Al primo avvio il modello viene scaricato (qualche minuto). Agli avvii successivi il backend carica il modello e calcola i vettori di tutti i sintomi in pochi secondi, prima di accettare richieste.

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
| `expert` | `expert_demo` | `expert123` | chat, gestione della knowledge base, import/export CSV |
| `operator` | `operator_demo` | `operator123` | solo chat |

⚠️ Credenziali **solo per lo sviluppo locale**: vanno rimosse prima di qualsiasi uso reale.

## Uso

### Chat di diagnosi (entrambi i ruoli)

1. Scegli **stazione** e **macchina** (obbligatorie): la macchina restringe le ipotesi a quelle collegate a quella macchina più quelle valide per tutte le macchine.
2. Scegli la **famiglia di prodotto**. Il valore predefinito "*Tutte (solo diagnosi generiche)*" cerca solo le diagnosi valide per ogni famiglia (per esempio il trasportatore pallet, comune a tutta la linea). La **fase** è facoltativa e si sceglie solo con una famiglia: se la cella si ferma e non sai dove sta il guasto, lascia "*Non so / tutte le fasi*".
3. Descrivi il sintomo con parole tue e premi Invio (Shift+Invio va a capo).
4. Leggi la risposta:
   - **ipotesi**, ordinate per probabilità stimata. Per ognuna: componente, ambito (tutte le famiglie, tutta la famiglia, una fase), barra della probabilità, sintomo registrato, causa e soluzione. In fondo, la quota "*Nessuna di queste ipotesi*";
   - **"Nessuna corrispondenza sicura"** (riquadro giallo): le ipotesi sono solo simili al sintomo, da verificare con attenzione;
   - **"Nessun dato disponibile"**: nulla di compatibile, nessuna procedura suggerita.
5. Se compare una **domanda di scelta**, tocca l'opzione giusta: le ipotesi delle altre opzioni vengono escluse. "*Nessuna di queste*" le esclude tutte.
6. Con l'assistente AI attivo può comparire una **domanda aperta**: rispondi nella casella di testo.
7. Sotto la risposta, **Com'è andata?**: *Risolto con questa ipotesi* (scegli quale), *Non risolto* o *Ho chiamato l'esperto*, con una nota facoltativa. Si può cambiare: vale l'ultimo esito dato.
8. "*Nuova conversazione*" azzera la chat. Anche cambiare stazione, macchina, famiglia o fase avvia una nuova conversazione.

**Registro delle consultazioni.** Ogni conversazione dell'interfaccia viene registrata: testi dell'operatore, ipotesi mostrate, esito, contesto e (salvo `LOG_USER_ID=false`) l'utente. **I testi restano a tempo indeterminato**, finché un esperto non li analizza ed elimina una conversazione alla volta: scartandola, oppure creando da essa una nuova diagnosi. Prima di eliminarla, la conversazione viene sommata ai **contatori d'uso**, che non si cancellano mai. Valutate con i vostri referenti le implicazioni su privacy e controllo dei lavoratori (questa non è una consulenza legale).

Se stabilimento e linea dell'installazione non sono ancora impostati (database creati prima di questa versione), la chat è **bloccata**: un esperto li imposta dalla schermata che compare al suo posto, un operatore vede l'invito a chiamare un esperto.

Esempi con i dati del seed (modalità offline), con una stazione e una macchina qualsiasi (nel seed nessuna diagnosi è ancora collegata a un componente, quindi la macchina non toglie ipotesi):

| Famiglia / fase | Testo | Risultato |
|---|---|---|
| Cella di saldatura robotizzata / non indicata | `la cella si pianta e va in allarme a metà ciclo` | 3 ipotesi a pari probabilità (nastro pallet, barriera, torcia) e domanda sul componente |
| stessa, dopo aver scelto "Nastro trasportatore pallet" | — | l'ipotesi del nastro pallet in cima |
| Confezionatrice flow-pack / 1. Svolgimento film | `il nastro ogni tanto si stoppa` | ipotesi incerte con domanda di scelta tra i sintomi |
| Cella di assemblaggio robotizzata / 2. Serraggio in pinza | `La pinza del robot chiude completamente` | non propone "la pinza non chiude completamente" |
| Cella di saldatura robotizzata / 3. Saldatura | `l'arco non si accende` | ipotesi sul generatore di saldatura |
| Cella di saldatura robotizzata / non indicata | `il muletto ha una ruota bucata` | ipotesi incerta, quasi tutta la probabilità a "nessuna di queste" |
| qualsiasi | `il caffè della macchinetta è freddo` | Nessun dato disponibile |

### Knowledge base (solo `expert`)

Link **Knowledge base** nella barra in alto.

- **Filtri** per famiglia e fase, **ricerca** su sintomo, componente, causa e soluzione. Il filtro famiglia mostra solo le diagnosi scritte per quella famiglia, non quelle generiche.
- **Nuova diagnosi** / **Modifica**: sintomo, componente, causa, soluzione e ambito. Famiglia vuota = tutte le famiglie; fase vuota = tutta la famiglia.
- **Salva** apre sempre la domanda *Convalidare la diagnosi?*: **Convalida subito** (gli operatori la vedono da adesso) oppure **Lascia in revisione** (bozza, non compare in chat). Vale anche per le modifiche: una diagnosi convalidata lasciata in revisione sparisce dalla chat finché qualcuno non la riconvalida.
- **Stato** (filtro *Da validare*) e pulsante **Valida** sulle bozze: qualsiasi esperto può convalidare, anche l'autore.
- **Storico**: ogni creazione, modifica, convalida, import ed eliminazione lascia una copia della riga con autore e data. Lo storico resta anche dopo l'eliminazione (si consulta, non si ripristina in automatico).
- **Elimina** chiede conferma.
- **Import ed export CSV**: vedi la guida qui sotto, riportata anche nella pagina.

Ogni modifica è visibile subito in chat, senza riavvii.

- **Componente registrato** (facoltativo): collega la diagnosi a un componente della pagina Impianti, e quindi alla sua macchina. Il testo "*Componente*" resta quello mostrato all'operatore. Se la stazione, la macchina o il componente non esistono ancora, **Crea qui** li crea in ordine (stazione → macchina → componente) senza uscire dal form.

### Report (solo `expert`)

Link **Report** nella barra in alto.

- **Indicatori** (filtri per periodo, famiglia, stazione): consultazioni, quota per esito, quota "nessun dato", diagnosi più usate (indicate come soluzione) e diagnosi convalidate mai usate. Comprendono anche le ricerche già eliminate, tramite i contatori d'uso.
- **Ricerche da analizzare**: di default solo quelle **senza risposta sicura** ("nessun dato" o confidenza bassa), cioè i buchi della knowledge base. Togliendo la spunta compaiono tutte.
- **Crea diagnosi da questa ricerca**: apre il form con il sintomo scritto dall'operatore; al salvataggio (con la domanda di convalida) la ricerca viene conteggiata ed **eliminata** nella stessa operazione. **Scarta**: la conteggia e la elimina senza creare nulla.
- **Esporta in CSV** prima di eliminare (il CSV serve anche alla [calibrazione con i dati reali](#con-i-dati-reali-di-un-cliente)): delle ricerche eliminate restano solo i conteggi, senza i testi (utili per ricalibrare le soglie).

### Utenti, password e catalogo

- **Utenti** (solo `expert`): crea operatori ed esperti, **Reimposta password** (password dimenticata), **Disattiva** / **Riattiva**. Gli utenti non si eliminano: le loro ricerche e modifiche restano attribuite. Un utente disattivato perde l'accesso alla richiesta successiva, anche con la sessione aperta. Non si può disattivare il proprio account né l'ultimo esperto attivo.
- **Password** (link in alto, tutti): ognuno cambia la propria, reinserendo quella attuale.
- **Tentativi di accesso falliti**: nessun blocco. Dal 5° tentativo fallito con lo stesso username il messaggio di errore lo segnala, e al primo accesso riuscito compare un avviso, una sola volta. Il conteggio è in memoria: si azzera al riavvio del backend.
- **Catalogo** (solo `expert`): famiglie di prodotto e fasi. Non si elimina una famiglia o una fase in uso (fasi, diagnosi o ricerche registrate).

### Impianti (solo `expert`)

Link **Impianti** nella barra in alto.

- **Stabilimento e linea** sono impostati una volta sola (al primo avvio, oppure dalla schermata una tantum dei database creati prima) e non si cambiano dall'interfaccia. Correzione di emergenza solo per lo sviluppatore: variabili `PLANT_*` / `LINE_*` di `backend/.env` (vedi [Configurazione](#configurazione)).
- **Stazioni** (sotto la linea), **macchine** (sotto una stazione) e **componenti** (di una macchina, oppure generici: validi per più macchine). Una macchina non si crea senza stazione.
- Niente eliminazione: si **disattiva** (*Modifica* → togli la spunta *Attiva*). Un elemento disattivato non compare più nelle scelte, ma resta per lo storico, e il suo **codice non si può riusare**.
- **Filtro in chat**: scelta una macchina, una diagnosi collegata (tramite il componente) a **un'altra** macchina viene esclusa; quelle senza componente o con un componente generico restano. Finché nessuna diagnosi è collegata, il filtro non toglie nulla.

## Guida al CSV per l'esperto

### Procedura

1. Premi **Scarica modello** (righe di esempio con famiglie e fasi reali) oppure **Esporta dati attuali** per modificare quelli esistenti.
2. Apri il file con Excel e scrivi una riga per diagnosi. Cancella le righe di esempio.
3. Salva con *File → Salva con nome → CSV UTF-8*.
4. Carica il file e premi **Controlla file**: non viene salvato nulla, vedi quante righe verranno aggiunte, modificate o lasciate invariate, e gli errori riga per riga.
5. Se non ci sono errori, premi **Importa**.

### Colonne

| Colonna | Obbligatoria | Cosa scrivere |
|---|---|---|
| `id` | no | vuota = **nuova** diagnosi; un numero = **modifica** la diagnosi con quell'id (lo trovi nell'export). Un id inesistente è un errore |
| `family_name` | no | vuota = valida per **tutte le famiglie**; altrimenti il nome esatto di una famiglia (maiuscole e minuscole non contano) |
| `phase_number` | no | vuota = valida per **tutta la famiglia**; altrimenti il numero della fase (richiede `family_name`) |
| `phase_name` | no | solo informativa: l'export la riempie, l'import la **ignora** |
| `symptom_description` | sì | il sintomo come lo descriverebbe un operatore, massimo 500 caratteri |
| `affected_component` | sì | il componente, massimo 150 caratteri |
| `probable_cause` | sì | la causa probabile |
| `recommended_solution` | sì | la procedura da seguire |
| `validation_status` | no | `validated` = proposta subito in chat; `draft` o vuota = **in revisione**. Un file **senza** questa colonna carica tutte le righe (nuove e modificate) in revisione: un caricamento in blocco va controllato prima di arrivare agli operatori |
| `component_code` | no | codice di un componente della pagina Impianti (maiuscole e minuscole non contano): collega la diagnosi a quella macchina. Vuota = valida per tutte le macchine. Un codice inesistente o disattivato è un errore. Un file **senza** questa colonna (export precedenti) non cambia i collegamenti già fatti |

### Caricamento iniziale

Per il primo caricamento con gli esperti c'è un modello di intervista, un componente alla volta: [database/modello_intervista.md](database/modello_intervista.md). L'anteprima (**Controlla file**) segnala i **sintomi quasi uguali** a un altro del file o della knowledge base (per esempio "il nastro si ferma" / "il nastro si ferma spesso"): se sono lo stesso sintomo va usata la stessa dicitura esatta. Sono solo avvisi, non bloccano l'import.

### Regole

- Le diagnosi **assenti dal file restano invariate**: il CSV non cancella mai nulla.
- **Un solo errore blocca tutto il file**: non viene salvata nessuna riga.
- Stesso sintomo su più righe = **cause alternative**: usa sempre la stessa dicitura.
- **Virgole e punti e virgola nelle frasi**: l'export mette **ogni cella tra virgolette**, così una virgola dentro una frase non viene mai letta come separatore. Se apri il file con *Dati → Da testo/CSV* (Excel) o con la finestra di importazione di LibreOffice, scegli come separatore **solo il punto e virgola** e come delimitatore di testo il **doppio apice** (`"`). Se modifichi e salvi di nuovo da Excel, il file va bene anche senza virgolette: l'import le gestisce in entrambi i casi.
- Separatore `;` o `,`, codifica UTF-8 (accettato anche il CSV di Excel per Windows), massimo 2 MB e 5000 righe.
- Un testo che inizia con `=`, `+`, `-` o `@` viene esportato con un apostrofo davanti, così Excel non lo esegue come formula. In import l'apostrofo viene tolto.

### Esempio

```csv
id;family_name;phase_number;phase_name;symptom_description;affected_component;probable_cause;recommended_solution
;;;;La macchina non si avvia e il pulsante di marcia non risponde;Circuito di sicurezza;Catena di sicurezza aperta.;Controllare emergenze e ripari, poi resettare il modulo di sicurezza.
;Cella di saldatura robotizzata;;;La cella di saldatura non completa il ciclo ed entra in allarme;Nastro trasportatore pallet;Il nastro pallet è guasto e manda in allarme tutta la cella.;Ricercare il guasto nel nastro e nella sua logica.
;Cella di saldatura robotizzata;3;;L'arco di saldatura non si innesca;Generatore di saldatura;Cavo di massa scollegato.;Verificare il collegamento del cavo di massa.
26;Cella di saldatura robotizzata;;;La cella di saldatura non completa il ciclo ed entra in allarme;Motore nastro pallet;Motore del nastro pallet in protezione termica.;Verificare l'inverter del nastro pallet.
```

Le prime tre righe creano diagnosi con i tre ambiti (generica, famiglia, fase). L'ultima modifica la diagnosi 26.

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
| Knowledge base | condivisa da chi usa il server | **separata per ogni PC** (si trasferisce con il CSV) |

### Costruire l'installer

Va fatto su **Windows**: la guida con i comandi da copiare è in [packaging/windows/BUILD.md](packaging/windows/BUILD.md). In breve, sul PC Windows:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 -Version 2.0.0
```

### Primo avvio

1. Doppio clic sull'icona **Dedalo**.
2. Schermata *Benvenuto in Dedalo*: username e password del primo **esperto**, **stabilimento e linea** (codice e nome: non si cambiano più dall'interfaccia) e se caricare le diagnosi di esempio.
3. L'esperto crea stazioni e macchine dalla pagina **Impianti**: servono agli operatori per avviare la diagnosi.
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
sudo apt install ./dedalo-modello_1.0.0_all.deb ./dedalo_2.1.0_amd64.deb
```

L'icona **Dedalo** compare nel menu delle applicazioni. Il modello (circa 420 MB) è un pacchetto a parte perché cambia quasi mai: **un aggiornamento non lo include**.

### Uso

- **Avvio**: l'icona (o `dedalo` da terminale). Dedalo parte e apre il browser su un indirizzo locale (`http://127.0.0.1:<porta>`). Se lo riavvii mentre è già acceso, riapre quello già in funzione.
- **Chiusura**: chiudere la scheda **non** ferma Dedalo. Usa **Informazioni → Chiudi Dedalo**.
- **Dati**: `~/.local/share/dedalo` (database, configurazione in `dedalo.env`, log in `logs/`). **Installare, aggiornare o rimuovere il programma non li tocca mai.** Backup: con Dedalo chiuso, copia `dedalo.db`.

### Aggiornamento

Il fornitore invia **due file**: `dedalo_<versione>_amd64.deb` e `dedalo_<versione>_amd64.deb.sig` (la firma).

1. In Dedalo, **Informazioni → Aggiorna da file** (solo esperti): scegli i due file e premi **Installa l'aggiornamento**.
2. Dedalo controlla la **firma**: un file danneggiato, o non inviato dal fornitore, viene rifiutato senza installare nulla. Rifiuta anche una versione uguale o più vecchia di quella installata.
3. Il sistema chiede la **password di amministratore**. Se annulli, non succede nulla.
4. Dedalo si chiude e il pacchetto viene installato (circa un minuto). Riaprilo dall'icona: al primo avvio aggiorna da solo i dati, dopo aver fatto una **copia di sicurezza** del database (`dedalo.db.bak-<data>-<ora>`, nella cartella dei dati).

Da terminale, in alternativa: `sudo apt install ./dedalo_<nuova-versione>_amd64.deb` (senza il controllo della firma: usalo solo con file di cui ti fidi).

Se dopo un aggiornamento qualcosa non va, il database di prima è nella copia di sicurezza. **Non reinstallare una versione più vecchia sopra una più nuova**: Dedalo si rifiuta di avviarsi ("i dati sono stati aggiornati da una versione più recente") senza modificare i dati.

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
| `SAMPLE_DIAGNOSTICS_CSV` | vuota | CSV proposto come dati di esempio al primo avvio (vuota = opzione non disponibile) |
| `IMPORT_DUPLICATE_THRESHOLD` | `0.92` | somiglianza (0-1) da cui l'anteprima dell'import segnala due sintomi quasi uguali; solo avvisi, da calibrare sui testi reali |
| `LOGIN_WARN_THRESHOLD` | `5` | tentativi falliti con lo stesso username dopo i quali compare l'avviso (non blocca mai) |
| `LOG_USER_ID` | `true` | `false` = il registro delle consultazioni non salva chi ha fatto la ricerca (opzione privacy) |
| `PLANT_CODE`, `PLANT_NAME`, `LINE_CODE`, `LINE_NAME` | vuote | **solo sviluppatore, solo server**: correggono stabilimento e linea impostati all'installazione. All'avvio, se diversi dal database, aggiornano le righe esistenti (stesso id) e lo scrivono nel log. Non creano mai la linea. Ignorate dall'app desktop |
| `EMBEDDING_QUERY_PREFIX` / `EMBEDDING_DOCUMENT_PREFIX` | vuote | prefissi richiesti da alcuni modelli (es. e5: `query: ` / `passage: `) |
| `SEMANTIC_USE_FUZZY` | `true` | usa anche la somiglianza fuzzy (aiuta con i refusi) |
| `SEMANTIC_RECALL_THRESHOLD` | `0.50` | sotto questo punteggio un'ipotesi non viene mostrata |
| `SEMANTIC_MATCH_THRESHOLD` | `0.65` | da qui in su la risposta è "sicura"; tra le due soglie è "incerta" |
| `DISAMBIGUATION_SCORE_GAP` | `0.05` | due ipotesi più vicine di così provocano una domanda di scelta |
| `PROBABILITY_TEMPERATURE` | `0.03` | quanto la probabilità premia il punteggio migliore |
| `PROBABILITY_UNKNOWN_SCORE` | `0.60` | punteggio della quota "nessuna di queste ipotesi" |
| `MAX_CANDIDATES` | `5` | ipotesi mostrate al massimo |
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

Con `AI_PROVIDER=none` (default) la chat è **completamente deterministica e offline**. Con un provider attivo, a ogni turno il modello riceve le ipotesi già trovate nel database e la conversazione, e può soltanto:

- **fare una domanda** all'operatore (al massimo `MAX_LLM_QUESTIONS`);
- **restringere** le ipotesi a quelle compatibili con le risposte;
- **dichiarare** che nessuna ipotesi è compatibile.

Il backend valida ogni risposta: un id inventato, una domanda oltre il limite, un JSON malformato, un timeout o un errore fanno scattare la **risposta offline**, e l'interfaccia lo segnala. Ordine e probabilità delle ipotesi sono sempre calcolati dai punteggi, mai dal modello.

| `AI_PROVIDER` | Cosa fa | Note |
|---|---|---|
| `none` (default) | nessuna AI | nessun testo lascia la macchina, nessun costo |
| `api` | API compatibile OpenAI (`POST {AI_API_URL}/chat/completions`, JSON mode) | ⚠️ **a pagamento**, e la conversazione con cause e soluzioni candidate **esce dalla rete aziendale**: solo per la demo, mai con dati di produzione |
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

Documentazione interattiva su http://127.0.0.1:8000/docs. Tutti gli endpoint tranne il login richiedono `Authorization: Bearer <token>`.

| Metodo | Endpoint | Ruolo | Descrizione |
|---|---|---|---|
| POST | `/auth/login` | pubblico | login con form `username` e `password` |
| GET | `/auth/me` | tutti | utente corrente |
| GET | `/families` | tutti | famiglie di prodotto |
| GET | `/families/{family_id}/phases` | tutti | fasi di una famiglia |
| POST | `/diagnosis` | tutti | un turno della conversazione di diagnosi (con `conversation_id` viene registrato) |
| POST | `/diagnosis/sessions/{conversation_id}/outcome` | tutti | esito della conversazione (`open`, `resolved` + `resolved_diagnostic_id`, `not_resolved`, `escalated`, nota facoltativa); sovrascrive il precedente |
| GET | `/diagnosis/sessions?date_from=&date_to=&family_id=&station_asset_id=&machine_asset_id=&unanswered_only=` | expert | conversazioni registrate con i turni |
| GET | `/diagnosis/sessions/{conversation_id}` | expert | una conversazione con i turni |
| GET | `/diagnosis/sessions/export?date_from=&date_to=` | expert | conversazioni in CSV, una riga per turno (da usare prima di eliminarle) |
| DELETE | `/diagnosis/sessions/{conversation_id}` | expert | somma la conversazione ai contatori d'uso e la elimina |
| GET | `/diagnostics?family_id=&cycle_phase_id=&search=&validation_status=` | tutti | elenco delle diagnosi, filtri facoltativi (`draft` / `validated`) |
| GET | `/diagnostics/{diagnostic_id}` | tutti | dettaglio |
| POST | `/diagnostics/{diagnostic_id}/validate` | expert | convalida una bozza (la chat la propone da subito) |
| GET | `/diagnostics/{diagnostic_id}/history` | expert | storico delle modifiche, anche di una diagnosi eliminata |
| POST | `/diagnostics?source_conversation_id=` | expert | crea; con `source_conversation_id` elimina nella stessa transazione la conversazione registrata da cui nasce |
| PUT | `/diagnostics/{diagnostic_id}` | expert | sostituisce |
| DELETE | `/diagnostics/{diagnostic_id}` | expert | elimina |
| GET | `/diagnostics/export` | expert | tutte le diagnosi in CSV |
| GET | `/diagnostics/import-template` | expert | modello CSV con esempi |
| POST | `/diagnostics/import?dry_run=true` | expert | import CSV (`multipart/form-data`, campo `file`); `dry_run=false` scrive |
| GET | `/setup/status` | pubblico | `{"needs_setup": true}` se non esiste ancora nessun utente |
| POST | `/setup` | pubblico, **solo senza utenti** | crea il primo esperto, stabilimento e linea (`plant_code`, `plant_name`, `line_code`, `line_name`: tutti o nessuno) ed eventualmente carica le diagnosi di esempio |
| GET | `/reports/unanswered?date_from=&date_to=&family_id=&station_asset_id=&machine_asset_id=` | expert | ricerche ancora registrate finite in "nessun dato" o a confidenza bassa |
| GET | `/reports/usage?date_from=&date_to=&family_id=&station_asset_id=` | expert | indicatori d'uso (contatori + ricerche ancora registrate) |
| GET | `/installation` | tutti | stabilimento e linea: `{"configured": false, ...}` finché non sono impostati |
| POST | `/installation` | expert | imposta stabilimento e linea, una sola volta (409 se già impostati) |
| GET | `/assets` | tutti | stabilimento, linea, stazioni e macchine (anche disattivate) |
| POST | `/assets` | expert | crea una stazione (`parent_id` = linea) o una macchina (`parent_id` = stazione) |
| PUT | `/assets/{asset_id}` | expert | modifica o disattiva una stazione o macchina (409 per stabilimento e linea) |
| GET | `/components` | tutti | componenti (anche disattivati) |
| POST | `/components` | expert | crea un componente (`asset_id` = macchina, vuoto = generico) |
| PUT | `/components/{component_id}` | expert | modifica o disattiva un componente |
| GET | `/users` | expert | elenco utenti |
| POST | `/users` | expert | crea un utente (`operator` o `expert`) |
| PUT | `/users/{user_id}/password` | expert | reimposta la password di un utente |
| PUT | `/users/{user_id}/active` | expert | disattiva o riattiva (409 per sé stessi e per l'ultimo esperto attivo) |
| POST | `/auth/password` | tutti | cambia la propria password (`current_password`, `new_password`) |
| POST / PUT / DELETE | `/families`, `/families/{family_id}` | expert | crea, modifica, elimina una famiglia (409 se in uso) |
| POST / PUT / DELETE | `/families/{family_id}/phases`, `.../phases/{phase_id}` | expert | crea, modifica, elimina una fase (409 se in uso) |

Richiesta di diagnosi. Il server non conserva la conversazione: il client invia ogni volta tutti i messaggi e gli id esclusi dalle scelte.

```json
POST /diagnosis
{
  "family_id": 3,
  "cycle_phase_id": null,
  "station_asset_id": 4,
  "machine_asset_id": 8,
  "conversation_id": "3b241101-e2bb-4255-8caf-4136c566a962",
  "messages": [{ "role": "operator", "content": "la cella si pianta e va in allarme a metà ciclo" }],
  "excluded_diagnostic_ids": []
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
    { "diagnostic_id": 26, "affected_component": "Nastro trasportatore pallet", "scope": "family", "score": 0.732, "probability": 33, "cause": "...", "solution": "..." }
  ],
  "unknown_probability": 1,
  "follow_up": {
    "type": "choice",
    "question": "Quale di queste descrive meglio la situazione?",
    "options": [{ "label": "Nastro trasportatore pallet", "diagnostic_ids": [26] }]
  }
}
```

- `conversation_id` (UUID generato dal client a ogni nuova conversazione) è facoltativo: senza, la risposta è identica e non si registra nulla. Un errore nella scrittura del registro non fa mai fallire la diagnosi.
- `family_id`, `station_asset_id` e `machine_asset_id` sono **facoltativi**: senza famiglia si cercano solo le diagnosi generiche; senza macchina non c'è filtro per macchina (comportamento delle versioni precedenti). L'interfaccia invia sempre stazione e macchina. Una macchina che non appartiene alla stazione indicata dà 400.
- `status`: `hypotheses` oppure `no_match`. Chi usa l'API deve sempre decidere in base a questo campo.
- `confidence`: `high` o `low`. `mode`: `deterministic` o `llm`.
- Le `probability` delle ipotesi più `unknown_probability` sommano a 100.
- `follow_up.type`: `choice` (opzioni; scegliere un'opzione = aggiungere gli id delle altre a `excluded_diagnostic_ids`) oppure `question` (domanda del modello, da rimandare come messaggio `assistant` insieme alla risposta dell'operatore).

**Codici di stato:**

| Codice | Significato |
|---|---|
| `200` | ok, anche per `no_match` e per l'anteprima dell'import |
| `201` | risorsa creata |
| `400` | richiesta non valida: body malformato, fase senza famiglia o di un'altra famiglia, CSV con errori (il report è in `detail`) |
| `401` | token mancante, scaduto o non valido |
| `403` | ruolo insufficiente |
| `404` | risorsa, famiglia o fase non trovata |
| `409` | username già esistente, oppure primo avvio già completato |

## Test e calibrazione

### Backend

Ogni test che usa il database gira **due volte**: su MySQL (`dedalo_test`, svuotato e ricostruito con le migrazioni e i seed a ogni esecuzione; `dedalo` non viene mai toccato) e su SQLite (un file temporaneo). Nel nome del test compare `[mysql]` o `[sqlite]`. L'app di test usa un embedder finto, quindi la suite è veloce.

I 15 test marcati `model` caricano i modelli veri (PyTorch e ONNX insieme: picco misurato di circa 1,5 GB di RAM, durata circa 1 minuto). Lanciati mentre altri programmi occupavano gran parte della RAM, hanno bloccato il PC per memoria esaurita. Per questo, quando fanno parte dei test selezionati:

- all'avvio compare l'avviso *"i test che verranno eseguiti richiedono parecchia memoria…"*;
- pytest controlla la RAM disponibile e, se è **sotto i 2 GB**, si ferma **prima** di caricare i modelli, spiegando cosa fare.

Quelli su ONNX vengono saltati finché il modello non è esportato.

```bash
cd backend
.venv/bin/python -m pytest                                      # tutta la suite, con avviso e controllo della memoria (~1 min)
.venv/bin/python -m pytest -m "not model"                       # solo i test leggeri, senza modelli veri (~20 s)
.venv/bin/python -m pytest --cov=app --cov=desktop --cov-report=term-missing  # con copertura
```

Nessun test chiama servizi esterni: i provider AI sono testati con un trasporto HTTP simulato.

### Calibrazione del matching

`tests/fixtures/operator_queries.json` contiene 60 frasi scritte come un operatore, con l'esito atteso. Lo script misura il modello su quelle frasi:

```bash
cd backend
.venv/bin/python -m scripts.evaluate_matching                   # modello configurato
.venv/bin/python -m scripts.evaluate_matching --models intfloat/multilingual-e5-base --details
```

Stampa il confronto con il motore v1, la tabella soglia per soglia, la distribuzione nelle tre fasce, la calibrazione delle probabilità e i distacchi tra le prime ipotesi.

#### Con i dati reali di un cliente

Le soglie predefinite sono calibrate sulle 60 frasi di esempio. Con un cliente si ricalibrano sulle ricerche vere, quelle marcate **Risolto** con l'ipotesi giusta:

```bash
cd backend
# 1. fixture del cliente dalle ricerche ancora registrate e/o dai CSV esportati dalla pagina Report
.venv/bin/python -m scripts.export_calibration_fixture --from-log --from-csv dedalo_consultazioni.csv \
    --output ../calibrazione/cliente.json
# 2. valutazione sul database del cliente (quello con le sue diagnosi)
.venv/bin/python -m scripts.evaluate_matching --fixture ../calibrazione/cliente.json --database dedalo
```

- La fixture di esempio dei test non viene mai toccata (lo script rifiuta di sovrascriverla). La cartella `calibrazione/` è esclusa da Git: contiene le frasi degli operatori.
- Entrano solo le ricerche *Risolto* con la diagnosi indicata; gli altri esiti non dicono con certezza se la diagnosi giusta c'era.
- Quando ricalibrare: a ogni blocco consistente di nuove diagnosi, oppure ogni circa 200 nuove ricerche risolte. Aggiorna le soglie in `.env` (o `docker/.env`) e annota data e valori nel registro delle calibrazioni (vedi [DEPLOY.md](DEPLOY.md#10-registro-delle-calibrazioni)).

### Frontend

```bash
cd frontend
npm test            # test automatici (Vitest + React Testing Library), una sola esecuzione
npm run test:watch  # rilancia i test a ogni modifica, durante lo sviluppo
npm run lint
npm run build
```

- I test stanno accanto al file che provano (`ChatInput.jsx` → `ChatInput.test.jsx`) e girano in Node con **jsdom**, che simula il browser: non serve aprire nulla.
- **Nessun test chiama il backend**: `fetch` viene sostituito con risposte preparate (`vi.stubGlobal`), perché è il confine verso il server. L'indirizzo del backend nei test è finto (`http://backend.test`), così un mock dimenticato fallisce subito invece di raggiungere un server vero.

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
| `Unknown column` / `Table 'diagnostics' doesn't exist` | database non aggiornato: lancia `migrate.py` (vedi [Aggiornamento](#aggiornamento)); se è ancora v1 vedi [Da v1](#da-v1) |
| `table ... already exists` con `alembic upgrade head` | il database è stato creato prima delle migrazioni: usa `.venv/bin/python migrate.py`, che lo adotta |
| `Database not migrated: ... v1 tables` / `only part of the Dedalo v2 tables` | il database non è né vuoto né v2: `migrate.py` non lo modifica; vedi [Da v1](#da-v1) |
| `Cannot add or update a child row` caricando `seed.sql` | carica prima `seed_catalog.sql` (vedi [Backend](#2-backend)) |
| `ONNX model not found` | esporta il modello (vedi [Provare l'app desktop su Linux](#provare-lapp-desktop-su-linux)) oppure usa `EMBEDDING_BACKEND=sentence-transformers` |
| `AI_PROVIDER=... requires these variables in .env` | imposta le variabili indicate oppure `AI_PROVIDER=none` |
| Le risposte riportano "Assistente AI non disponibile" | provider irraggiungibile, lento (`AI_TIMEOUT_SECONDS`) o risposta non valida: il motivo è nel log del backend |
| `DB_TEST_NAME must differ from DB_NAME` nei test | protezione voluta |
| Warning `StarletteDeprecationWarning ... httpx2` nei test | viene da una libreria, per ora non serve fare nulla |
