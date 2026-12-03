# Modello di intervista all'esperto (caricamento iniziale della knowledge base)

Da usare nelle sessioni con i manutentori esperti, **un problema alla volta**, nell'ordine in cui l'esperto ci ragiona: il problema, le sue cause, le soluzioni di ogni causa, dove può succedere. Ogni problema diventa una riga del CSV dei problemi (guida completa nel README, sezione *Guida ai CSV per l'esperto*). Il materiale che esiste già (8D, storico degli interventi, procedure) serve come traccia: le domande sotto lo trasformano nel formato giusto.

## Prima di cominciare

- **L'anagrafica deve esistere**: linee, stazioni, componenti, modelli e varianti, creati nella pagina **Anagrafica** o caricati con il CSV dell'anagrafica. Le colonne del CSV dei problemi devono corrispondere all'anagrafica, altrimenti il file viene rifiutato.
- Scarica il **modello CSV** dalla pagina **Knowledge base**: ha già una colonna per ogni linea, componente, modello e variante attivi.

## Domande, per ogni problema

1. **Cosa vede o sente l'operatore?** Scrivilo **con le sue parole**, come lo direbbe al telefono ("il robot appoggia il pezzo storto", non "errore di posizionamento asse 4"). → `descrizione problema`
2. **Quali possono essere le cause?** Una per volta, ognuna verificabile. Mettile **nell'ordine in cui l'esperto le controllerebbe**: finché non ci sono statistiche, è l'ordine che vede l'operatore. → `Causa 1`, `Causa 2`, …
3. **Per ogni causa, cosa si fa?** Una o più soluzioni, ognuna una frase con i passi da seguire e le verifiche da fare prima di sostituire pezzi. → `Soluzione 11`, `Soluzione 12`, … sotto la sua causa
4. **Su quali linee può succedere?** Se ovunque, nessuna. → colonne delle linee (`L01`, …)
5. **Solo su alcuni componenti di quelle linee?** Se riguarda tutta la linea, nessuno: varrà anche per i componenti aggiunti in futuro. → colonne `LINEA – STAZIONE – COMPONENTE` (con `1` anche sulla loro linea)
6. **Solo con alcuni modelli o varianti?** Se con tutti, nessuno. → colonne `Modello` (tutte le sue varianti) oppure `Modello – Variante`

## Esempio

| Problema | Causa | Soluzioni |
|---|---|---|
| Il robot non posiziona il pezzo correttamente | 1. Il pezzo non è stato preso correttamente | 11. Regolare la stazione precedente · 12. Serrare le chele · 13. Controllare i tubi dell'aria delle chele |
| | 2. Il centraggio è sbagliato | 21. Verificare che i centraggi siano del modello in lavorazione |
| | 3. Il robot ha perso i riferimenti dopo un urto | 31. Rifare la posizione del robot per quel modello · 32. Eseguire la presa riferimenti |

Dove succede: linee L01 e L02, solo sui robot di carico R10; tutti i modelli.

## Tabella da compilare

| Problema (parole dell'operatore) | Causa | Soluzioni della causa | Linee | Componenti | Modelli / varianti |
|---|---|---|---|---|---|
| | | | | | |
| | | | | | |

## Dopo la sessione

- Copia i problemi nel modello CSV (una riga per problema, ogni causa seguita dalle sue soluzioni), salva come *CSV UTF-8* e usa **Controlla file**.
- Se l'anteprima segnala una **descrizione molto simile** a un altro problema, decidi con l'esperto se è lo stesso: in quel caso aggiungi le cause a quello esistente invece di crearne un altro.
- I problemi caricati da CSV entrano **in revisione**: un esperto li rilegge e li convalida (filtro *Da validare*, pulsante *Valida*) prima che compaiano agli operatori.
