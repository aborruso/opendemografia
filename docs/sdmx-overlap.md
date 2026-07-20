# Mappa tavola ↔ dataflow SDMX

Dove ISTAT serve bene la stessa serie via SDMX, lo strumento giusto è
[`opensdmx`](https://pypi.org/project/opensdmx/): è lo standard aperto, porta metadati
propri ed è indipendente dal fornitore. Questa tabella dice quando **non** serve
`opendemografia`.

Il criterio è la **recuperabilità, non l'esistenza**: un dataflow pubblicato che non
restituisce dati non è copertura.

La mappa si riempie per tavola, man mano che ciascuna viene implementata e **verificata sul
campo** — non è una mappatura fatta a tavolino, che sarebbe costosa in termini di rate limit
e per lo più inutile.

| Tavola | Dataflow SDMX equivalente | Esito verifica | Raccomandazione |
|---|---|---|---|
| `RCS` | `29_317_DF_DCIS_POPSTRCIT1_23` ("Tutti i comuni") | **HTTP 500** con `REF_AREA` validi (`058111`, `058091`), su tre tentativi. Il fratello provinciale `..._1` risponde 200 con 606 osservazioni sulla stessa query | **usa `opendemografia`**: SDMX non restituisce il dato a livello comunale, e comunque copre solo stranieri e solo cittadinanza — niente italiani, niente paese di nascita, niente serie dal 2002 |

Legenda della raccomandazione:

- **usa `opensdmx`** — SDMX serve la stessa cosa a pari o miglior dettaglio. Qui questa CLI è
  ridondante e va detto, non nascosto.
- **usa `opendemografia`** — non c'è equivalente SDMX, oppure c'è ma non restituisce dati alla
  granularità offerta qui.
- **dipende** — l'equivalente SDMX è più stretto (meno popolazioni, meno classificazioni, serie
  più corta): scegli in base a cosa ti serve.

Dettaglio metodologico e prove per `RCS` in [`vs-sdmx.md`](vs-sdmx.md).
