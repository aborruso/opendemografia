"""Formattazione dell'output: table (Rich), json, csv, parquet.

Il lettore primario è un agente che legge stdout, non una persona: in `json`/`csv` lo
stdout resta pulito e ogni messaggio diagnostico va su stderr, così una pipe con `jq` non
si sporca mai.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table as RichTable

console = Console()
err_console = Console(stderr=True)

_MODE = {"value": "table"}


def set_mode(mode: str) -> None:
    _MODE["value"] = mode


def get_mode() -> str:
    return _MODE["value"]


def warn(message: str) -> None:
    """Avviso su stderr: non deve mai finire nei dati."""
    err_console.print(f"[yellow]{message}[/yellow]")


def fail(message: str) -> None:
    err_console.print(f"[red]{message}[/red]")


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _columns(rows: list[dict]) -> list[str]:
    cols: list[str] = []
    for row in rows:
        for key in row:
            if key not in cols:
                cols.append(key)
    return cols


def rows_to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    cols = _columns(rows)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: _cell(row.get(c)) for c in cols})
    return buf.getvalue()


def _as_rows(data: object) -> list[dict]:
    if isinstance(data, list):
        return [r if isinstance(r, dict) else {"valore": r} for r in data]
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
        return [data]
    return [{"valore": data}]


def emit(data: object, title: str | None = None, rows: list[dict] | None = None) -> None:
    """Emette `data`. In table/csv si usano `rows` se forniti, altrimenti si derivano."""
    mode = _MODE["value"]
    if mode == "json":
        sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        return
    records = rows if rows is not None else _as_rows(data)
    if mode == "csv":
        sys.stdout.write(rows_to_csv(records))
        return
    _emit_table(records, title)


def _emit_table(rows: list[dict], title: str | None) -> None:
    if not rows:
        warn("Nessun risultato.")
        return
    cols = _columns(rows)
    table = RichTable(title=title, show_lines=False, header_style="bold cyan")
    for col in cols:
        table.add_column(col, overflow="fold")
    for row in rows:
        table.add_row(*[_cell(row.get(c)) for c in cols])
    console.print(table)


def write_file(rows: list[dict], path: Path, fmt: str) -> None:
    """Salva su file. Parquet richiede l'extra `opendemografia[parquet]`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "parquet":
        try:
            import polars as pl
        except ImportError as exc:
            raise RuntimeError(
                "Il formato parquet richiede l'extra: `uv pip install 'opendemografia[parquet]'`"
            ) from exc
        pl.DataFrame(rows).write_parquet(path)
    elif fmt == "json":
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", "utf-8")
    else:
        path.write_text(rows_to_csv(rows), "utf-8")
