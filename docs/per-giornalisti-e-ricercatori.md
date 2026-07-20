# opendemografia per giornalisti e ricercatori

Una guida senza gergo. Non serve saper programmare: si scrivono comandi in una finestra di terminale e si ottengono tabelle.

## Il problema, in concreto

Domanda vera, arrivata da una giornalista:

> «Il livello di dettaglio dei dati Istat sulla provenienza degli stranieri esiste per comune? Per vedere qual è l'origine prevalente degli stranieri a Velletri? Sono in treno e faccio fatica a navigare su demo Istat.»

Quei dati esistono. Stanno su [demo.istat.it](https://demo.istat.it/), il sito ISTAT *Demografia in cifre*, che è la fonte autorevole per la demografia italiana comune per comune. Ma per arrivarci bisogna aprire una pagina, scegliere l'anno da un menù, scegliere il paese, poi la ripartizione, aspettare che si popoli la regione, scegliere la regione, aspettare la provincia, scegliere la provincia, aspettare il comune, scegliere il comune, cliccare *Cerca*, e leggere una tabella sullo schermo. Da telefono, su un treno, è esattamente la fatica che descrive quel messaggio.

E per il secondo comune si ricomincia da capo. Per tutti i 7.900 comuni italiani, non se ne parla.

`opendemografia` fa la stessa cosa con un comando, e lo stesso comando si ripete su quanti comuni si vuole.

## Perché può servirti

**Rispondere in fretta a "esiste questo dato?"** Prima ancora di scaricare qualcosa, spesso la domanda è solo: *esiste, a che dettaglio, da quando?* Un comando risponde.

**Smettere di cliccare per ottenere una tabella.** Quello che ottieni è un file CSV che apri in Excel, in Fogli Google, o dai a un collega. Non uno screenshot di una pagina web.

**Fare confronti che dal sito sono impraticabili.** Tutti i comuni di una provincia, o tutti i comuni d'Italia, in un colpo solo. È la differenza fra un dato di colore su un comune e una classifica nazionale.

**Rifare lo stesso lavoro fra sei mesi.** Il comando che hai usato è la ricetta. Lo riesegui cambiando l'anno e hai l'aggiornamento, senza doverti ricordare quali menù avevi toccato. Per chi fa ricerca, è riproducibilità; per chi fa giornalismo, è poter rispondere "sì, rifaccio il conto col dato nuovo" in trenta secondi.

**Coprire quello che altrove non c'è.** Su questi dati la via "ufficiale" alternativa (SDMX) a livello comunale non funziona: restituisce un errore del server. E anche quando funziona copre meno — solo gli stranieri, solo la cittadinanza, niente paese di nascita, niente serie dal 2002.

## Installazione

Serve [uv](https://docs.astral.sh/uv/), un installatore per strumenti Python. Su macOS o Linux:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Poi:

```bash
uv tool install opendemografia
```

Fatto. Per verificare:

```bash
opendemografia --help
```

## Il primo comando: esiste questo dato?

```bash
opendemografia which "origine prevalente degli stranieri in un comune"
```

Risposta:

```
RCS — Popolazione residente per cittadinanza o paese di nascita
      Popolazione residente al 1° gennaio per sesso, comune e singola cittadinanza
      o paese di nascita dal 2002
```

Quella riga risponde a tutto: **sì**, esiste; **per comune**; **dal 2002**; e distingue la *cittadinanza* dal *paese di nascita*, che non sono la stessa cosa (chi è nato in Marocco e ha preso la cittadinanza italiana compare in modo diverso nelle due letture). `RCS` è il codice della tavola, quello che userai nei comandi successivi.

## La risposta su Velletri

Serve il codice ISTAT del comune. Se non lo sai, te lo trova la CLI — Velletri è in provincia di Roma, codice `058`:

```bash
opendemografia territories --year 2025 --cat RCS --provincia 058 --resolve Velletri
```

```
codice: 058111 — Velletri
```

Ora i dati, salvati in un CSV:

```bash
opendemografia -o csv get RCS --query 0 --comune 058111 --a 2025 --out velletri.csv
```

Apri `velletri.csv` e trovi, per ciascuna cittadinanza, maschi, femmine e totale. Le prime righe, ordinate per numerosità:

| cittadinanza | maschi | femmine | totale |
|---|---|---|---|
| Italia | 23.216 | 24.396 | 47.612 |
| Romania | 1.195 | 1.198 | **2.393** |
| Marocco | 212 | 169 | 381 |
| India | 234 | 126 | 360 |
| Albania | 165 | 147 | 312 |

**L'origine prevalente degli stranieri a Velletri è la Romania**, con 2.393 residenti, quasi sette volte la seconda. La domanda del treno è risolta.

Per la stessa cosa vista per **paese di nascita** invece che per cittadinanza, cambia solo il numero della query:

```bash
opendemografia -o csv get RCS --query 1 --comune 058111 --a 2025 --out velletri-nascita.csv
```

## Tutti i comuni d'Italia in una volta

Qui sta il salto. Non serve ripetere il comando 7.900 volte: ISTAT pubblica il dato completo come file unico, e la CLI te lo scarica.

```bash
opendemografia download RCS --year 2025 --match cittadinanza --out ./dati
```

Ottieni un CSV con **tutti i comuni italiani per tutte le cittadinanze**: circa 19 MB, comune per comune, con codice ISTAT, denominazione, paese, zona, continente, maschi, femmine, totale. È il file su cui costruire una classifica nazionale, una mappa, o un confronto fra territori.

Per vedere cos'altro è disponibile prima di scaricare:

```bash
opendemografia files RCS --sizes
```

> **Nota importante.** Il file scaricato e il risultato di `get` contengono gli stessi numeri ma sono organizzati diversamente: il file ha le colonne con l'iniziale maiuscola ed è separato da punto e virgola (`Anno;Codice Istat;Denominazione;…`), mentre `get` restituisce colonne minuscole separate da virgola. Se apri il file in Excel e i dati finiscono tutti in una colonna sola, è il separatore: importa scegliendo il punto e virgola.

**Perché scaricare invece di ripetere:** il sito ISTAT blocca per uno o due giorni gli indirizzi che fanno troppe richieste. Migliaia di interrogazioni di fila sono esattamente il comportamento che fa scattare il blocco. Il file già pronto ti dà lo stesso risultato con una richiesta sola. La CLI rallenta le richieste da sé e ti avvisa quando conviene il file.

## Cos'altro c'è

Non c'è solo la popolazione straniera. Trentaquattro tavole coprono nascite e fecondità, decessi e mortalità, matrimoni e unioni civili, bilanci demografici mensili, permessi di soggiorno, ricostruzioni della popolazione dal 1982, previsioni fino al 2080.

```bash
opendemografia list                          # tutto il catalogo
opendemografia list --section "Decessi"      # solo un tema
opendemografia which "quanti matrimoni civili"
```

Alcune voci sono **raccolte di file** invece che tavole interrogabili: indicatori demografici, trasferimenti di residenza fra comuni, serie mensili di nascite e decessi, separazioni e divorzi. Sono dati che nelle tavole interattive non ci sono affatto, e si prendono con `files` e `download`.

## Quando non sai come procedere

Ogni tavola ha una o più interrogazioni possibili, ognuna con i suoi parametri. Per vedere quali sono e quali valori accettano:

```bash
opendemografia info RCS
```

Ti mostra, per ogni interrogazione, i parametri con l'etichetta che usa il sito ("Anno", "Paese di cittadinanza") e i valori ammessi. Non devi indovinare: se sbagli un parametro, la CLI non restituisce una tabella vuota, ti dice cosa era valido.

Un dettaglio che fa risparmiare tempo: i nomi dei parametri **non sono uniformi** fra le tavole — in una si chiama `a`, in un'altra `anno`. È il sito a essere fatto così. Per questo `info` è il primo comando da eseguire su una tavola che non conosci.

## Se lavori con un assistente AI

La CLI è pensata anche per essere guidata da un modello: nel repository c'è una *skill* (`skills/demografia-explorer/`) che insegna a un assistente il percorso corretto — capire se il dato esiste, leggere lo schema, scegliere i filtri, scaricare. Se usi Claude Code o strumenti simili, puoi chiedere in italiano e lasciare che sia l'assistente a comporre i comandi.

## Onestà sui limiti

- I dati sono di **ISTAT**: questa è solo una porta d'accesso. Vanno citati come ISTAT, *Demografia in cifre*, con la data di consultazione.
- Il sito non pubblica un'interfaccia ufficiale per programmi: questa CLI si appoggia a come il sito funziona oggi. Se ISTAT lo cambia, qualcosa può smettere di funzionare — e in quel caso il comando ti dà un errore esplicito, non un risultato sbagliato in silenzio. Se succede, vale la pena segnalarlo.
- I confini dei comuni cambiano nel tempo (fusioni, passaggi di provincia). Gli elenchi che ottieni si riferiscono all'anno che hai chiesto. Se devi ricostruire serie storiche lunghe su territori che sono cambiati, lo strumento giusto per districarsi è [`opensituas`](https://pypi.org/project/opensituas/).
- La prima interrogazione su un comune impiega una decina di secondi, perché la CLI deve ricostruire l'albero territoriale; da lì in poi è immediata.

## Riepilogo dei comandi

| Vuoi… | Comando |
|---|---|
| sapere se un dato esiste | `opendemografia which "la tua domanda"` |
| vedere tutte le tavole | `opendemografia list` |
| capire come si interroga una tavola | `opendemografia info RCS` |
| il codice ISTAT di un comune | `opendemografia territories --year 2025 --cat RCS --provincia 058 --resolve Velletri` |
| una tabella per un comune | `opendemografia -o csv get RCS --query 0 --comune 058111 --a 2025 --out file.csv` |
| tutti i comuni d'Italia | `opendemografia download RCS --year 2025 --match cittadinanza --out ./dati` |
