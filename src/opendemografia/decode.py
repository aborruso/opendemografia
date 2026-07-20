"""Decodifica dei valori codificati che `RPCCerca.php` restituisce.

Il portale manda codici e li traduce **nel browser**: un client che legga il JSON grezzo
emetterebbe `1` dove il sito mostra `Maschi`. Qui si replica esattamente quello che fa
`app/cerca.js`.

Il punto importante: **quali colonne decodificare lo dice la risposta, non la tavola.**
Ogni risposta porta `datatable.targets` con gli indici di colonna per tipo
(`targets_num_sex`, `targets_num_age`, `targets_num_mese`, `targets_num_custom`), e la
mappa custom arriva anch'essa in-response, in `targets_num_custom_decode`. Nessuna mappa
per-tavola hard-coded: è la stessa regola che vale per lo schema delle query.

Le tabelle sesso/età/mese sono invece statiche e bilingui, copiate verbatim da `cerca.js`.
"""

from __future__ import annotations

from typing import Any

MONTHS = {
    "it": ["", "Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio",
           "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"],
    "en": ["", "January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
}

SEX = {
    "it": {"1": "Maschi", "2": "Femmine", "9": "Totale", "M": "Maschi", "F": "Femmine", "T": "Totale"},
    "en": {"1": "Males", "2": "Females", "9": "Total", "M": "Males", "F": "Females", "T": "Total"},
}

AGE = {
    "it": {"100": "100 e oltre", "999": "Totale"},
    "en": {"100": "100 and over", "999": "Total"},
}

# Colonne tecniche del portale: servono a ordinare e a disegnare l'albero nella pagina,
# non sono dati. `datatable.columns` non le dichiara.
INTERNAL_COLUMNS = ("ordine", "gerarchia")


def _columns(payload: dict) -> list[dict]:
    return payload.get("datatable", {}).get("columns", []) or []


def column_names(payload: dict, keep_internal: bool = False) -> list[str]:
    """Nomi delle colonne nell'ordine dichiarato dal portale."""
    names = [c.get("data") for c in _columns(payload) if c.get("data")]
    if keep_internal:
        extra = [k for row in payload.get("datatable", {}).get("data", [])[:1] for k in row if k not in names]
        names = names + extra
    return names


def column_titles(payload: dict) -> dict[str, str]:
    """Mappa nome tecnico → titolo leggibile, così come li accoppia il portale."""
    return {c["data"]: c.get("title", c["data"]) for c in _columns(payload) if c.get("data")}


def _targets(payload: dict) -> dict:
    return payload.get("datatable", {}).get("targets", {}) or {}


def _indexed(targets: dict, key: str) -> list[int]:
    value = targets.get(key) or []
    return [i for i in value if isinstance(i, int)]


def decode_rows(payload: dict, lang: str = "it") -> list[dict]:
    """Restituisce i record con i valori codificati tradotti in etichette.

    Le colonne interne (`ordine`, `gerarchia`) vengono scartate: sono plumbing del rendering.
    """
    data = payload.get("datatable", {}).get("data", []) or []
    names = column_names(payload)
    targets = _targets(payload)

    sex_map = SEX.get(lang, SEX["it"])
    age_map = AGE.get(lang, AGE["it"])
    months = MONTHS.get(lang, MONTHS["it"])
    custom_map = _custom_map(targets)

    by_column: dict[str, str] = {}
    for kind, key in (
        ("sex", "targets_num_sex"),
        ("age", "targets_num_age"),
        ("month", "targets_num_mese"),
        ("custom", "targets_num_custom"),
    ):
        for index in _indexed(targets, key):
            if 0 <= index < len(names):
                by_column[names[index]] = kind

    rows: list[dict] = []
    for record in data:
        row = {}
        for key, value in record.items():
            if key in INTERNAL_COLUMNS:
                continue
            kind = by_column.get(key)
            if kind == "sex":
                row[key] = sex_map.get(str(value), value)
            elif kind == "age":
                row[key] = age_map.get(str(value), value)
            elif kind == "month":
                row[key] = _month(value, months)
            elif kind == "custom":
                row[key] = custom_map.get(str(value), value)
            else:
                row[key] = value
        rows.append(row)
    return rows


def _custom_map(targets: dict) -> dict[str, str]:
    """`targets_num_custom_decode` è una codelist inline: presente solo quando serve."""
    raw = targets.get("targets_num_custom_decode")
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items()}
    return {}


def _month(value: Any, months: list[str]) -> Any:
    try:
        index = int(value)
    except (TypeError, ValueError):
        return value
    return months[index] if 1 <= index < len(months) else value


def caption(payload: dict) -> str:
    """Titolo del risultato, ripulito dall'HTML che il portale ci infila dentro."""
    import re

    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", payload.get("caption") or "")).strip()


def note(payload: dict) -> str:
    import re

    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", payload.get("nota") or "")).strip()
