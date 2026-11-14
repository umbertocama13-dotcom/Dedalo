# Modello di intervista all'esperto (caricamento iniziale della knowledge base)

Da usare nelle sessioni con i manutentori esperti, **un componente alla volta**. Ogni riga della tabella diventa una riga del CSV di import (vedi la guida al CSV nella pagina Knowledge base). Il materiale che esiste già (8D, storico degli interventi, procedure) serve come traccia: le domande sotto lo trasformano nel formato giusto.

## Prima di cominciare

- **Stazione e macchina** del componente: devono esistere nella pagina **Impianti** (si possono creare durante il caricamento con *Crea qui*). Annota il **codice del componente** (colonna `component_code`).
- **Famiglia** (e fase) solo se il guasto riguarda davvero quel prodotto o quella fase. Se il problema blocca tutta la cella o la linea (per esempio il trasportatore pallet), lascia la famiglia vuota: la diagnosi varrà per tutti.

## Domande, per ogni guasto del componente

1. **Cosa vede o sente l'operatore?** Scrivilo **con le sue parole**, come lo direbbe al telefono ("la cella si pianta a metà ciclo", non "arresto per timeout del consenso"). → `symptom_description`
2. **Lo stesso sintomo può avere altre cause?** Se sì, una riga per causa, con il sintomo scritto **identico** (stessa dicitura, parola per parola): Dedalo le mostrerà come cause alternative. L'anteprima dell'import segnala i sintomi quasi uguali, così le differenze involontarie si vedono.
3. **Quale componente è coinvolto?** Il nome come lo conosce l'operatore. → `affected_component` (e `component_code`)
4. **Qual è la causa?** Una frase, verificabile. → `probable_cause`
5. **Cosa si fa per risolvere?** I passi, nell'ordine, con le verifiche da fare prima di sostituire pezzi. → `recommended_solution`
6. **Vale per tutti i prodotti e tutte le fasi?** → `family_name`, `phase_number` (vuoti = sempre)

## Tabella da compilare

| Sintomo (parole dell'operatore) | Componente | Codice componente | Causa | Soluzione | Famiglia | Fase |
|---|---|---|---|---|---|---|
| | | | | | | |
| | | | | | | |

## Dopo la sessione

- Copia la tabella in Excel con le colonne del modello CSV (**Scarica modello** nella pagina Knowledge base), salva come *CSV UTF-8* e usa **Controlla file**.
- Le righe caricate da CSV entrano **in revisione**: un esperto le rilegge e le convalida (filtro *Da validare*, pulsante *Valida*) prima che compaiano agli operatori.
