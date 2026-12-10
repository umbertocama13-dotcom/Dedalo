# Dedalo per Linux — costruire il pacchetto e inviare aggiornamenti

Guida per il **fornitore** (chi costruisce Dedalo). Il cliente trova le istruzioni di installazione e aggiornamento nel [README](../../README.md#app-desktop-per-linux).

Si ottengono due pacchetti `.deb` per Ubuntu 24.04+, Linux Mint 22+ e Debian recenti:

| Pacchetto | Contenuto | Peso | Quando si invia |
|---|---|---|---|
| `dedalo_<versione>_amd64.deb` | il programma | decine di MB | **a ogni aggiornamento** |
| `dedalo-modello_1.0.0_all.deb` | il modello di embedding | ~420 MB | alla **prima installazione**, e solo se il modello cambia |

## 1. Requisiti (una volta)

Su una macchina **Debian-family** (si costruisce per la stessa distribuzione e versione dei clienti: il programma dipende dalla libreria C della macchina di build, quindi un pacchetto costruito su Ubuntu 24.04 non parte su Ubuntu 22.04).

```bash
sudo apt install python3.12 python3.12-venv nodejs npm dpkg-dev
```

(`nodejs` deve essere `^20.19` o `>=22.12`, come per lo sviluppo: vedi il README.)

## 2. La chiave di firma (una volta sola)

Gli aggiornamenti sono **firmati**: il programma installato accetta solo pacchetti firmati con la tua chiave privata. Così nessuno può far installare ai tuoi clienti, con i permessi di amministratore, un file diverso dal tuo.

```bash
cd ~/Desktop/Archivio/000_Programmazione/dedalo
PYTHONPATH=backend backend/.venv/bin/python packaging/linux/update_keys.py keygen
```

- La chiave **privata** va in `~/.config/dedalo-signing/update_private.key` (il comando rifiuta di scriverla dentro il repository). **Fanne una copia sicura e non condividerla**: chi la ha può inviare "aggiornamenti" ai tuoi clienti.
- La chiave **pubblica** va in `packaging/linux/update_public_key.txt`: si **committa**, ed è inclusa nel programma.
- ⚠️ **Se perdi la chiave privata**, nessuna copia già installata accetta più i tuoi aggiornamenti: dovresti reinstallare a mano dai clienti con una nuova chiave. Per questo la copia di sicurezza.

## 3. Costruire

```bash
bash packaging/linux/build.sh                    # versione = backend/app/version.py
bash packaging/linux/build.sh --skip-model-export  # se il modello è già in backend/models
```

Passi: modello ONNX → ambiente di esecuzione → frontend in modalità desktop → icona → PyInstaller → i due `.deb` in `packaging/linux/output/`. Il primo giro scarica molte dipendenze (e, senza modello esportato, circa 1 GB di PyTorch, usato solo per l'esportazione).

## 4. Pubblicare un aggiornamento

1. Alza la versione in `backend/app/version.py` (es. `1.0.0` → `1.0.1`). Deve essere **maggiore** della precedente: la stessa versione viene rifiutata, una più vecchia si installa solo dopo la conferma del cliente (ritorno a una versione precedente, registrato in `/var/lib/dedalo/update-history.log`).
2. Costruisci (`build.sh`).
3. **Firma** il pacchetto del programma:

   ```bash
   PYTHONPATH=backend backend/.venv/bin/python packaging/linux/update_keys.py sign packaging/linux/output/dedalo_1.0.1_amd64.deb
   ```

   Crea `dedalo_1.0.1_amd64.deb.sig` accanto al pacchetto e controlla subito che la firma sia valida con la chiave pubblica inclusa.
4. Invia al cliente **i due file**: il `.deb` e il `.deb.sig` (mail, chiavetta, cartella di rete). Il modello **non** serve.

Il cliente li sceglie in **Informazioni → Aggiorna da file** (vedi il README). I suoi dati non vengono toccati; al riavvio Dedalo li migra da solo, dopo una copia di sicurezza del database.

### Se lo schema dei dati cambia

Le migrazioni (`backend/migrations/versions/`) girano da sole al primo avvio dopo l'aggiornamento. Una migrazione non si annulla: se il cliente reinstalla una versione **più vecchia**, Dedalo si rifiuta di avviarsi con il messaggio "i dati sono stati aggiornati da una versione più recente" **senza modificare nulla**. Per questo l'aggiornamento da file chiede una conferma esplicita prima di installare una versione più vecchia.

## 5. Prima installazione dal cliente

```bash
sudo apt install ./dedalo-modello_1.0.0_all.deb ./dedalo_1.0.0_amd64.deb
```

(i due file nella stessa cartella). `apt` installa anche le dipendenze mancanti. L'icona **Dedalo** compare nel menu delle applicazioni.

## 6. Come si prova il pacchetto senza installarlo sul proprio PC

Si installa in un container Ubuntu 24.04 (serve Docker): nulla cambia sul computer.

```bash
docker run --rm -it -v "$PWD/packaging/linux/output:/pkg:ro" ubuntu:24.04 bash
# nel container:
apt-get update && apt-get install -y /pkg/dedalo-modello_*.deb /pkg/dedalo_*.deb
DEDALO_DATA_DIR=/tmp/prova dedalo        # stampa l'indirizzo; da un'altra shell: curl <indirizzo>about
```

La prova dell'aggiornamento (firma valida, firma sbagliata, versione vecchia, installazione come root, avanzamento mostrato dal pannello) è nei test di `backend/tests/test_updater.py` e nella sezione *Aggiornamento da file* di `workflow_sviluppo.md`.

## 7. Cosa NON è verificabile qui

- La finestra di richiesta password (`pkexec`/polkit) e il riavvio dopo l'aggiornamento richiedono un desktop vero: provali una volta su un PC Linux con interfaccia grafica prima di consegnare.
