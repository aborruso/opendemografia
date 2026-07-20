# LOG

## 2026-07-20

- Discovery del portale `demo.istat.it` con `agent-browser`, verificata con `curl`.
  Scoperte non presenti nel PRD, tutte in `docs/research-brief.md`:
  - **area download per tavola** (`/data/*.zip`): per `RCS` un CSV con tutti i comuni ×
    tutte le cittadinanze. Il bulk si fa con una richiesta, non con 7.900;
  - `tavole/?t=` è solo un elenco di file, coperto dallo stesso parser;
  - titoli delle query dai `button#tab-N`; tre tipi di campo nei form; `hid-cat` ≠ `hid-i`;
  - `RPCCerca.php` pretende la catena territoriale completa ma non ne verifica la coerenza;
  - il JSON del portale contiene newline grezzi: serve `strict=False`.
- Implementata la v1: `list`, `info`, `get`, `files`, `download`, `territories`, `which`,
  `agent-context`, `cache-clear`. Nessuno schema hard-coded: `info` e `get` leggono la stessa
  pagina, che è lo schema.
- 36 test offline su fixture reali; lint pulito. Smoke test dal vivo ritmati su tutti i comandi.
- Confronto incrociato `get` contro `download` su Velletri 2025/Romania: 1195/1198/2393 su
  entrambe le strade, con schemi di colonne diversi come documentato.
- Skill `demografia-explorer` e documentazione (`research-brief`, `sdmx-overlap`, `future-ideas`).
- `CDQ` rinviato: endpoint e autocomplete propri, rompe il modello generico.
- Corretta doppia registrazione del comando `territories`, che compariva in `--help` anche
  come `territories-cmd`: deriva fra `--help` e `agent-context` proprio nel punto in cui
  questo progetto non se la può permettere.
- Avviso su `download` quando i file da prendere sono più di tre (senza filtri `RCS` sono 51,
  incluso l'archivio dell'intera serie da 95 MB).
- Aggiunta `docs/per-giornalisti-e-ricercatori.md`: guida senza gergo, costruita sulla domanda
  reale che ha originato lo strumento (origine prevalente degli stranieri a Velletri).
- Installata in locale con `uv tool install -e .`. Rifiniture emerse al primo avvio reale:
  `which` in modalità tabella stampava sette colonne illeggibili (ora è una lista, con la
  descrizione in evidenza perché è quella che dice se il dato esiste); aggiunto `--version`;
  aggiunto un avviso su stderr durante la ricostruzione della catena territoriale, che
  altrimenti sono ~15 s di silenzio al primo avvio (0,4 s dalla seconda volta).
