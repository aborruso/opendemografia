"""Esecuzione di una query: dalla pagina tavola al record decodificato.

`info` ed `get` leggono **la stessa fonte di verità** — la pagina `?i=<TAVOLA>` — altrimenti
introspezione ed esecuzione divergerebbero, che è il modo più rapido di rendere inutile una
CLI del genere.

La regola di validazione è una sola: i parametri utente ammessi sono esattamente quelli che
*quel* form dichiara. Il portale nomina le cose in modo incoerente tra tavole (`a` contro
`anno`, `cittadinanza` contro `nascita`, `provincia` contro `province`) e a volte riusa lo
stesso nome per un'altra cosa — in `PPC` il parametro si chiama `ripartizione` ma la sua
etichetta è "Provincia". Modellare quell'incoerenza sarebbe un errore: si espone e basta.
"""

from __future__ import annotations

from . import base, decode, territories
from .forms import Query, Table, parse_table_page

# I quattro livelli della cascata, dal più ampio al più stretto.
CASCADE = ("ripartizione", "regione", "provincia", "comune")


def load_table(code: str, lang: str = "it", year: str | None = None, refresh: bool = False) -> Table:
    """Scarica (o rilegge dalla cache) la pagina di una tavola e ne estrae lo schema."""
    url = f"{base.APP_URL}?i={code}&l={lang}"
    key = f"page_{code}_{lang}"
    if year:
        url += f"&a={year}"
        key += f"_{year}"
    return parse_table_page(base.cached_get(url, key=key, refresh=refresh), code)


def build_payload(query: Query, values: dict[str, str]) -> dict[str, str]:
    """Costruisce il corpo del POST: campi fissi verbatim + parametri utente validati.

    I campi fissi (i sei `hid-*`, `query`, e in alcuni form `indicatore`) si rispediscono
    intatti: `cerca.js` serializza il form intero e il dispatcher lato server li legge tutti.
    """
    payload = dict(query.fixed)

    for name, value in values.items():
        param = query.param(name)
        if param is None:
            valid = ", ".join(p.name for p in query.params) or "nessuno"
            raise base.DemoError(
                f"Parametro '{name}' inesistente per la query {query.index}. Parametri validi: {valid}. "
                f"Usa `opendemografia info <TAVOLA> --query {query.index}` per vederne i domini."
            )
        if param.options and value not in param.values():
            raise base.DemoError(
                f"Valore '{value}' non ammesso per '{name}' ({param.label}). "
                f"{_hint(param)}"
            )
        payload[name] = value

    # I parametri non passati vanno inviati col loro default, come farebbe il browser
    # inviando il form così com'è.
    for param in query.params:
        if param.name not in payload and param.default is not None:
            payload[param.name] = param.default

    return payload


def _hint(param) -> str:
    sample = param.options[:8]
    listed = ", ".join(f"{o.value}={o.label}" for o in sample)
    more = f" (e altri {len(param.options) - len(sample)})" if len(param.options) > len(sample) else ""
    return f"Valori ammessi: {listed}{more}."


def complete_cascade(query: Query, values: dict[str, str], lang: str = "it") -> dict[str, str]:
    """Completa la catena territoriale quando l'utente ha indicato solo il livello profondo.

    `RPCCerca.php` pretende tutti e quattro i livelli valorizzati: con il solo `comune`
    risponde «Errore non specificato», un messaggio da cui non si impara niente. Chiedere
    all'utente di sapere che Velletri sta in Centro/Lazio/Roma sarebbe assurdo: la catena
    la ricostruisce la CLI.
    """
    present = [name for name in CASCADE if query.param(name) is not None]
    if not present:
        return values

    given = [name for name in present if values.get(name)]
    if len(given) <= 1 and given:
        deepest = given[-1]
        rip_param = query.param("ripartizione")
        ripartizioni = [o.value for o in rip_param.options] if rip_param else []
        year = values.get("a") or values.get("anno") or query.fixed.get("hid-a", "")
        chain = territories.resolve_chain(deepest, values[deepest], year, query.cat, ripartizioni, lang=lang)
        merged = dict(values)
        for name, code in chain.items():
            if query.param(name) is not None:
                merged.setdefault(name, code)
        return merged
    return values


def run(table: Table, query_index: int, values: dict[str, str], lang: str = "it") -> dict:
    """Esegue la query e restituisce righe decodificate più i metadati del risultato."""
    query = table.query(query_index)
    if query is None:
        available = ", ".join(str(q.index) for q in table.queries) or "nessuna"
        raise base.DemoError(
            f"La tavola {table.code} non ha la query {query_index}. Query disponibili: {available}."
        )
    if query.action != "RPCCerca.php":
        raise base.DemoError(
            f"La query {query_index} di {table.code} invia a '{query.action}', non a RPCCerca.php: "
            "non è supportata in questa versione (vedi docs/future-ideas.md)."
        )

    values = complete_cascade(query, values, lang=lang)
    payload = build_payload(query, values)
    response = base.cerca(payload)
    rows = decode.decode_rows(response, lang=lang)

    return {
        "tavola": table.code,
        "query": query_index,
        "titolo": query.description or query.title,
        "caption": decode.caption(response),
        "nota": decode.note(response),
        "colonne": decode.column_titles(response),
        "parametri_inviati": payload,
        "n_righe": len(rows),
        "dati": rows,
    }


# Parametri il cui valore vuoto significa "tutto il territorio nazionale": è lì che una
# query diventa pesante e conviene il file bulk invece della chiamata interattiva.
_TERRITORIAL = ("comune", "provincia", "province", "regione")


def is_broad(query: Query, values: dict[str, str]) -> bool:
    """La query copre un territorio ampio? Serve a suggerire il download bulk."""
    territorial = [p.name for p in query.params if p.name in _TERRITORIAL]
    if not territorial:
        return False
    return not any(values.get(name) for name in territorial)
