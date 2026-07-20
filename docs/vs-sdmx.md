# demo.istat.it vs ISTAT SDMX — overlap analysis and tooling recommendation

Companion to [`api-reference.md`](api-reference.md). Question: is the demographic data on `demo.istat.it` already available through ISTAT's SDMX endpoint, and if not, where should a client for it live — inside `opensdmx`, or as a standalone CLI?

Evidence collected 2026-07-20.

## The overlap is partial, not total

The starting assumption was that `demo.istat.it` exposes data absent from SDMX. That is **only partly true**. The flagship table `RCS` (residents by citizenship / country of birth, municipal detail) does have an SDMX counterpart:

- `29_317_DF_DCIS_POPSTRCIT1_23` — "Stranieri residenti al 1° gennaio - Cittadinanza › Tutti i comuni"
- dimensions: `FREQ`, `REF_AREA` (`CL_ITTER107`), `DATA_TYPE`, `SEX`, `CITIZENSHIP`
- `058111` (Velletri) is a valid `REF_AREA` code — confirmed via `opensdmx values`

So the correct statement is not "this data isn't in SDMX". It is: **the two systems overlap, and where they overlap, demo.istat.it wins on coverage and on practical retrievability.**

## Coverage deltas in favour of demo.istat.it

Verified directly against the RCS endpoint:

| Dimension | `demo.istat.it` RCS | SDMX `POPSTRCIT1_23` |
|---|---|---|
| Population covered | **All residents**, Italians included (Velletri 2025: `Italia` = 47,612) | Foreign citizens only |
| Classification | Citizenship **and country of birth** (`nascita` param — 118 rows returned for Velletri 2025) | Citizenship only |
| Time span | **From 2002** (2003 query returns 77 rows) | To be confirmed; the flow is published as an annual 1st-January series |
| Municipal granularity | Yes, via the `RRPC.php` cascade | Nominally yes — see below |

Beyond `RCS`, the portal carries 33 further tables and 123 distinct queries covering fertility, births, deaths, marriages, civil unions, residence permits, intercensal reconstructions (1991–2019) and population projections to 2080. Mapping each one against SDMX was deliberately **not** attempted — it is a rate-limit-heavy exercise with limited bearing on the decision.

## Practical retrievability

The decisive observation is not about coverage but about whether the SDMX route actually works.

```
opensdmx get 29_317_DF_DCIS_POPSTRCIT1_23 --provider istat --REF_AREA 058111 \
  --start-period 2025 --end-period 2025

HTTP 500
https://esploradati.istat.it/SDMXWS/rest/data/29_317_DF_DCIS_POPSTRCIT1_23/.058111...?startPeriod=2025&endPeriod=2025
```

- Reproduced on three attempts, across two different municipalities (`058111` Velletri, `058091` Roma).
- The `REF_AREA` codes were confirmed valid beforehand via `opensdmx values` on the same dataflow.
- Metadata calls against the same provider in the same session (`search`, `info`, `values`) all succeeded — so this is the `/rest/data/` endpoint for this flow, not a provider outage and not a malformed request path.
- **Control**: the sibling province-level flow of the same family, `29_317_DF_DCIS_POPSTRCIT1_1`, queried identically (`REF_AREA=ITE43`, same period), returned **200 with 606 observations**. The failure tracks the *municipal* flow, not the request shape, not the family, not the provider.

Whether the cause is an ISTAT server-side limitation on municipal-granularity flows or a query-formatting edge case, the outcome for a user is identical: **the data is not readily obtainable via SDMX.** The same figures come back from `demo.istat.it` in ~0.2 s, with no authentication and no client-side assembly.

For reference, the equivalent legacy call:

```
POST https://demo.istat.it/app/RPCCerca.php  →  200, 18 KB, 106 records, <1 s
```

## Recommendation: a standalone CLI, not an extension of opensdmx

### Why not inside `opensdmx`

`opensdmx`'s identity is the SDMX model: providers declared in `portals.json`, the discovery → constraints → data workflow, dataflows, DSDs, codelists, availableconstraint. `demo.istat.it` has none of these. Its schema lives in HTML `<form>` elements, its queries are dispatched by an opaque `query=N` index, its territorial cascade returns `<option>` fragments, and it has no concept of a dimension or a codelist artefact.

Adding it would mean either (a) a fake SDMX façade over a system with no matching semantics, or (b) a second, parallel code path inside a package whose whole value proposition is that every provider behaves the same way. Both violate the project's own multi-provider rule: every change must state which providers it touches, with quirks declared in `portals.json` rather than scattered as special cases.

### Why not inside `opensituas` either

`opensituas` covers SITUAS — territorial *units* and their administrative variations over time. `demo.istat.it` is demographic *data about* those units. Same "separate tool for a non-SDMX ISTAT source" logic, different domain. There is a real integration point (both speak plain ISTAT territory codes, and the demo cascade is year-dependent exactly as SITUAS variations are), but that is a reason for the two tools to interoperate, not to merge.

### What the new CLI would look like

Working name: **`opendemografia`** — after the portal's own title, *Demografia in cifre*, and in line with `opensdmx` / `opensituas` / `openrndt` / `openipa`. Deliberately not `demo-istat`: outside Italy "demo" reads as *demonstration*, which would make the package look like a toy example.

The precedent is `opensituas`: one ISTAT source that is not SDMX, one dedicated CLI. The same shape applies here.

Its design is unusually well determined by the discovery, because the portal is self-describing:

- `opendemografia list` — the 34 tables, scraped from the homepage (the only part requiring a scrape)
- `opendemografia info <TABLE>` — parse `?i=<TABLE>`, print each query with its parameters and full value domains, straight from the `<select>` options
- `opendemografia get <TABLE> --query N --<param> <value> ...` — POST to `RPCCerca.php`, apply the client-side sex/age/month decodes, emit CSV / Parquet / JSON
- `opendemografia territories --year <Y>` — walk the `RRPC.php` cascade, with caching
- built-in rate limiting, given that the source is the same ISTAT infrastructure that blocks abusive IPs for 1–2 days

Note that `info` needs no hard-coded schema for any of the 123 queries: the introspection is generic, which is what makes a small CLI viable here rather than a large per-table mapping effort.

The API reference in [`api-reference.md`](api-reference.md) is written to serve directly as the research input for a scaffolded generation of this CLI.

## What `opensdmx` should take from this

Nothing in the codebase. One thing in the documentation: the `sdmx-explorer` skill should mention that ISTAT municipal-granularity demographic flows may fail at the data endpoint, and that `demo.istat.it` is the working alternative for citizenship / country-of-birth data at municipal level from 2002.

This also strengthens the case already being made to ISTAT about SDMX endpoint quality (see the open issues on dataflow descriptions): a dataflow published as "Tutti i comuni" whose data endpoint returns HTTP 500 for valid territory codes is a concrete, reproducible finding worth reporting.
