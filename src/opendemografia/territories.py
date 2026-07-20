"""Cascata territoriale: `RRPC.php`.

Risponde con un frammento HTML di `<option>`, non con JSON, un livello per chiamata:

    ripartizione → regione → provincia → comune

Due particolarità che vanno rispettate o le risposte arrivano vuote:

- il parametro `cat` è il valore di **`hid-cat`** del form, non il codice tavola: `FE1`
  dichiara `hid-cat=FE2`. Va letto dal form, mai dedotto dal codice;
- la cascata è **dipendente dall'anno**: gli elenchi riflettono i confini amministrativi di
  quell'anno. È esattamente il problema delle variazioni territoriali ISTAT di cui si occupa
  `opensituas`, che resta l'autorità sulle unità territoriali e la loro storia.

I codici sono codici ISTAT puri (regione a 2 cifre, provincia a 3, comune a 6), quindi i
risultati fanno join diretto con l'output di `opensituas` e con `REF_AREA` SDMX.
"""

from __future__ import annotations

import json
import re
import time

from lxml import html as lxml_html

from . import base

LEVELS = ("ripartizione", "regione", "provincia", "comune")


def _parse_options(fragment: str) -> list[dict]:
    if not fragment.strip():
        return []
    doc = lxml_html.fragment_fromstring(fragment, create_parent="div")
    out = []
    for opt in doc.iter("option"):
        value = opt.get("value", "")
        label = re.sub(r"\s+", " ", opt.text_content().replace("\xa0", " ")).strip()
        if not value or label == "-":
            continue
        out.append({"codice": value, "denominazione": label})
    return out


def children(level: str, code: str, year: str, cat: str, lang: str = "it", refresh: bool = False) -> list[dict]:
    """Figli di un'unità territoriale. `level` è il livello **del codice passato**.

    Esempio: `children("provincia", "058", "2025", "RCS")` → i comuni della provincia 058.
    """
    if level not in LEVELS:
        raise base.DemoError(f"Livello '{level}' inesistente. Usa: {', '.join(LEVELS)}")

    key = f"rrpc_{cat}_{year}_{lang}_{level}_{code}"
    path = base._cache_path(key)
    if not refresh and path.exists() and (time.time() - path.stat().st_mtime) < base.CACHE_TTL:
        return json.loads(path.read_text("utf-8"))

    resp = base.post(base.RRPC_URL, {level: code, "l": lang, "a": str(year), "cat": cat})
    options = _parse_options(resp.text)
    base.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(options, ensure_ascii=False), "utf-8")
    return options


def resolve_chain(
    level: str,
    code: str,
    year: str,
    cat: str,
    ripartizioni: list[str],
    lang: str = "it",
) -> dict[str, str]:
    """Ricostruisce la catena territoriale completa a partire dal solo livello profondo.

    Serve perché `RPCCerca.php` pretende **tutti e quattro** i livelli valorizzati: passando
    solo `comune` risponde «Errore non specificato». Il portale non ne verifica la coerenza
    (una ripartizione sbagliata restituisce comunque il comune giusto), ma riempirli con i
    valori veri è l'unica scelta difendibile: se un giorno ISTAT iniziasse a validarli, una
    catena inventata darebbe risultati sbagliati in silenzio.

    Il comune dà la provincia (primi 3 caratteri del codice ISTAT); i due livelli superiori
    si trovano scendendo l'albero, con uscita anticipata appena la provincia compare. Ogni
    livello visitato resta in cache, quindi il costo si paga una volta per (anno, cat).
    """
    chain: dict[str, str] = {}
    if level == "comune":
        chain["comune"] = code
        chain["provincia"] = code[:3]
        target_provincia = code[:3]
    elif level == "provincia":
        chain["provincia"] = code
        target_provincia = code
    else:
        chain[level] = code
        return chain

    _announce(target_provincia, year)
    for rip in ripartizioni:
        for regione in children("ripartizione", rip, year, cat, lang=lang):
            province = children("regione", regione["codice"], year, cat, lang=lang)
            if any(p["codice"] == target_provincia for p in province):
                chain["regione"] = regione["codice"]
                chain["ripartizione"] = rip
                return chain

    raise base.DemoError(
        f"Provincia {target_provincia} non trovata nell'albero territoriale dell'anno {year} "
        f"(cat={cat}). Verifica il codice, o passa la catena completa "
        "(--ripartizione, --regione, --provincia, --comune)."
    )


def _announce(provincia: str, year: str) -> None:
    """La discesa dell'albero costa una decina di secondi la prima volta, in silenzio:
    senza un cenno sembra che il comando sia bloccato."""
    from . import output

    output.warn(
        f"Ricostruisco la catena territoriale per la provincia {provincia} ({year}): "
        "richieste ritmate, una decina di secondi. Poi resta in cache."
    )


def resolve(name: str, level: str, code: str, year: str, cat: str, lang: str = "it") -> dict:
    """Risolve una denominazione nel suo codice ISTAT dentro un livello della cascata.

    Ambiguità e assenza sono errori espliciti: un agente deve poter capire cosa correggere,
    non ricevere il primo risultato plausibile.
    """
    candidates = children(level, code, year, cat, lang=lang)
    needle = name.strip().lower()
    exact = [c for c in candidates if c["denominazione"].lower() == needle]
    if len(exact) == 1:
        return exact[0]
    partial = [c for c in candidates if needle in c["denominazione"].lower()]
    if len(partial) == 1:
        return partial[0]
    if not partial:
        raise base.DemoError(f"'{name}' non trovato sotto {level}={code} nell'anno {year}.")
    listed = ", ".join(f"{c['codice']}={c['denominazione']}" for c in partial[:10])
    raise base.DemoError(f"'{name}' è ambiguo sotto {level}={code}: {listed}. Passa il codice.")
