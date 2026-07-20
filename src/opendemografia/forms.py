"""Parser generico delle pagine tavola di demo.istat.it.

**Il portale è auto-descrittivo**: `app/cerca.js` serializza qualunque `<form id="form-N">`
sia stato inviato e lo POSTa verbatim. Il contratto di rete *è* quindi il form HTML, e le
`<option>` dei suoi `<select>` sono il dominio di valori completo e autorevole di ogni
parametro, con tanto di etichette. Per questo qui non esiste — e non deve esistere — alcuno
schema hard-coded per nessuna delle 123 query: si parsa la pagina e si ottiene tutto.

Tre tipi di campo, scoperti guidando il portale reale:

- **select**  → parametro utente, con dominio ed etichette.
- **radio**   → parametro utente a scelta singola (stesso `name` ripetuto; `D7B` ha
                `territorio` quattro volte).
- **fisso**   → hidden da rispedire senza toccarli: i sei `hid-*`, `query` (che seleziona
                la variante lato server) e, in alcuni form, `indicatore` (in `FE1` è un
                select nel form-0 e un hidden fisso nel form-4).

Attenzione a `hid-cat`: **non** coincide sempre con `hid-i` (`FE1` dichiara `hid-cat=FE2`)
ed è il valore che `RRPC.php` vuole come `cat`. Va sempre letto dal form, mai dedotto.

I titoli delle query vengono dai `<button id="tab-N" title="...">` della barra di
navigazione, il cui indice è allineato a `form-N`. I tab oltre i form sono sezioni non
interrogabili (area download, descrizione, note).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from lxml import html as lxml_html

# Tab che non corrispondono a una query ma a sezioni statiche della pagina.
_NBSP = "\xa0"


@dataclass
class Option:
    """Una `<option>`: valore, etichetta e livello nell'albero della classificazione."""

    value: str
    label: str
    level: int = 0

    def as_dict(self) -> dict:
        return {"valore": self.value, "etichetta": self.label, "livello": self.level}


@dataclass
class Param:
    """Un parametro utente di una query: un `<select>` o un gruppo di radio."""

    name: str
    label: str
    kind: str  # "select" | "radio"
    options: list[Option] = field(default_factory=list)
    default: str | None = None
    dynamic: bool = False

    def values(self) -> list[str]:
        return [o.value for o in self.options]

    def as_dict(self) -> dict:
        out = {
            "parametro": self.name,
            "etichetta": self.label,
            "tipo": self.kind,
            "default": self.default,
            "valori": [o.as_dict() for o in self.options],
        }
        if self.dynamic:
            out["dominio"] = "cascata: usa `opendemografia territories`"
        return out


@dataclass
class Query:
    """Una query = un `<form>`. L'indice N è quello di `form-N` ed è la chiave `--query N`."""

    index: int
    action: str
    title: str = ""
    description: str = ""
    params: list[Param] = field(default_factory=list)
    fixed: dict[str, str] = field(default_factory=dict)

    def param(self, name: str) -> Param | None:
        for p in self.params:
            if p.name == name:
                return p
        return None

    @property
    def cat(self) -> str:
        """Valore di `hid-cat` — quello che `RRPC.php` vuole come `cat`, non `hid-i`."""
        return self.fixed.get("hid-cat", "")

    def as_dict(self) -> dict:
        return {
            "query": self.index,
            "titolo": self.title,
            "descrizione": self.description,
            "action": self.action,
            "parametri": [p.as_dict() for p in self.params],
            "campi_fissi": self.fixed,
        }


@dataclass
class DataFile:
    """Un file scaricabile dell'area download (`/data/...`)."""

    url: str
    label: str
    description: str = ""
    year: str | None = None

    def as_dict(self) -> dict:
        return {"file": self.label, "anno": self.year, "descrizione": self.description, "url": self.url}


@dataclass
class Table:
    """Una tavola del portale: le sue query e i suoi file bulk."""

    code: str
    title: str = ""
    queries: list[Query] = field(default_factory=list)
    files: list[DataFile] = field(default_factory=list)
    description: str = ""
    notes: str = ""

    def query(self, index: int) -> Query | None:
        for q in self.queries:
            if q.index == index:
                return q
        return None

    def as_dict(self) -> dict:
        return {
            "tavola": self.code,
            "titolo": self.title,
            "n_query": len(self.queries),
            "query": [q.as_dict() for q in self.queries],
            "file": [f.as_dict() for f in self.files],
            "descrizione": self.description,
            "note": self.notes,
        }


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.text_content()).strip()


def _option_level(raw: str) -> int:
    """Livello gerarchico di una option, codificato dall'indentazione con `&nbsp;`.

    `cittadinanza` ha 219 voci in albero continente → area → paese, e l'unico segnale
    della gerarchia è quante non-breaking space precedono l'etichetta.
    """
    lead = len(raw) - len(raw.lstrip(_NBSP + " "))
    nbsp = raw[:lead].count(_NBSP)
    return nbsp // 2 if nbsp else 0


def _parse_options(select_el) -> list[Option]:
    options: list[Option] = []
    for opt in select_el.iter("option"):
        raw = opt.text_content()
        value = opt.get("value", "")
        label = re.sub(r"\s+", " ", raw.replace(_NBSP, " ")).strip()
        if value == "" and label in ("-", ""):
            continue  # segnaposto "-" delle select a cascata: non è un valore
        options.append(Option(value=value, label=label, level=_option_level(raw)))
    return options


def _label_for(form_el, field_id: str, fallback: str) -> str:
    if field_id:
        for lab in form_el.iter("label"):
            if lab.get("for") == field_id:
                return _text(lab)
    return fallback


def _parse_form(form_el, index: int) -> Query:
    query = Query(index=index, action=form_el.get("action", "RPCCerca.php"))

    for sel in form_el.iter("select"):
        name = sel.get("name")
        if not name:
            continue
        options = _parse_options(sel)
        default = next((o.value for o in options if sel.xpath(f'.//option[@value="{o.value}"][@selected]')), None)
        if default is None and options:
            default = options[0].value
        query.params.append(
            Param(
                name=name,
                label=_label_for(form_el, sel.get("id", ""), name),
                kind="select",
                options=options,
                default=default,
                # Una select vuota non è un errore: è un livello della cascata
                # territoriale, che il browser riempie chiamando `RRPC.php`.
                dynamic=not options,
            )
        )

    radios: dict[str, Param] = {}
    for inp in form_el.iter("input"):
        name = inp.get("name")
        itype = (inp.get("type") or "text").lower()
        if not name or itype in ("submit", "reset", "button"):
            continue
        if itype == "radio":
            param = radios.get(name)
            if param is None:
                param = Param(name=name, label=_label_for(form_el, inp.get("id", ""), name), kind="radio")
                radios[name] = param
                query.params.append(param)
            value = inp.get("value", "")
            param.options.append(Option(value=value, label=_radio_label(form_el, inp) or value))
            if inp.get("checked") is not None:
                param.default = value
        elif itype == "hidden":
            # Ogni hidden va rispedito verbatim: i sei hid-*, `query`, e talvolta
            # parametri che in altri form sono select (es. `indicatore` in FE1).
            query.fixed[name] = inp.get("value", "")

    for param in radios.values():
        if param.default is None and param.options:
            param.default = param.options[0].value

    return query


def _radio_label(form_el, inp) -> str:
    rid = inp.get("id", "")
    if rid:
        for lab in form_el.iter("label"):
            if lab.get("for") == rid:
                return _text(lab)
    tail = (inp.tail or "").strip()
    return re.sub(r"\s+", " ", tail)


def _parse_tabs(doc) -> dict[int, tuple[str, str]]:
    """`<button id="tab-N" title="descrizione lunga">etichetta breve</button>` → {N: (breve, lunga)}."""
    tabs: dict[int, tuple[str, str]] = {}
    for btn in doc.xpath('//button[starts-with(@id, "tab-")]'):
        match = re.fullmatch(r"tab-(\d+)", btn.get("id", ""))
        if match:
            tabs[int(match.group(1))] = (_text(btn), (btn.get("title") or "").strip())
    return tabs


_YEAR_RE = re.compile(r"(?<!\d)(19|20)\d{2}(?!\d)")


def parse_files(doc, base_url: str = "https://demo.istat.it/app/") -> list[DataFile]:
    """Estrae i file dell'area download: qualunque `<a>` che punti sotto `/data/`.

    Scoperta della discovery, assente da `docs/api-reference.md`: molte tavole pubblicano
    l'intero dataset come file statico (per `RCS`, un CSV con *tutti* i comuni × tutte le
    cittadinanze). È la via corretta per il bulk — una richiesta invece di 7.900.
    """
    files: list[DataFile] = []
    seen: set[str] = set()
    for link in doc.iter("a"):
        href = link.get("href", "")
        if "/data/" not in href and not href.startswith("../data/"):
            continue
        url = _absolute(href, base_url)
        if url in seen:
            continue
        seen.add(url)
        label = _text(link) or url.rsplit("/", 1)[-1]
        year_match = _YEAR_RE.search(label) or _YEAR_RE.search(url)
        files.append(
            DataFile(
                url=url,
                label=label,
                description=_row_description(link),
                year=year_match.group(0) if year_match else None,
            )
        )
    return files


def _row_description(link) -> str:
    """Nell'area download ogni file sta in una `<tr>` con nome e descrizione nelle celle."""
    row = link.getparent()
    while row is not None and row.tag != "tr":
        row = row.getparent()
    if row is None:
        return ""
    cells = [_text(td) for td in row.iter("td")]
    own = _text(link)
    other = [c for c in cells if c and c != own]
    return other[-1] if other else ""


def _absolute(href: str, base_url: str) -> str:
    from urllib.parse import urljoin

    return urljoin(base_url, href)


def _section_text(doc, tab_index: int) -> str:
    for node in doc.xpath(f'//*[@id="div-sezione-{tab_index}"] | //*[@id="sezione-{tab_index}"]'):
        return _text(node)
    return ""


def parse_table_page(content: str, code: str, base_url: str = "https://demo.istat.it/app/") -> Table:
    """Parsa `app/?i=<CODICE>` e restituisce la tavola con tutte le sue query.

    Un `<form id="form-N">` = una query. Tutto il resto (titoli, domini, campi fissi)
    viene da questa singola pagina: nessuna chiamata di metadati separata.
    """
    doc = lxml_html.fromstring(content)
    tabs = _parse_tabs(doc)

    table = Table(code=code)
    heading = doc.xpath("//main//h2 | //h2")
    if heading:
        table.title = _text(heading[0])

    for form_el in doc.xpath('//form[starts-with(@id, "form-")]'):
        match = re.fullmatch(r"form-(\d+)", form_el.get("id", ""))
        if not match:
            continue
        index = int(match.group(1))
        query = _parse_form(form_el, index)
        short, long = tabs.get(index, ("", ""))
        query.title = short or f"Query {index}"
        query.description = long
        table.queries.append(query)

    table.files = parse_files(doc, base_url)

    # Le sezioni oltre l'ultimo form sono statiche: descrizione e note della tavola.
    static_tabs = [i for i in sorted(tabs) if table.query(i) is None]
    for i in static_tabs:
        short, _ = tabs[i]
        body = _section_text(doc, i)
        lowered = short.lower()
        if "descrizione" in lowered:
            table.description = body
        elif "note" in lowered:
            table.notes = body

    return table
