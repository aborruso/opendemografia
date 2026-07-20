"""Area download: i file statici del portale, la via corretta per il bulk.

Scoperta guidando il portale reale, assente da `docs/api-reference.md`: molte tavole
pubblicano l'intero dataset come file scaricabile sotto `/data/`. Per `RCS`,
`Dati_RCS_cittadinanza_2025.zip` sono 2 MB che contengono un CSV da 19 MB con **tutti i
comuni per tutte le cittadinanze**; `Dati_RCS.zip` sono 95 MB con la serie 2002-2025.
`PPC` ne ha 84 (uno per regione), `D7B` 6, `FE1` nessuno.

Perché conta: il PRD chiama il rate limiting «vincolo non negoziabile» perché è la stessa
infrastruttura ISTAT che blocca gli IP per uno o due giorni, e un ciclo su 7.900 comuni è
esattamente il traffico che fa scattare il blocco. Questi file rendono quel ciclo inutile.

**I due percorsi non danno lo stesso oggetto.** Il file bulk è CSV separato da `;`, con
valori **già decodificati** e colonne diverse (`Anno;Codice Istat;Denominazione;…;Zona;
Continente;…`); `get` restituisce JSON con valori **codificati** e chiavi italiane
(`maschi`, `femmine`, `totale`). Stessi numeri, schemi diversi: non sono intercambiabili.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import httpx

from . import base
from .forms import DataFile, parse_files, parse_table_page
from lxml import html as lxml_html


def list_files(code: str, kind: str = "app", lang: str = "it", refresh: bool = False) -> list[DataFile]:
    """File scaricabili di una tavola `app/?i=` o di una voce `tavole/?t=`."""
    if kind == "file":
        url = f"{base.BASE_URL}tavole/?t={code}&l={lang}"
        content = base.cached_get(url, key=f"tavole_{code}_{lang}", refresh=refresh)
        return parse_files(lxml_html.fromstring(content), base_url=url)

    url = f"{base.APP_URL}?i={code}&l={lang}"
    content = base.cached_get(url, key=f"page_{code}_{lang}", refresh=refresh)
    return parse_table_page(content, code).files


def with_sizes(files: list[DataFile], timeout: float = base.DEFAULT_TIMEOUT) -> list[dict]:
    """Aggiunge la dimensione dichiarata da un `HEAD`, per non far scaricare 95 MB alla cieca."""
    out = []
    for item in files:
        entry = item.as_dict()
        try:
            base._throttle()
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.head(item.url)
            length = resp.headers.get("content-length")
            entry["byte"] = int(length) if length else None
            entry["aggiornato"] = resp.headers.get("last-modified")
        except httpx.HTTPError:
            entry["byte"] = None
        out.append(entry)
    return out


def select(files: list[DataFile], year: str | None = None, match: str | None = None) -> list[DataFile]:
    """Filtra per anno e per testo contenuto nell'etichetta o nell'URL."""
    chosen = files
    if year:
        chosen = [f for f in chosen if f.year == str(year)]
    if match:
        needle = match.lower()
        chosen = [f for f in chosen if needle in f.label.lower() or needle in f.url.lower()]
    return chosen


def download(item: DataFile, out_dir: Path, extract: bool = True, timeout: float = 300.0) -> list[Path]:
    """Scarica un file e, se è uno zip, lo estrae. Restituisce i percorsi scritti."""
    out_dir.mkdir(parents=True, exist_ok=True)
    name = item.url.rsplit("/", 1)[-1]
    target = out_dir / name

    base._throttle()
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            with client.stream("GET", item.url) as resp:
                resp.raise_for_status()
                with target.open("wb") as handle:
                    for chunk in resp.iter_bytes(chunk_size=1 << 16):
                        handle.write(chunk)
    except httpx.HTTPError as exc:
        raise base.DemoError(f"Download fallito per {item.url}: {exc}") from exc

    written = [target]
    if extract and zipfile.is_zipfile(target):
        with zipfile.ZipFile(target) as archive:
            for member in archive.namelist():
                archive.extract(member, out_dir)
                written.append(out_dir / member)
        target.unlink()
        written.remove(target)
    return written
