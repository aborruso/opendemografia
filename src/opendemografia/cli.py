"""CLI opendemografia — i form di demo.istat.it come comandi invocabili.

Variabili d'ambiente:
  OPENDEMOGRAFIA_TIMEOUT     timeout richieste in secondi (default 60)
  OPENDEMOGRAFIA_DELAY       pausa minima fra richieste in secondi (default 1.0)
  OPENDEMOGRAFIA_CACHE_TTL   validità della cache in secondi (default 7 giorni)
  OPENDEMOGRAFIA_CACHE_DIR   cartella della cache (default ~/.cache/opendemografia)

Flag globale `-o table|json|csv`. In json/csv lo stdout è pulito, la diagnostica va su stderr.
Exit code: `0` ok, `2` errore o nessun match.
"""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import Optional

import typer

from . import base, catalog, files as files_mod, output, query as query_mod, territories, which as which_mod


class OutputFormat(str, Enum):
    table = "table"
    json = "json"
    csv = "csv"


_EPILOG = """\
**Per agenti:** usa `-o json` e fai il parsing con `jq`. Exit `2` = errore (messaggio su
stderr), `0` = ok. **Workflow:** `list` → `info <TAVOLA>` → (`territories`) → `get`.

**Per il bulk non ciclare su `get`:** molte tavole pubblicano l'intero dataset come file
unico — `files <TAVOLA>` per vederli, `download` per prenderli. Una richiesta invece di 7.900,
ed è anche l'unico modo di non farsi bloccare l'IP da ISTAT.

**Esempi:**

* `opendemografia -o json list | jq -r '.[] | select(.tipo=="app") | .codice'`

* `opendemografia info RCS --query 0`

* `opendemografia -o csv get RCS --query 0 --comune 058111 --a 2025`

* `opendemografia files RCS` · `opendemografia download RCS --year 2025 --out ./dati`

* `opendemografia territories --year 2025 --cat RCS --provincia 058`

* `opendemografia which "stranieri residenti in un comune"`
"""

app = typer.Typer(
    help="CLI per demo.istat.it (Demografia in cifre, ISTAT). Pensata per agenti AI.",
    epilog=_EPILOG,
    no_args_is_help=True,
    rich_markup_mode="markdown",
)


def _version(value: bool) -> None:
    if value:
        from . import __version__

        typer.echo(f"opendemografia {__version__}")
        raise typer.Exit()


@app.callback()
def main_callback(
    output_format: OutputFormat = typer.Option(OutputFormat.table, "--output", "-o", help="Formato di output."),
    version: bool = typer.Option(False, "--version", callback=_version, is_eager=True, help="Mostra la versione."),
) -> None:
    output.set_mode(output_format.value)


def _die(message: str) -> None:
    output.fail(message)
    raise typer.Exit(code=2)


@app.command("list")
def list_tables(
    lang: str = typer.Option("it", "--lang", "-l", help="Lingua: it | en."),
    section: Optional[str] = typer.Option(None, "--section", help="Filtra per sezione tematica."),
    kind: Optional[str] = typer.Option(None, "--kind", help="Filtra per tipo: app | file."),
    refresh: bool = typer.Option(False, "--refresh", help="Rilegge il catalogo dalla rete."),
) -> None:
    """Elenca le tavole del portale (interattive e a soli file)."""
    try:
        entries = catalog.load(lang=lang, refresh=refresh)
    except base.DemoError as exc:
        _die(str(exc))

    rows = [e.as_dict() for e in entries]
    if section:
        needle = section.lower()
        rows = [r for r in rows if needle in r["sezione"].lower()]
    if kind:
        rows = [r for r in rows if r["tipo"] == kind]
    if not rows:
        _die("Nessuna voce corrisponde ai filtri richiesti.")

    if output.get_mode() == "table":
        rows = [{k: r[k] for k in ("codice", "tipo", "titolo", "sezione")} for r in rows]
    output.emit(rows, title="Tavole di demo.istat.it")


@app.command()
def info(
    table: str = typer.Argument(..., help="Codice tavola, es. RCS."),
    query: Optional[int] = typer.Option(None, "--query", "-q", help="Mostra solo questa query."),
    lang: str = typer.Option("it", "--lang", "-l", help="Lingua: it | en."),
    year: Optional[str] = typer.Option(None, "--year", help="Anno di contesto della pagina."),
    values: bool = typer.Option(True, "--values/--no-values", help="Includi i domini di valore."),
    refresh: bool = typer.Option(False, "--refresh", help="Rilegge la pagina dalla rete."),
) -> None:
    """Parametri e domini di valore completi di ogni query di una tavola, letti dal vivo."""
    try:
        entry = catalog.find(table, lang=lang)
        if entry.kind == "file":
            output.warn(f"{entry.code} non ha query: è una raccolta di file. Usa `opendemografia files {entry.code}`.")
            data = files_mod.list_files(entry.code, kind="file", lang=lang, refresh=refresh)
            output.emit([f.as_dict() for f in data], title=entry.title)
            return
        if entry.note:
            _die(f"{entry.code}: {entry.note}")
        parsed = query_mod.load_table(entry.code, lang=lang, year=year, refresh=refresh)
    except base.DemoError as exc:
        _die(str(exc))

    payload = parsed.as_dict()
    payload["titolo"] = entry.title or payload["titolo"]
    if query is not None:
        selected = parsed.query(query)
        if selected is None:
            _die(f"La tavola {entry.code} non ha la query {query}. Disponibili: "
                 f"{', '.join(str(q.index) for q in parsed.queries)}.")
        payload["query"] = [selected.as_dict()]
    if not values:
        for item in payload["query"]:
            for param in item["parametri"]:
                param["valori"] = f"{len(param['valori'])} valori (usa --values)"

    if output.get_mode() == "table":
        _print_info(payload)
        return
    output.emit(payload)


def _print_info(payload: dict) -> None:
    output.console.print(f"[bold]{payload['tavola']}[/bold] — {payload['titolo']}")
    if payload.get("file"):
        output.console.print(f"[green]{len(payload['file'])} file scaricabili[/green] "
                             f"(`opendemografia files {payload['tavola']}`)")
    for item in payload["query"]:
        output.console.print(f"\n[bold cyan]--query {item['query']}[/bold cyan] {item['titolo']}")
        if item.get("descrizione"):
            output.console.print(f"  {item['descrizione']}")
        rows = []
        for param in item["parametri"]:
            domain = param.get("dominio")
            if domain:
                sample = domain
            elif isinstance(param["valori"], str):
                sample = param["valori"]
            else:
                head = ", ".join(f"{v['valore']}={v['etichetta']}" for v in param["valori"][:4])
                extra = f" … (+{len(param['valori']) - 4})" if len(param["valori"]) > 4 else ""
                sample = head + extra
            rows.append({
                "parametro": param["parametro"],
                "etichetta": param["etichetta"],
                "default": param["default"],
                "valori": sample,
            })
        output._emit_table(rows, None)


@app.command(
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def get(
    ctx: typer.Context,
    table: str = typer.Argument(..., help="Codice tavola, es. RCS."),
    query: int = typer.Option(0, "--query", "-q", help="Indice della query (vedi `info`)."),
    lang: str = typer.Option("it", "--lang", "-l", help="Lingua: it | en."),
    out: Optional[Path] = typer.Option(None, "--out", help="Salva su file invece che su stdout."),
    fmt: Optional[str] = typer.Option(None, "--format", help="Formato del file: csv | json | parquet."),
    refresh: bool = typer.Option(False, "--refresh", help="Rilegge lo schema dalla rete."),
) -> None:
    """Esegue una query. I parametri si passano come `--<nome> <valore>`, quelli che riporta `info`.

    Esempio: `opendemografia get RCS --query 0 --comune 058111 --a 2025`
    """
    try:
        values = _parse_extra(ctx.args)
    except ValueError as exc:
        _die(str(exc))

    try:
        entry = catalog.find(table, lang=lang)
        if entry.note:
            _die(f"{entry.code}: {entry.note}")
        if entry.kind == "file":
            _die(f"{entry.code} non ha query interrogabili: è una raccolta di file. "
                 f"Usa `opendemografia files {entry.code}`.")
        parsed = query_mod.load_table(entry.code, lang=lang, year=values.get("a") or values.get("anno"),
                                      refresh=refresh)
        selected = parsed.query(query)
        if selected is not None and query_mod.is_broad(selected, values) and parsed.files:
            output.warn(
                f"Query senza filtro territoriale: per l'intero territorio nazionale conviene il file "
                f"già pronto — `opendemografia download {entry.code}` — invece di ciclare su `get`."
            )
        result = query_mod.run(parsed, query, values, lang=lang)
    except base.DemoError as exc:
        _die(str(exc))

    rows = result["dati"]
    if out is not None:
        chosen = fmt or (out.suffix.lstrip(".") if out.suffix else "csv")
        try:
            output.write_file(rows, out, chosen)
        except RuntimeError as exc:
            _die(str(exc))
        output.warn(f"Scritte {len(rows)} righe in {out}.")
        return

    if result.get("nota"):
        output.warn(result["nota"])
    output.emit(result if output.get_mode() == "json" else rows, title=result["caption"], rows=rows)


def _parse_extra(args: list[str]) -> dict[str, str]:
    """Interpreta gli extra `--param valore` / `--param=valore`.

    I nomi dei parametri cambiano da query a query (`a` contro `anno`, `cittadinanza` contro
    `nascita`), quindi non possono essere flag dichiarati: si accetta ciò che `info` riporta
    e si rifiuta il resto con l'elenco dei validi.
    """
    values: dict[str, str] = {}
    index = 0
    while index < len(args):
        token = args[index]
        if not token.startswith("--"):
            raise ValueError(f"Argomento inatteso '{token}'. I parametri si passano come --nome valore.")
        if "=" in token:
            name, value = token[2:].split("=", 1)
            index += 1
        else:
            name = token[2:]
            if index + 1 >= len(args) or args[index + 1].startswith("--"):
                raise ValueError(f"Al parametro '--{name}' manca il valore.")
            value = args[index + 1]
            index += 2
        values[name] = value
    return values


@app.command()
def files(
    table: str = typer.Argument(..., help="Codice tavola o slug, es. RCS o indicatori."),
    year: Optional[str] = typer.Option(None, "--year", help="Filtra per anno."),
    match: Optional[str] = typer.Option(None, "--match", help="Filtra per testo nel nome del file."),
    sizes: bool = typer.Option(False, "--sizes", help="Interroga la dimensione di ogni file (una HEAD per file)."),
    lang: str = typer.Option("it", "--lang", "-l", help="Lingua: it | en."),
    refresh: bool = typer.Option(False, "--refresh", help="Rilegge la pagina dalla rete."),
) -> None:
    """Elenca i file scaricabili di una tavola: la via giusta per il bulk."""
    try:
        entry = catalog.find(table, lang=lang)
        found = files_mod.list_files(entry.code, kind=entry.kind, lang=lang, refresh=refresh)
    except base.DemoError as exc:
        _die(str(exc))

    found = files_mod.select(found, year=year, match=match)
    if not found:
        _die(f"{entry.code} non ha file scaricabili con questi filtri. "
             f"Usa `opendemografia get {entry.code}` per l'interrogazione interattiva.")

    rows = files_mod.with_sizes(found) if sizes else [f.as_dict() for f in found]
    output.emit(rows, title=f"{entry.code} — file scaricabili")


@app.command()
def download(
    table: str = typer.Argument(..., help="Codice tavola o slug."),
    year: Optional[str] = typer.Option(None, "--year", help="Filtra per anno."),
    match: Optional[str] = typer.Option(None, "--match", help="Filtra per testo nel nome del file."),
    out: Path = typer.Option(Path("."), "--out", help="Cartella di destinazione."),
    extract: bool = typer.Option(True, "--extract/--no-extract", help="Estrae gli zip scaricati."),
    lang: str = typer.Option("it", "--lang", "-l", help="Lingua: it | en."),
) -> None:
    """Scarica i file bulk di una tavola. Con filtri stretti: senza, si prende tutto."""
    try:
        entry = catalog.find(table, lang=lang)
        found = files_mod.select(files_mod.list_files(entry.code, kind=entry.kind, lang=lang), year=year, match=match)
        if not found:
            _die(f"Nessun file da scaricare per {entry.code} con questi filtri.")
        if len(found) > 3:
            # Senza filtri `download RCS` sono 51 file, fra cui l'archivio dell'intera serie
            # da 95 MB: per chi guida alla cieca è una sorpresa costosa.
            output.warn(
                f"{len(found)} file da scaricare (l'archivio dell'intera serie può pesare decine di MB). "
                f"Restringi con --year o --match; `opendemografia files {entry.code} --sizes` mostra le dimensioni."
            )
        written: list[dict] = []
        for item in found:
            for path in files_mod.download(item, out, extract=extract):
                written.append({"file": path.name, "byte": path.stat().st_size, "percorso": str(path)})
    except base.DemoError as exc:
        _die(str(exc))

    output.emit(written, title=f"{entry.code} — scaricati {len(written)} file")


@app.command("territories")
def territories_cmd(
    year: str = typer.Option(..., "--year", help="Anno: la cascata riflette i confini di quell'anno."),
    cat: str = typer.Option(..., "--cat", help="Valore di hid-cat della tavola (vedi `info`), non il codice tavola."),
    ripartizione: Optional[str] = typer.Option(None, "--ripartizione", help="Codice ripartizione → regioni."),
    regione: Optional[str] = typer.Option(None, "--regione", help="Codice regione → province."),
    provincia: Optional[str] = typer.Option(None, "--provincia", help="Codice provincia → comuni."),
    resolve: Optional[str] = typer.Option(None, "--resolve", help="Risolve una denominazione nel suo codice ISTAT."),
    lang: str = typer.Option("it", "--lang", "-l", help="Lingua: it | en."),
    refresh: bool = typer.Option(False, "--refresh", help="Rilegge la cascata dalla rete."),
) -> None:
    """Cammina la cascata territoriale e risolve denominazioni in codici ISTAT."""
    level, code = None, None
    for name, value in (("provincia", provincia), ("regione", regione), ("ripartizione", ripartizione)):
        if value:
            level, code = name, value
            break
    if level is None:
        _die("Serve un livello di partenza: --ripartizione, --regione o --provincia.")

    try:
        if resolve:
            output.emit(territories.resolve(resolve, level, code, year, cat, lang=lang))
            return
        rows = territories.children(level, code, year, cat, lang=lang, refresh=refresh)
    except base.DemoError as exc:
        _die(str(exc))

    if not rows:
        _die(f"Nessuna unità sotto {level}={code} per l'anno {year} con cat={cat}. "
             f"Verifica che `cat` sia il valore di hid-cat della tavola.")
    output.emit(rows, title=f"Unità territoriali sotto {level}={code} ({year})")


@app.command()
def which(
    question: str = typer.Argument(..., help="Domanda in linguaggio naturale."),
    limit: int = typer.Option(3, "--limit", help="Numero massimo di risultati."),
    lang: str = typer.Option("it", "--lang", "-l", help="Lingua: it | en."),
) -> None:
    """Trova la tavola giusta a partire da una domanda. Exit 2 se nessun match."""
    try:
        entries = catalog.load(lang=lang)
    except base.DemoError as exc:
        _die(str(exc))

    matches = which_mod.rank(question, entries, limit=limit)
    if not matches:
        _die(f"Nessuna tavola corrisponde a '{question}'. Prova `opendemografia list` per l'elenco completo.")

    if output.get_mode() == "table":
        # Sette colonne in una tabella diventano illeggibili, e qui la colonna che conta è la
        # descrizione: dice granularità e copertura temporale, cioè se il dato che cerchi esiste.
        for item in matches:
            output.console.print(f"\n[bold cyan]{item['codice']}[/bold cyan] — {item['titolo']}")
            if item["descrizione"]:
                output.console.print(f"  {item['descrizione']}")
            output.console.print(f"  [dim]{item['sezione']}[/dim]" if item["sezione"] else "")
            output.console.print(f"  → [green]{item['comando']}[/green]")
        return
    output.emit(matches, title=f"Corrispondenze per: {question}")


@app.command("agent-context")
def agent_context() -> None:
    """Schema JSON versionato della CLI, per l'auto-orientamento degli agenti."""
    import sys

    sys.stdout.write(json.dumps(_AGENT_CONTEXT, ensure_ascii=False, indent=2) + "\n")


@app.command("cache-clear")
def cache_clear() -> None:
    """Svuota la cache locale delle pagine e della cascata territoriale."""
    output.warn(f"Rimossi {base.clear_cache()} file da {base.CACHE_DIR}.")


_AGENT_CONTEXT = {
    "schema_version": "1",
    "cli": {
        "name": "opendemografia",
        "description": "I form di demo.istat.it (ISTAT, Demografia in cifre) come comandi invocabili.",
        "source": "https://demo.istat.it/",
        "workflow": ["list", "info <TAVOLA>", "territories", "get"],
    },
    "note": [
        "Lo schema non è hard-coded: `info` parsa la pagina della tavola, che È lo schema.",
        "I nomi dei parametri cambiano da query a query: usa quelli che riporta `info`.",
        "Per il bulk usa `files`/`download`, non un ciclo di `get`: una richiesta invece di 7.900.",
        "`get` restituisce valori decodificati da JSON; i file bulk sono CSV con colonne diverse: i due schemi non coincidono.",
        "Le richieste sono ritmate di default: ISTAT blocca gli IP abusivi per 1-2 giorni.",
    ],
    "commands": [
        {"name": "list", "short": "Elenca le tavole (tipo `app` interrogabile, tipo `file` a soli download).",
         "flags": ["--section", "--kind", "--lang", "--refresh"], "exit_codes": {"0": "ok", "2": "errore"}},
        {"name": "info", "short": "Parametri e domini di valore completi di ogni query, letti dal vivo.",
         "flags": ["--query", "--lang", "--year", "--no-values", "--refresh"], "exit_codes": {"0": "ok", "2": "tavola o query inesistente"}},
        {"name": "get", "short": "Esegue una query. Parametri liberi `--<nome> <valore>` secondo `info`.",
         "flags": ["--query", "--lang", "--out", "--format", "--refresh"], "exit_codes": {"0": "ok", "2": "parametro o valore non valido, errore del portale"}},
        {"name": "files", "short": "Elenca i file bulk di una tavola.",
         "flags": ["--year", "--match", "--sizes", "--lang", "--refresh"], "exit_codes": {"0": "ok", "2": "nessun file"}},
        {"name": "download", "short": "Scarica (ed estrae) i file bulk.",
         "flags": ["--year", "--match", "--out", "--no-extract", "--lang"], "exit_codes": {"0": "ok", "2": "nessun file o download fallito"}},
        {"name": "territories", "short": "Cascata territoriale RRPC.php e risoluzione nome → codice ISTAT.",
         "flags": ["--year", "--cat", "--ripartizione", "--regione", "--provincia", "--resolve", "--refresh"],
         "exit_codes": {"0": "ok", "2": "livello mancante, nome ambiguo o non trovato"}},
        {"name": "which", "short": "Trova la tavola da una domanda in linguaggio naturale.",
         "flags": ["--limit", "--lang"], "exit_codes": {"0": "almeno un match", "2": "nessun match"}},
        {"name": "agent-context", "short": "Emette questo JSON.", "flags": [], "exit_codes": {"0": "ok"}},
        {"name": "cache-clear", "short": "Svuota la cache locale.", "flags": [], "exit_codes": {"0": "ok"}},
    ],
    "global_flags": [{"name": "--output/-o", "values": ["table", "json", "csv"], "default": "table"}],
    "env": {
        "OPENDEMOGRAFIA_DELAY": "pausa minima fra richieste (default 1.0 s)",
        "OPENDEMOGRAFIA_CACHE_TTL": "validità della cache in secondi (default 7 giorni)",
        "OPENDEMOGRAFIA_CACHE_DIR": "cartella della cache",
        "OPENDEMOGRAFIA_TIMEOUT": "timeout richieste in secondi",
    },
}


def main() -> None:
    app()
