# opendemografia — Product Requirements

## The problem

[demo.istat.it](https://demo.istat.it/) — ISTAT's *Demografia in cifre* — is the authoritative source for Italian demographic data at municipal granularity: residents by citizenship and country of birth from 2002, monthly population balances, births, deaths, marriages, civil unions, residence permits, intercensal reconstructions back to 1991, and population projections to 2080. Thirty-four tables, 123 distinct parameterised queries.

All of it is locked behind an HTML form. There is no documented API, no CSV endpoint, no bulk download for most tables. To get one number you pick values from four cascading dropdowns, click *Cerca*, and read a rendered table. To get the same number for a second municipality you do it again.

The data is not reachable any other way either. Where ISTAT's SDMX endpoint publishes an equivalent dataflow, the municipal-granularity one fails: `29_317_DF_DCIS_POPSTRCIT1_23` ("Tutti i comuni") returned HTTP 500 on repeated attempts with valid territory codes, while its province-level sibling returned 200 under an identical query. And even when SDMX works, it covers less: foreigners only, citizenship only, no country of birth. See [`docs/vs-sdmx.md`](docs/vs-sdmx.md).

## The objective

**Build a CLI that replicates the forms of demo.istat.it.**

That sentence is the whole scope, and it is meant literally. Every `<form>` on the portal becomes an invocable command with the same parameters and the same value domains; every *Cerca* click becomes a reproducible, scriptable call that returns data instead of a rendered page.

Success means a user — or an agent — can answer "what is the prevalent origin of foreign residents in Velletri?" in one command, and then run the same command over 7,900 municipalities without touching a browser.

Explicit non-goals:

- Not an SDMX client. `opensdmx` already exists and covers that. This tool exists precisely because `demo.istat.it` is *not* SDMX.
- Not a general ISTAT scraper. Scope is the `app/?i=<TABLE>` sub-system, plus the static-file sub-site `tavole/?t=<slug>` if it proves cheap.
- Not a data warehouse. No bulk mirroring of the portal, which would be both rude and a fast route to an IP block.

## Avoid duplicating what SDMX already delivers

The Italian statistical ecosystem does not need two tools returning the same figures. Where ISTAT's SDMX endpoint already serves a series well, `opensdmx` is the right way to get it: it is the open standard, it carries proper metadata, and it is provider-agnostic. This project should earn its place by covering what SDMX does not.

The test is **retrievability, not existence**. A dataflow that is published but does not return data is not coverage. `RCS` is the worked example: an equivalent SDMX dataflow exists (`29_317_DF_DCIS_POPSTRCIT1_23`), yet it returns HTTP 500 for valid municipal territory codes, while `demo.istat.it` returns the same figures in ~0.2 s — and additionally covers Italian citizens, country of birth, and the series from 2002, none of which the SDMX flow has. That is genuine added value, not duplication.

So, in priority order:

1. **First class** — data with no SDMX equivalent, or whose SDMX equivalent does not actually return data at the granularity offered here. Municipal detail is the recurring case.
2. **Worth covering** — data whose SDMX equivalent is narrower (fewer populations, fewer classifications, shorter series).
3. **Deprioritise** — data that SDMX serves cleanly at the same or better granularity. Cover it only if it comes free from the generic introspection, and say so in the docs rather than presenting it as a reason to use this tool.

Two practical implications:

- The mapping of the 34 tables against their SDMX counterparts is deliberately **not** done up front — it is rate-limit-expensive and would delay everything. It should accumulate per table, as each is implemented and actually tested, and be recorded somewhere durable (a table in the docs) so the priority order above stays evidence-based rather than assumed.
- Where a table *is* well served by SDMX, the documentation and the companion Agent Skill should **point the user at `opensdmx` instead**. A tool that tells you when not to use it is more trustworthy than one that does not, and an agent choosing between the two needs that signal to be explicit.

## Method: browser-led discovery is mandatory

The contract this CLI implements is undocumented and inferred. It was reconstructed by driving the real portal with **`agent-browser`** — opening pages, exercising the cascading selects, submitting queries, and reading the captured network traffic — then verifying every finding with plain `curl` outside the browser. The results are in [`docs/api-reference.md`](docs/api-reference.md).

**This method is a requirement of the project, not a one-off.** Any time a table behaves unexpectedly, a parameter is unclear, a response shape is unfamiliar, or ISTAT changes something, the answer comes from watching the real application, not from guessing:

1. `agent-browser open "https://demo.istat.it/app/?i=<TABLE>"` and snapshot the interactive elements.
2. Drive the actual widgets — select a *ripartizione*, watch the *regione* dropdown repopulate, submit the form.
3. `agent-browser network requests` / `network request <id>` to read the exact POST body and the exact response body.
4. Reproduce with `curl`. If it does not work outside the browser, the understanding is wrong.
5. Only then write code.

What this method already established, and what each rule implies for the build:

- **The portal is self-describing.** `cerca.js` serialises whichever `<form id="form-N">` was submitted and POSTs it verbatim. The wire contract therefore *is* the HTML form, and the `<option>` sets of its `<select>` elements are the complete, authoritative value domains — with labels. Consequence: introspection is generic. There must be **no hard-coded schema for any of the 123 queries.** A per-table mapping effort would be large, brittle, and unnecessary.
- **One data endpoint**: `POST /app/RPCCerca.php`, returning JSON with a flat record array under `datatable.data`. No auth, no cookies, no CSRF token — verified with bare `curl`.
- **The territorial cascade** (`POST /app/RRPC.php`) returns HTML `<option>` fragments, not JSON, one level per call, and is year-dependent.
- **There is no CSV endpoint.** The portal's export button is a client-side DataTables feature. The CLI must produce CSV itself.
- **The catalogue is not exposed.** The list of tables must be scraped from the homepage. This is the single hard-coded-ish part of the design and should be isolated behind one function.
- **Some values arrive coded.** Sex, age and month columns are decoded in the browser by `cerca.js`. A client reading raw JSON must apply the same decodes or it will emit codes where the site shows labels.

## Design: built for agent orchestration

The design reference is **`opensdmx`**, whose stated philosophy applies here unchanged:

> opensdmx is designed first and foremost as a CLI tool for LLM orchestration. The primary "user" is an AI agent that reads stdout and composes commands step by step — not a Python developer importing objects.

Concretely, adopted from `opensdmx`:

- **Output is plain text or structured data (CSV, JSON, Parquet), never Python objects.** An agent reads stdout.
- **Direct `print` where the caller is an agent** — not a return value the agent never sees.
- **No rich object model.** No form abstraction hierarchy, no query DSL. The portal's own vocabulary is the model.
- **Self-contained, readable errors.** No stack traces, no internal paths. If a query fails, the message must tell the agent what to do differently — which parameter was wrong, what values were valid.
- **Agent-friendly exit codes.** `opensdmx which` exits 2 when no confident match is found; the same discipline applies here — an agent must be able to branch on the exit code, not parse prose.
- **A companion Agent Skill**, in the repo, in the shape of `sdmx-explorer`: a guided workflow that walks discovery → introspection → filter choice → retrieval, so a model driving the CLI makes informed choices instead of guessing parameters.

The workflow the CLI must support, mirroring `opensdmx`'s discover → constraints → data:

```
list  →  info <TABLE>  →  territories  →  get
```

| Command | Purpose |
|---|---|
| `list` | The 34 tables with titles and query counts. Scraped catalogue, cached. |
| `info <TABLE>` | Every query on that table with its parameters and **complete value domains with labels** — parsed live from the page, not from a bundled schema. This is what lets an agent choose valid filters without guessing. |
| `get <TABLE> --query N --<param> <value>` | Execute. Decode coded columns. Emit CSV / JSON / Parquet. |
| `territories --year <Y>` | Walk the `RRPC.php` cascade; resolve names to ISTAT codes. Cached, year-aware. |
| `which` | Resolve a natural-language capability to a command, `opensdmx`-style. |

Because the portal's parameter naming is inconsistent across tables (`a` vs `anno`, `cittadinanza` vs `nascita`, `provincia` vs `province`), `get` must accept whatever `info` reported for that specific query, and reject unknown parameters with a message listing the valid ones. Introspection and execution must read the same source of truth, or they will drift.

## Constraints

- **Rate limiting is not optional.** This is the same ISTAT infrastructure that blocks abusive IPs for one to two days. The CLI must throttle by default, and a bulk loop over municipalities must be paced, not parallelised. A blocked IP costs the user days, not seconds.
- **The contract can change without notice.** Everything here is inferred from HTML and JavaScript, with no published guarantee. The client must fail loudly with a diagnosable message when a response stops matching expectations — never silently, never with partial data presented as complete.
- **Two languages.** `l=it` / `l=en` switch both labels and territory names. Worth carrying through rather than hard-coding Italian.
- **Territory codes are plain ISTAT codes**, so results join cleanly with `opensituas` output and with SDMX `REF_AREA`. Interoperate; do not duplicate. `opensituas` remains the authority on territorial units and their variations over time.

## Open questions

- Cache strategy: table pages are the schema, so how long is a cached page trustworthy? Year-scoped, or TTL?
- Where should the table ↔ SDMX-dataflow overlap map live, and should the CLI surface it at runtime (e.g. `info` warning "this is also available via `opensdmx get <flow>`") or only in the docs?
- Is the `tavole/?t=<slug>` static-file sub-site worth covering, or out of scope for v1?
- `CDQ` ("Cerca per variabile, luogo e periodo") posts to a different endpoint (`cdq.php`) and is a cross-table search rather than a table. Model it as a command, or skip it initially?
- How much of `opensdmx`'s caching and rate-limiting machinery is worth reusing as code versus reimplementing small — given that a shared dependency couples two otherwise independent tools?
- Distribution name is settled (`opendemografia`, free on PyPI); Python package name and CLI entry point still to confirm.
