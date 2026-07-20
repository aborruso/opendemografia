# opendemografia

CLI per [demo.istat.it](https://demo.istat.it/) — *Demografia in cifre*, ISTAT — pensata per l'orchestrazione da parte di agenti AI.

Il portale è la fonte autorevole per la demografia italiana a dettaglio comunale: residenti per cittadinanza e paese di nascita dal 2002, bilanci mensili, nascite, decessi, matrimoni, unioni civili, permessi di soggiorno, ricostruzioni intercensuarie dal 1991, previsioni al 2080. Trentaquattro tavole, 123 query distinte. Tutto dietro un form HTML: nessuna API documentata, nessun endpoint CSV.

Questa CLI replica quei form. Ogni `<form>` diventa un comando invocabile con gli stessi parametri e gli stessi domini di valore; ogni click su *Cerca* diventa una chiamata riproducibile che restituisce dati invece di una pagina renderizzata.

```bash
uv tool install opendemografia
```

## Come funziona

Il portale è **auto-descrittivo**: la pagina di una tavola *è* lo schema delle sue query. Non esiste quindi alcuno schema hard-coded per nessuna delle 123 query — `info` parsa la pagina e riporta i parametri con i loro domini completi ed etichettati, e `get` invia esattamente quello che quel form dichiara.

```
list  →  info <TAVOLA>  →  territories  →  get
```

| Comando | Cosa fa |
|---|---|
| `list` | Le tavole del portale, con sezione tematica e tipo |
| `info <TAVOLA>` | Ogni query con parametri e domini di valore completi, letti dal vivo |
| `get <TAVOLA> --query N --<param> <valore>` | Esegue, decodifica, emette CSV / JSON / Parquet |
| `files <TAVOLA>` | I file bulk scaricabili della tavola |
| `download <TAVOLA>` | Li scarica e li estrae |
| `territories --year Y --cat C` | Cascata territoriale, nomi ↔ codici ISTAT |
| `which "<domanda>"` | Trova la tavola da una domanda in linguaggio naturale |
| `agent-context` | Schema JSON della CLI per l'auto-orientamento degli agenti |

## Ricettario

```bash
# quali tavole esistono, e dove sta la mortalità
opendemografia list
opendemografia which "quanti stranieri vivono in un comune"

# i parametri di una query, con i valori ammessi
opendemografia info RCS --query 0

# residenti per cittadinanza a Velletri nel 2025, in CSV
opendemografia -o csv get RCS --query 0 --comune 058111 --a 2025

# i comuni di una provincia, con i confini di quell'anno
opendemografia -o json territories --year 2025 --cat RCS --provincia 058
```

## Per il bulk non ciclare: scarica

Molte tavole pubblicano l'intero dataset come file già pronto. Per `RCS` è un CSV con **tutti i comuni per tutte le cittadinanze**: una richiesta invece di 7.900.

```bash
opendemografia files RCS --sizes
opendemografia download RCS --year 2025 --out ./dati
```

Non è solo comodità. Il portale sta sulla stessa infrastruttura ISTAT che blocca gli IP abusivi per uno o due giorni: un ciclo sui comuni è esattamente il traffico che fa scattare il blocco. La CLI ritma le richieste di suo (`OPENDEMOGRAFIA_DELAY`, default 1 s) e avvisa quando conviene il file.

**Attenzione: i due percorsi non danno lo stesso oggetto.** `get` restituisce JSON con chiavi italiane (`maschi`, `femmine`, `totale`) e valori decodificati dalla CLI; il file bulk è CSV separato da `;` con colonne diverse (`Anno;Codice Istat;Denominazione;…;Zona;Continente;…`) e valori già in chiaro. Stessi numeri, schemi diversi.

## Rapporti con gli altri strumenti

- **[`opensdmx`](https://pypi.org/project/opensdmx/)** — dove ISTAT pubblica la stessa serie via SDMX e questa funziona, è quello lo strumento giusto: è lo standard aperto e porta metadati propri. `opendemografia` esiste per ciò che SDMX non copre o non restituisce. Il caso di scuola è `RCS`: il dataflow municipale equivalente (`29_317_DF_DCIS_POPSTRCIT1_23`) risponde HTTP 500 con codici territorio validi, mentre demo.istat.it restituisce gli stessi numeri in ~0,2 s — e in più copre i cittadini italiani, il paese di nascita e la serie dal 2002. Vedi [`docs/vs-sdmx.md`](docs/vs-sdmx.md) e [`docs/sdmx-overlap.md`](docs/sdmx-overlap.md).
- **[`opensituas`](https://pypi.org/project/opensituas/)** — resta l'autorità sulle unità territoriali e sulle loro variazioni nel tempo. I codici qui sono codici ISTAT puri, quindi i risultati si uniscono direttamente al suo output e a `REF_AREA` SDMX.

## Documentazione

- [`docs/per-giornalisti-e-ricercatori.md`](docs/per-giornalisti-e-ricercatori.md) — **se non programmi, parti da qui**
- [`docs/api-reference.md`](docs/api-reference.md) — l'API non documentata, ricostruita
- [`docs/research-brief.md`](docs/research-brief.md) — cosa ha stabilito la discovery sul portale reale
- [`docs/vs-sdmx.md`](docs/vs-sdmx.md) — perché questo strumento esiste
- [`skills/demografia-explorer/`](skills/demografia-explorer/) — Agent Skill di accompagnamento

## Avvertenza

Il contratto di questa CLI è **inferito** da HTML e JavaScript del portale, senza alcuna garanzia pubblicata: ISTAT può cambiarlo senza preavviso. Quando una risposta smette di combaciare con le attese, la CLI fallisce con un messaggio diagnosticabile — mai in silenzio, mai presentando dati parziali come completi.

## Licenza

MIT. I dati sono di ISTAT, rilasciati secondo le [note legali](https://www.istat.it/it/note-legali) del produttore.
