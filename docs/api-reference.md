# demo.istat.it — reverse-engineered API reference

Research notes on the undocumented JSON API behind [demo.istat.it](https://demo.istat.it/), ISTAT's demographic data portal ("Demografia in cifre"). Traffic captured with a headless browser and verified with plain `curl`.

Captured on 2026-07-20. App version string in the JS assets: `1.20230919`.

## Summary

`demo.istat.it` is **not** an SDMX system. It is a bespoke PHP application (2002–2023, `Copyright (C) 2002-2023 Istat`) exposing **34 interactive tables** through **123 distinct parameterised queries**, all served by a single endpoint that returns clean JSON records. There is no dataflow, no DSD, no codelist artefact, no content negotiation — but the system is fully machine-usable and, crucially, **self-describing**: every query's parameters and their complete value domains are declared inline in the HTML of the table's page.

No authentication, no cookies, no session, no CSRF token. A bare `curl` POST works.

## Endpoints

Base: `https://demo.istat.it/app/`

| Endpoint | Method | Returns | Purpose |
|---|---|---|---|
| `?i=<TABLE>&l=<lang>&a=<year>` | GET | HTML | Table page — **also the schema descriptor** (see below) |
| `RPCCerca.php` | POST | `application/json` | Data query. The only data endpoint |
| `RRPC.php` | POST | HTML fragment (`<option>` list) | Territorial cascade lookup |
| `cdq.php` | POST | JSON | Cross-table search by variable/place/period (`CDQ` table only) |
| `../config/datatables_<lang>.json` | GET | JSON | DataTables UI translations — not data |

There is **no CSV endpoint**. The "Esporta CSV" button uses the DataTables `csvHtml5` extension, which builds the file client-side from the already-rendered table. Any CLI must generate CSV itself from the JSON.

The `tavole/?t=<slug>` sub-site is a separate, simpler thing: static file downloads under `https://demo.istat.it/data/<slug>/<file>.xls`. It covers the tables absent from the `app/` catalogue (indicatori demografici, trasferimenti di residenza, separazioni e divorzi, serie mensili, …).

## The self-describing contract

The client-side code (`app/cerca.js`) is fully generic:

```js
$('[id^=form-]').submit(function (event) {
    var dati = $(this).serialize();
    var url  = $(this).attr("action");
    $.post(url, dati, function (data) { /* render */ });
});
```

It serialises whatever `<form id="form-N">` the user submitted and POSTs it. That means the wire contract is exactly the form's field set — and the form's `<select>` options are the complete, authoritative value domain for each parameter. **Parsing `?i=<TABLE>` gives you the full schema of every query on that table**, with human labels, without any separate metadata call. This is the single most important property for building a client.

Every form carries the same six hidden fields:

| Field | Meaning |
|---|---|
| `hid-i` | Table code (`RCS`, `POS`, …) |
| `hid-a` | Reference year (or range, e.g. `2011;2024`) |
| `hid-l` | Language: `it` \| `en` |
| `hid-cat` | Category / query family the table belongs to (`RCS`, `MAT`, `STD`, `FE2`, `D7B`, `ISM`, …) — *not* always equal to `hid-i` |
| `hid-dati` | `dati-form-<N>` — UI target id, echoed back |
| `hid-tavola` | `tavola-form-<N>` — UI target id, echoed back |

Tables with several query variants also send `query=<N>` to select the variant. `hid-dati` / `hid-tavola` are pure UI plumbing but must be sent — they are part of what the server-side dispatcher reads.

## `RPCCerca.php` — the data endpoint

### Request

```
POST https://demo.istat.it/app/RPCCerca.php
Content-Type: application/x-www-form-urlencoded
```

Verified example — foreign residents by citizenship, Velletri, 2025:

```bash
curl -s -X POST "https://demo.istat.it/app/RPCCerca.php" \
  --data "a=2025&cittadinanza=9999&ripartizione=3&regione=12&provincia=058&comune=058111&hid-i=RCS&hid-a=2025&hid-l=it&hid-cat=RCS&hid-dati=dati-form-0&hid-tavola=tavola-form-0"
```

→ `HTTP 200`, 18 KB JSON, 106 records. No headers required (`X-Requested-With` is not checked).

### Response schema

```json
{
  "Status": true,
  "Messaggio": null,
  "type": "json",
  "html": { "class": "w3-table w3-responsive w3-striped" },
  "caption": "Popolazione residente al 1° gennaio per sesso e singola cittadinanza \n<br>Comune: Velletri - Tutti i Paesi",
  "nota": "",
  "datatable": {
    "data":    [ { "anno": 2025, "denominazione": "Albania", "maschi": 165, "femmine": 147, "totale": 312 } ],
    "columns": [ { "data": "anno", "title": "Anno" }, { "data": "denominazione", "title": "Cittadinanza" } ],
    "targets": { "targets_num": [2,3,4], "targets_num_sex": [], "dx": [0,2,3,4] },
    "options": { "paging": false, "pageLength": 10 }
  }
}
```

| Field | Notes |
|---|---|
| `Status` | `true` on success |
| `type` | `json` (records in `datatable.data`), `html` (pre-rendered table in `html.table`), or `error` |
| `message` | Error text when `type === "error"` — the JS checks `data.type === 'error'`, not `Status` |
| `caption` | Human title of the result, contains raw HTML (`<br>`) |
| `nota` | Footnote, may be empty |
| `datatable.data` | **The payload**: a flat array of JSON objects, one per row. Directly convertible to CSV/Parquet |
| `datatable.columns` | Ordered `data` → `title` mapping. Note `data` may include keys absent from `columns` (e.g. `ordine`, `gerarchia`, `territorio`) — internal sort/hierarchy fields |
| `datatable.targets` | Rendering hints, but semantically useful: `targets_num_sex` and `targets_num_age` flag which columns hold **coded** values needing decoding |
| `targets_num_custom_decode` | Inline codelist for custom-coded columns |

### Client-side decodes to replicate

From `cerca.js`, values in `targets_num_sex` / `targets_num_age` columns arrive as codes and are decoded in the browser:

- sex: `1`=Maschi/Males, `2`=Femmine/Females, `9`=Totale/Total, also `M`/`F`/`T`
- age: `100`=100 e oltre / 100 and over, `999`=Totale/Total
- month: `targets_num_mese` columns hold `1..12`, decoded to month names

A CLI consuming the raw JSON must apply these itself, or it will emit undecoded codes where the web UI shows labels.

## `RRPC.php` — territorial cascade

Returns an **HTML `<option>` fragment**, not JSON. One level per call, each call taking exactly one territorial parameter plus the three context fields:

```bash
# level 1: ripartizione → regioni
curl -s -X POST https://demo.istat.it/app/RRPC.php --data "ripartizione=3&l=it&a=2025&cat=RCS"
# level 2: regione → province
curl -s -X POST https://demo.istat.it/app/RRPC.php --data "regione=12&l=it&a=2025&cat=RCS"
# level 3: provincia → comuni
curl -s -X POST https://demo.istat.it/app/RRPC.php --data "provincia=058&l=it&a=2025&cat=RCS"
```

Response (level 3, truncated):

```html
<option value="" selected>-</option><option value="058001">Affile</option>
<option value="058002">Agosta</option>
...
<option value="058111">Velletri</option>
```

Note `cat` here is the value of `hid-cat`, not `hid-i`. The cascade is year-dependent (`a`) — municipality lists reflect that year's administrative boundaries, which is exactly the ISTAT territorial-variation problem `opensituas` deals with.

Codes: ripartizione `IT`/`1`–`5` (some tables use a different set, e.g. `D7B` has 8 values), regione = 2-digit ISTAT, provincia = 3-digit ISTAT, comune = 6-digit ISTAT (province + 3). Territory codes are plain ISTAT codes, so they join cleanly with SDMX `CL_ITTER107` / `REF_AREA` and with `opensituas` output.

## Catalogue — 34 tables, 123 queries

The catalogue is **not exposed by any endpoint**: it must be scraped from the homepage `https://demo.istat.it/` (links matching `app/?i=<CODE>`). This is the one real gap in the system's machine-readability.

| Code | Title | Queries |
|---|---|---|
| `ACQ` | Acquisizioni di cittadinanza | 4 |
| `AIR` | Bilancio demografico della popolazione italiana residente all'estero | 1 |
| `CDQ` | Cerca per variabile, luogo e periodo | 1 |
| `D7B` | Bilancio demografico mensile | 2 |
| `FE1` | Fecondità | 11 |
| `FE3` | Nascite | 11 |
| `ISM` | Cancellati dall'anagrafe per decesso | 2 |
| `MA1` | Matrimoni e indicatori di nuzialità | 5 |
| `MA2` | Matrimoni e sposi - Caratteristiche socio-demografiche | 9 |
| `MA3` | Matrimoni – Cittadinanza | 7 |
| `MA4` | Matrimoni - Serie storiche | 4 |
| `NU1` | Indicatori di primonuzialità - Serie storiche | 3 |
| `P02` | Bilancio demografico | 2 |
| `P03` | Bilancio demografico popolazione straniera | 2 |
| `PFL` | Previsioni delle forze di lavoro | 2 |
| `POS` | Popolazione residente | 2 |
| `PPC` | Previsioni comunali della popolazione | 3 |
| `PPR` | Previsioni della popolazione | 3 |
| `PRF` | Previsioni delle famiglie | 3 |
| `PS1` | Permessi di soggiorno — nuovi rilasci | 6 |
| `PS2` | Permessi di soggiorno — stock al 1° gennaio | 5 |
| `R91` | Ricostruzione del bilancio 1991-2001 | 2 |
| `R92` | Ricostruzione intercensuaria della popolazione 1992-2001 | 2 |
| `RBD` | Ricostruzione bilancio 2001-2018 | 2 |
| `RCS` | Popolazione residente per cittadinanza o paese di nascita | 2 |
| `RIC` | Ricostruzione della popolazione 2002-2019 | 2 |
| `SSC` | Popolazione residente di 105 anni e più | 1 |
| `STR` | Popolazione straniera residente | 2 |
| `TVA` | Tavole attuariali | 1 |
| `TVM` | Tavole di mortalità | 1 |
| `UC1` | Unioni civili - Principali indicatori | 2 |
| `UC2` | Unioni civili — caratteristiche socio-demografiche | 8 |
| `UC3` | Unioni civili secondo la cittadinanza | 5 |
| `UC4` | Unioni civili - Serie storiche | 5 |

A machine-readable dump of all 123 query signatures (parameter names, kinds, and full value domains with labels) is produced by parsing the 34 table pages — see "Reproducing the catalogue" below.

### Parameter vocabulary

Across the 123 queries, the recurring parameters are:

`a` / `anno` / `anno_evento` / `annoda` / `annoa` (time), `ripartizione` / `regione` / `provincia` / `comune` / `province` / `territorio` (space — `territorio` is sometimes a `select` of aggregation level `RIP`/`REG`/`PRO`, sometimes a radio group `rip`/`reg`/`pro`/`procom`), `sesso`, `cittadinanza` / `nascita` / `paese`, `eta1` / `eta2` / `etada` / `etaa`, `coorteda` / `coortea`, `indicatore`, `tipodato` / `tipovalore`, `statocivile1` / `statocivile2`, `regime`, `rito`, `ordine`.

Naming is inconsistent across tables (`a` vs `anno`, `cittadinanza` vs `nascita`, `provincia` vs `province`), which is why per-table introspection is mandatory rather than a hard-coded parameter model.

### Two territorial UI patterns

1. **Cascade** (`RCS`, `D7B` form-0, `MA1`, `ISM`, …): `ripartizione` → `regione` → `provincia` → `comune`, populated via `RRPC.php`. Reaches municipality detail.
2. **Aggregation level** (`ACQ`, `FE1`, `FE3`, `PPR`, …): a single `territorio` select with values like `RIP` / `REG` / `PRO`, returning all territories at that level in one response. No municipality.

Only pattern 1 gives municipal granularity.

## Reproducing the catalogue

```bash
# 1. table codes
curl -s https://demo.istat.it/ | grep -oE 'app/\?i=[A-Z0-9]{3}' | sort -u

# 2. per-table schema: fetch the page and read its <form> elements
curl -s "https://demo.istat.it/app/?i=RCS&l=it" | grep -oE '<form[^>]*>'
```

Each `<select name="X">` inside a form is parameter `X`; its `<option value>` set is `X`'s domain, and the option text is the label (indented with `&nbsp;` to encode hierarchy in classification selects such as `cittadinanza`, which has 219 options across a country/area tree).

## Operational notes

- **Rate limiting**: same ISTAT infrastructure that IP-blocks SDMX abusers for 1–2 days. Space requests. Enumerating all ~7,900 municipalities × years through `RPCCerca.php` is exactly the pattern that gets an IP blocked.
- **Latency**: the Velletri query returned in well under a second — this legacy endpoint is dramatically faster than the ISTAT SDMX municipal endpoints.
- **Payload size**: a single municipality × all citizenships is ~18 KB / 106 rows. Whole-province and whole-region queries are correspondingly larger; there is no server-side paging (`"paging": false`).
- **Language**: `l=it` / `l=en` switches both labels and, for `RRPC.php`, territory names.
- **Stability risk**: everything here is inferred from HTML/JS, with no published contract. ISTAT can change it without notice. Any client must fail loudly, not silently.
- **Monitoring** (Dynatrace `ruxitagentjs`) is present on the site; requests are observed.

## Relationship with ISTAT SDMX

Partially overlapping, not disjoint. `RCS` (residents by citizenship, municipal detail) has an SDMX counterpart in `29_317_DF_DCIS_POPSTRCIT1_23` ("Stranieri residenti al 1° gennaio - Cittadinanza › Tutti i comuni", dims `FREQ`, `REF_AREA`, `DATA_TYPE`, `SEX`, `CITIZENSHIP`). Known coverage deltas in demo.istat.it's favour:

- `RCS` includes **Italian citizens** (the `Italia` row), while `POPSTRCIT` covers foreigners only.
- `RCS` also offers **country of birth** (`nascita` parameter, second query on the table); the SDMX flow is citizenship-only.
- `RCS` is documented as running **from 2002**.

See `docs/vs-sdmx.md` for the empirical comparison and the resulting tooling recommendation.
