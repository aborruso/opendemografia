# opendemografia — piano di lavoro

Piano completo e motivazioni: vedi `PRD.md`, `docs/api-reference.md`, `docs/research-brief.md`.

## Fase 0 — Impalcatura

- [x] `pyproject.toml`, layout `src/`, LICENSE, `.gitignore`
- [x] Fixture HTML/JSON salvate in `tests/fixtures/` (nessuna rete nei test)
- [x] `docs/research-brief.md` — consolida api-reference + scoperte della discovery
- [x] `LOG.md`

## Fase 1 — Il cuore: introspezione generica

- [x] `forms.py` — parser HTML → modello Table/Query/Param
- [x] `catalog.py` — scraping homepage (tavole `app/` + voci `tavole/?t=`), cache
- [x] comando `list`
- [x] comando `info <TAVOLA>`
- [x] test parser su tutte le fixture (radio group, hidden fisso, hid-cat≠hid-i, alberatura)

## Fase 2 — Esecuzione

- [x] `decode.py` — decodifiche sesso/età/mese + custom, guidate da `datatable.targets`
- [x] comando `get` — POST verbatim degli hidden, validazione parametri utente
- [x] output CSV / JSON / Parquet
- [x] ricostruzione automatica della catena territoriale (scoperta in corso d'opera)

## Fase 3 — File bulk

- [x] `files.py` — parsing dei link `/data/`
- [x] comandi `files` e `download` (anche per `tavole/?t=`)
- [x] suggerimento bulk in `get` quando la query è ampia

## Fase 4 — Territori

- [x] `territories.py` — cascata `RRPC.php`, `cat` letto dal form
- [x] cache per (anno, lingua, cat), risoluzione nome ↔ codice ISTAT

## Fase 5 — Superficie agente

- [x] `which`
- [x] `agent-context`
- [x] `skills/demografia-explorer/SKILL.md`

## Fase 6 — Shipcheck

- [x] test offline completi (36, verdi) e lint pulito
- [x] smoke test live ritmato su tutti i comandi
- [x] confronto incrociato `get` vs `download` sulla stessa riga
- [x] percorsi d'errore ed exit code (8 casi, tutti exit 2)
- [x] scorecard: ogni comando eseguito, `-o json` valido per ognuno

## Fase 7 — Documentazione

- [x] README con ricettario
- [x] `docs/sdmx-overlap.md` (si accumula per tavola)
- [x] `docs/future-ideas.md` (CDQ, srcdq.php)

## Review

**Cosa è stato costruito.** Una CLI di ~1.100 righe che replica i form di `demo.istat.it`
senza schema hard-coded per nessuna delle 123 query: `info` parsa la pagina della tavola —
che *è* lo schema — e `get` invia esattamente ciò che quel form dichiara, rifiutando il resto
con l'elenco dei parametri validi.

**Le due scoperte che hanno cambiato il piano rispetto al PRD.**

1. *L'area download.* Molte tavole pubblicano l'intero dataset come file statico: per `RCS`
   un CSV con tutti i comuni per tutte le cittadinanze. Il caso bulk si risolve con una
   richiesta invece di 7.900, il che non è una comodità ma la risposta corretta al vincolo di
   rate limiting che il PRD chiama non negoziabile. Da qui `files`, `download`, e l'avviso in
   `get`.
2. *La catena territoriale.* `RPCCerca.php` pretende tutti e quattro i livelli valorizzati e
   risponde «Errore non specificato» se ne manca uno — ma non ne verifica la coerenza. La CLI
   ricostruisce la catena da sola a partire dal solo codice comune, con valori veri e non
   segnaposto: se ISTAT iniziasse a validarla, una catena inventata darebbe risultati sbagliati
   in silenzio.

**Cosa resta aperto.**

- `CDQ` è escluso: endpoint proprio (`cdq.php`) e due autocomplete su `srcdq.php`, cioè
  l'unico pezzo che va scritto a mano. Documentato in `docs/future-ideas.md`.
- `docs/sdmx-overlap.md` ha una sola riga verificata (`RCS`). È voluto: la mappa si riempie
  per tavola man mano che ciascuna viene provata sul campo, non a tavolino.
- `l=en` è portato ovunque nel codice ma verificato solo sulle decodifiche.
- La prima chiamata con il solo `--comune` costa ~13 s perché scende l'albero territoriale;
  poi resta in cache per 7 giorni.
- Il repo non è ancora inizializzato con `git`, e nulla è stato pubblicato su PyPI.
