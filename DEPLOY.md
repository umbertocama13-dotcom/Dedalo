# Dedalo — Installazione server (on-premise)

Guida per installare Dedalo su un server della rete aziendale, condiviso da tutte le postazioni: MySQL, backend e un proxy **nginx** con HTTPS, avviati con **Docker Compose**. Per l'app desktop di un singolo PC vedi invece [packaging/windows/BUILD.md](packaging/windows/BUILD.md) (Windows) e [packaging/linux/BUILD.md](packaging/linux/BUILD.md) (Linux).

```
browser (postazioni della LAN) ──HTTPS──> nginx (proxy)  ──> backend (FastAPI) ──> MySQL
                                          serve l'interfaccia      /api/...          volume dei dati
```

Solo nginx è raggiungibile dalla rete (porte 80 e 443). Backend e database comunicano su una rete interna dei container e non sono pubblicati.

## 1. Requisiti del server

- Linux con **Docker Engine** e il plugin **Docker Compose** (`docker compose version`).
- **4 GB di RAM** almeno (il modello di embedding ne occupa 1-2 GB) e **10 GB di disco** liberi.
- **Internet una volta**: per costruire le immagini (pacchetti Python, Node, immagini base) e per scaricare il modello (~450 MB) al primo avvio. Poi Dedalo funziona offline. Su un server senza internet: costruisci le immagini altrove e copia anche il volume `model-cache` (vedi *Senza internet*).
- Un **nome o indirizzo** con cui le postazioni raggiungeranno il server (es. `dedalo.azienda.local` o `192.168.10.20`).

## 2. Installazione da zero

Dalla cartella del progetto copiata sul server:

```bash
cp docker/.env.example docker/.env
nano docker/.env        # sostituisci ogni change_me (vedi sotto)
```

- `MYSQL_ROOT_PASSWORD`, `MYSQL_PASSWORD`: password lunghe e diverse.
- `JWT_SECRET_KEY`: `python3 -c "import secrets; print(secrets.token_hex(32))"`.
- `JWT_EXPIRE_MINUTES`: durata della sessione; adeguala ai turni (480 = 8 ore). Dopo la scadenza si rientra con la password.
- `AI_PROVIDER`: in produzione **`none`** (default) oppure `local` (Ollama nella rete aziendale). **`api` invia conversazione, cause e soluzioni candidate fuori dalla rete aziendale**, a un servizio esterno a pagamento.
- `LOG_USER_ID`: `false` per non registrare chi fa le ricerche (vedi *Registro delle consultazioni*).

Certificato HTTPS (sezione 3), poi:

```bash
docker compose --env-file docker/.env up -d --build
docker compose --env-file docker/.env logs -f backend    # Ctrl+C per uscire dal log
```

Al primo avvio il backend crea le tabelle (`migrate.py`), scarica il modello e calcola gli embedding: qualche minuto. È pronto quando il log mostra `Uvicorn running on http://0.0.0.0:8000`.

Apri `https://<nome-del-server>/` da una postazione (con `HTTPS_PORT` diverso da 443: `https://<nome-del-server>:<porta>/`; il reindirizzamento automatico da HTTP vale solo con le porte standard 80/443): compare la schermata **Benvenuto in Dedalo**. Lì crei il primo **esperto** e imposti lo **stabilimento** (si corregge anche dopo, dalla pagina Anagrafica). I dati di esempio **non** sono disponibili sul server: la knowledge base parte vuota.

**Nessun utente demo**: in produzione non si carica `seed.sql`. Poi, dall'interfaccia:

1. pagina **Anagrafica**: linee, stazioni, componenti, modelli e varianti, a mano oppure con il CSV dell'anagrafica;
2. pagina **Knowledge base**: i problemi con cause e soluzioni, a mano oppure con il CSV dei problemi (che deve corrispondere all'anagrafica: caricala prima);
3. pagina **Utenti**: gli account degli operatori.

Guida ai due CSV nel [README](README.md#guida-ai-csv-per-lesperto).

## 3. Certificato HTTPS

nginx legge `docker/nginx/certs/dedalo.crt` e `docker/nginx/certs/dedalo.key` (cartella esclusa da Git).

- **Certificato del cliente** (consigliato): chiedi all'IT un certificato per il nome del server, emesso dalla CA interna. Copia certificato (con l'eventuale catena) e chiave con quei due nomi. Le postazioni che si fidano già della CA aziendale non mostrano avvisi.
- **Autofirmato** (prove, o nessuna CA interna):

  ```bash
  mkdir -p docker/nginx/certs
  openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
    -subj "/CN=dedalo.azienda.local" -addext "subjectAltName=DNS:dedalo.azienda.local,IP:192.168.10.20" \
    -keyout docker/nginx/certs/dedalo.key -out docker/nginx/certs/dedalo.crt
  ```

  Il browser mostra un avviso finché il certificato non viene installato come attendibile sulle postazioni.

Perché nginx e non Traefik o Caddy: funziona con un certificato fornito come file, anche senza internet e senza un dominio pubblico (Let's Encrypt, il punto forte degli altri due, richiede entrambi). Il prezzo è il rinnovo manuale del certificato: sostituisci i due file e lancia `docker compose --env-file docker/.env restart proxy`.

## 4. Aggiornare Dedalo

```bash
sh docker/backup.sh                                   # prima, sempre
git pull                                              # oppure copia la nuova versione
docker compose --env-file docker/.env up -d --build
```

All'avvio il backend esegue `migrate.py`: applica solo le migrazioni mancanti. **MySQL non annulla una modifica di schema riuscita a metà**: per questo il backup viene prima. Se `migrate.py` fallisce il backend non parte e il motivo è nel log (`docker compose ... logs backend`).

**Da 2.x a 3.0**: la migrazione `0009` **cancella la knowledge base 2.x** (famiglie, fasi, impianti, diagnosi e registro delle consultazioni), sostituita da anagrafica e problemi; restano utenti e stabilimento. Se quei dati servono, prima di aggiornare esportali in CSV dalla versione 2.x e tieni il backup. Le righe `PLANT_*` / `LINE_*` di `docker/.env` non servono più: se restano vengono ignorate.

Un database v2 creato prima delle migrazioni (vecchio `schema.sql`) viene riconosciuto e adottato automaticamente.

## 5. Backup e ripristino

```bash
sh docker/backup.sh                                     # crea backups/dedalo-<data>-<ora>.sql
sh docker/restore.sh backups/dedalo-<data>-<ora>.sql    # SOSTITUISCE il database attuale
```

- Il backup usa `mysqldump --single-transaction`: copia coerente senza fermare Dedalo.
- **Copia i backup fuori dal server** (NAS, backup aziendale): un backup sullo stesso disco non protegge da un guasto del disco.
- Pianificalo, per esempio ogni notte con `crontab -e`:

  ```
  30 2 * * * cd /percorso/dedalo && sh docker/backup.sh >> backups/backup.log 2>&1
  ```

- **Prova il ripristino** almeno una volta, su un'installazione di prova: un backup mai ripristinato non è un backup verificato.
- Il ripristino ferma il backend, sostituisce i dati e lo riavvia. All'avvio `migrate.py` porta un backup di una versione precedente allo schema attuale.

## 6. Registro delle consultazioni e privacy

Dedalo registra ogni conversazione della chat: testi scritti dagli operatori, problemi mostrati, esito (con causa e soluzione che hanno risolto) e, con `LOG_USER_ID=true`, **chi** ha fatto la ricerca. **I testi restano a tempo indeterminato**, finché un esperto non li elimina uno per uno dalla pagina dei report. Prima di metterlo in produzione, valutate con i vostri referenti (privacy, rappresentanze dei lavoratori) se registrare l'utente. Questa guida non è una consulenza legale.

## 7. Sicurezza: cosa sapere

- Dedalo è pensato per una **LAN di produzione**, non per essere esposto su internet. Il login **non blocca** gli account dopo i tentativi falliti: dal 5° mostra solo un avviso (`LOGIN_WARN_THRESHOLD`). Se un'installazione dovesse essere raggiungibile da fuori, questa scelta va rivista.
- Gli utenti non si eliminano: si **disattivano** (pagina Utenti). Un utente disattivato perde l'accesso alla richiesta successiva, anche con una sessione aperta.
- La password dimenticata la reimposta un esperto (pagina Utenti). Ogni utente cambia la propria dal link **Password** in alto.
- Stabilimento e codici delle linee si correggono dalla pagina **Anagrafica** (solo esperti). Le stazioni non si modificano: si disattivano.

## 8. Senza internet sul server

1. Su una macchina con internet: `docker compose --env-file docker/.env build`, poi `docker save` delle immagini `*-backend` e `*-proxy` e di `mysql:8.4` in un file `.tar`.
2. Avvia una volta Dedalo su quella macchina, così il modello finisce nel volume `model-cache`; esporta il volume (per esempio `docker run --rm -v <progetto>_model-cache:/m -v "$PWD":/out alpine tar czf /out/model-cache.tgz -C /m .`).
3. Sul server: `docker load` delle immagini, ricrea il volume dal `.tgz`, poi `docker compose --env-file docker/.env up -d` (senza `--build`).

## 9. Calibrazione sui dati reali

Le soglie del matching (`SEMANTIC_*`, `DISAMBIGUATION_SCORE_GAP`, `PROBABILITY_*`) sono calibrate sulle frasi di esempio. Con l'uso, si ricalibrano sulle ricerche vere del cliente: procedura nel [README](README.md#con-i-dati-reali-di-un-cliente). I nuovi valori vanno in `docker/.env` (aggiungendo le variabili, con i nomi di `backend/.env.example`), poi `docker compose --env-file docker/.env up -d`.

## 10. Registro delle calibrazioni

Ogni installazione tiene qui, nella propria copia, data e valori di ogni calibrazione, così si sa sempre su quali dati poggiano le soglie in uso.

| Data | Casi della fixture | `SEMANTIC_RECALL_THRESHOLD` | `SEMANTIC_MATCH_THRESHOLD` | `DISAMBIGUATION_SCORE_GAP` | `PROBABILITY_TEMPERATURE` | `PROBABILITY_UNKNOWN_SCORE` | Note |
|---|---|---|---|---|---|---|---|
| (installazione) | 60 di esempio | 0.50 | 0.65 | 0.05 | 0.03 | 0.60 | valori predefiniti |

## 11. Comandi utili

| Cosa | Comando |
|---|---|
| Stato dei servizi | `docker compose --env-file docker/.env ps` |
| Log del backend | `docker compose --env-file docker/.env logs -f backend` |
| Riavvio | `docker compose --env-file docker/.env restart` |
| Spegnimento (i dati restano nei volumi) | `docker compose --env-file docker/.env down` |
| ⚠️ Cancellare **tutti i dati** | `docker compose --env-file docker/.env down -v` |
