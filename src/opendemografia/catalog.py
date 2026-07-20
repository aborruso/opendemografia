"""Catalogo delle tavole del portale.

È **l'unica parte non auto-descrittiva** del sistema: nessun endpoint espone l'elenco
delle tavole, va raschiato dalla homepage. Per questo tutto lo scraping vive qui, isolato
dietro una funzione sola, come chiede il PRD.

Due famiglie di voci, entrambe raggiungibili dalla homepage:

- **`app`** — `app/?i=<CODICE>`: tavola interattiva con i form, interrogabile con `get`.
- **`file`** — `tavole/?t=<slug>`: pagina senza form, solo un elenco di file statici.
  Contiene dati che in `app/` non esistono affatto (indicatori demografici, trasferimenti
  di residenza, serie mensili di nascite e decessi, permessi di soggiorno 1992-2010,
  ricostruzione della popolazione 1982-1991). Si interroga con `files` / `download`.

Le voci sono raggruppate nelle otto sezioni tematiche della homepage, informazione utile a
un agente che deve orientarsi ("dove sta la mortalità?") e che il portale espone come `h2`
di ogni `<section>`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from lxml import html as lxml_html

from . import base

# CDQ è nel catalogo ma non è una tavola: è la ricerca trasversale per variabile, luogo e
# periodo. Posta a `cdq.php` e i suoi campi `dove`/`quando` sono autocomplete serviti da
# `srcdq.php`. Fuori dalla v1 — vedi `docs/future-ideas.md`.
NOT_QUERYABLE = {"CDQ": "ricerca trasversale, non interrogabile da questa CLI (vedi docs/future-ideas.md)"}


@dataclass
class Entry:
    """Una voce di catalogo."""

    code: str
    kind: str  # "app" | "file"
    title: str
    description: str = ""
    section: str = ""
    url: str = ""
    note: str = ""

    def as_dict(self) -> dict:
        out = {
            "codice": self.code,
            "tipo": self.kind,
            "titolo": self.title,
            "sezione": self.section,
            "descrizione": self.description,
            "url": self.url,
        }
        if self.note:
            out["nota"] = self.note
        return out


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_homepage(content: str, lang: str = "it") -> list[Entry]:
    """Estrae le voci di catalogo dall'HTML della homepage."""
    doc = lxml_html.fromstring(content)
    entries: dict[str, Entry] = {}

    for section in doc.xpath("//section"):
        headings = section.xpath(".//h2")
        section_title = _clean(headings[0].text_content()) if headings else ""
        for link in section.xpath('.//a[contains(@href, "?i=") or contains(@href, "?t=")]'):
            _keep_best(entries, _entry_from_link(link, section_title, lang))

    # I link fuori dalle sezioni tematiche (es. CDQ, in cima alla pagina) non vanno persi.
    for link in doc.xpath('//a[contains(@href, "?i=") or contains(@href, "?t=")]'):
        _keep_best(entries, _entry_from_link(link, "", lang))

    return sorted(entries.values(), key=lambda e: (e.kind, e.code))


def _keep_best(entries: dict[str, Entry], entry: Entry | None) -> None:
    """La stessa tavola compare più volte: come card tematica e come notizia in "Ultimi
    aggiornamenti". Le due hanno markup diverso — la card ha titolo, descrizione e sezione,
    la notizia no. Si tiene quella più informativa."""
    if entry is None:
        return
    current = entries.get(entry.code)
    if current is None or _richness(entry) > _richness(current):
        entries[entry.code] = entry


def _richness(entry: Entry) -> int:
    return bool(entry.section) * 2 + bool(entry.description)


def _entry_from_link(link, section_title: str, lang: str) -> Entry | None:
    href = link.get("href", "")
    query = parse_qs(urlparse(href).query)
    if "i" in query:
        code, kind = query["i"][0], "app"
        url = f"{base.APP_URL}?i={code}&l={lang}"
    elif "t" in query:
        code, kind = query["t"][0], "file"
        url = f"{base.BASE_URL}tavole/?t={code}&l={lang}"
    else:
        return None

    # La card è `<h3>Titolo<br><span class="lnksub">descrizione</span></h3>`.
    subs = link.xpath('.//span[@class="lnksub"]')
    description = _clean(subs[0].text_content()) if subs else ""
    full = _clean(link.text_content())
    title = _clean(full[: len(full) - len(description)]) if description and full.endswith(description) else full

    return Entry(
        code=code,
        kind=kind,
        title=title,
        description=description,
        section=section_title,
        url=url,
        note=NOT_QUERYABLE.get(code, ""),
    )


def load(lang: str = "it", refresh: bool = False) -> list[Entry]:
    """Catalogo completo, dalla homepage, con cache su file."""
    content = base.cached_get(f"{base.BASE_URL}?l={lang}", key=f"homepage_{lang}", refresh=refresh)
    entries = parse_homepage(content, lang)
    if not entries:
        raise base.DemoError(
            "Nessuna tavola trovata nella homepage di demo.istat.it: "
            "la struttura della pagina è cambiata e il catalogo va ri-verificato."
        )
    return entries


def find(code: str, lang: str = "it", refresh: bool = False) -> Entry:
    """Voce di catalogo per codice tavola o slug, senza distinzione di maiuscole."""
    entries = load(lang=lang, refresh=refresh)
    wanted = code.strip().lower()
    for entry in entries:
        if entry.code.lower() == wanted:
            return entry
    codes = ", ".join(e.code for e in entries)
    raise base.DemoError(f"Tavola '{code}' inesistente. Disponibili: {codes}")


def dumps(entries: list[Entry]) -> str:
    return json.dumps([e.as_dict() for e in entries], ensure_ascii=False, indent=2)
