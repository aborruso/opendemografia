"""`which`: da una domanda in linguaggio naturale al comando da eseguire.

Stessa disciplina di `opensdmx which`: se non c'è un match confidente si esce con **2**, così
un agente può ramificare sull'exit code invece di interpretare della prosa.

Il punteggio si calcola sul catalogo già in cache — nessuna richiesta di rete aggiuntiva.
"""

from __future__ import annotations

import re
import unicodedata

from .catalog import Entry

_STOPWORDS = {
    "di", "del", "della", "dei", "delle", "degli", "il", "lo", "la", "i", "gli", "le", "un",
    "una", "per", "con", "in", "su", "da", "a", "e", "o", "che", "quanti", "quante", "quanto",
    "sono", "ci", "dati", "dato", "numero", "the", "of", "in", "for", "how", "many", "data",
}

# Sinonimi utili: la parola dell'utente non è quasi mai quella del titolo ISTAT.
_SYNONYMS = {
    "stranieri": "straniera cittadinanza",
    "straniero": "straniera cittadinanza",
    "immigrati": "straniera cittadinanza permessi",
    "morti": "decesso mortalità",
    "morte": "decesso mortalità",
    "decessi": "decesso mortalità",
    "nati": "nascite natalità fecondità",
    "natalità": "nascite fecondità",
    "nascite": "nascite fecondità",
    "matrimoni": "matrimoni nuzialità",
    "divorzi": "separazioni divorzi",
    "anziani": "età popolazione",
    "centenari": "105 anni",
    "previsioni": "previsioni scenari",
    "futuro": "previsioni",
    "popolazione": "popolazione residente",
    "residenti": "popolazione residente",
    "abitanti": "popolazione residente",
    "cittadinanza": "cittadinanza acquisizioni",
    "provenienza": "cittadinanza nascita paese",
    "origine": "cittadinanza nascita paese",
    "origini": "cittadinanza nascita paese",
    "nazionalita": "cittadinanza paese",
    "paese": "cittadinanza nascita paese",
    "comunale": "comune",
    "comuni": "comune",
    "permessi": "permessi soggiorno",
    "mensile": "mensile bilancio",
}


def _normalise(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    words = [w for w in re.split(r"[^a-z0-9]+", text) if w and w not in _STOPWORDS]
    expanded: list[str] = []
    for word in words:
        expanded.append(word)
        if word in _SYNONYMS:
            expanded.extend(_SYNONYMS[word].split())
    return expanded


def _haystack(entry: Entry) -> list[str]:
    return _normalise(f"{entry.code} {entry.title} {entry.description} {entry.section}")


def rank(question: str, entries: list[Entry], limit: int = 3) -> list[dict]:
    """Voci di catalogo ordinate per pertinenza, con il comando suggerito."""
    terms = _normalise(question)
    if not terms:
        return []

    scored: list[tuple[float, Entry]] = []
    for entry in entries:
        words = _haystack(entry)
        if not words:
            continue
        hits = sum(1 for t in set(terms) if any(w.startswith(t) or t.startswith(w) for w in words))
        if not hits:
            continue
        score = hits / len(set(terms))
        scored.append((score, entry))

    scored.sort(key=lambda pair: (-pair[0], pair[1].code))
    return [_suggestion(score, entry) for score, entry in scored[:limit]]


def _suggestion(score: float, entry: Entry) -> dict:
    if entry.note:
        command = f"# {entry.code}: {entry.note}"
    elif entry.kind == "file":
        command = f"opendemografia files {entry.code}"
    else:
        command = f"opendemografia info {entry.code}"
    return {
        "codice": entry.code,
        "tipo": entry.kind,
        "titolo": entry.title,
        # La descrizione del portale dice granularità e copertura temporale ("...per sesso,
        # comune e singola cittadinanza o paese di nascita dal 2002"): è quella che risponde
        # alla domanda "questi dati esistono, e a che dettaglio?", spesso l'unica che conta.
        "descrizione": entry.description,
        "sezione": entry.section,
        "punteggio": round(score, 3),
        "comando": command,
    }
