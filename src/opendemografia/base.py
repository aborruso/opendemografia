"""Strato HTTP verso demo.istat.it: throttle, cache delle pagine, errori diagnosticabili.

Tre endpoint, nessuna autenticazione, nessun cookie, nessun token CSRF (verificato con
`curl` nudo):

- `GET  app/?i=<TAVOLA>&l=<lingua>&a=<anno>` → HTML, che **è anche lo schema** delle query.
- `POST app/RPCCerca.php`                    → JSON, l'unico endpoint dati.
- `POST app/RRPC.php`                        → frammento HTML di `<option>`, cascata territoriale.

Due vincoli non negoziabili, dal PRD:

1. **Rate limiting.** È la stessa infrastruttura ISTAT che blocca gli IP abusivi per uno o
   due giorni. Ogni richiesta passa da `_throttle()`; un ciclo sui comuni va ritmato, mai
   parallelizzato. Per il bulk esiste l'area download (vedi `files.py`): una richiesta
   invece di 7.900.
2. **Fallire rumorosamente.** Il contratto è inferito da HTML e JavaScript, senza garanzie
   pubblicate. Se una risposta smette di combaciare con le attese, si alza un errore
   diagnosticabile — mai dati parziali presentati come completi.

Il contratto d'errore di `RPCCerca.php` è quello che applica `cerca.js`: si guarda
`data.type === 'error'` e si legge `data.message`. **Non** si guarda `Status`.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

BASE_URL = "https://demo.istat.it/"
APP_URL = BASE_URL + "app/"
CERCA_URL = APP_URL + "RPCCerca.php"
RRPC_URL = APP_URL + "RRPC.php"

DEFAULT_TIMEOUT = float(os.environ.get("OPENDEMOGRAFIA_TIMEOUT", "60"))
DEFAULT_DELAY = float(os.environ.get("OPENDEMOGRAFIA_DELAY", "1.0"))
CACHE_TTL = int(os.environ.get("OPENDEMOGRAFIA_CACHE_TTL", str(7 * 24 * 3600)))
CACHE_DIR = Path(os.environ.get("OPENDEMOGRAFIA_CACHE_DIR", Path.home() / ".cache" / "opendemografia"))

_HEADERS = {
    "Accept": "*/*",
    "User-Agent": "opendemografia (+https://pypi.org/project/opendemografia)",
}

_last_request = {"at": 0.0}


class DemoError(Exception):
    """Errore diagnosticabile: rete, contratto violato, o errore applicativo del portale."""


def _throttle() -> None:
    elapsed = time.monotonic() - _last_request["at"]
    if elapsed < DEFAULT_DELAY:
        time.sleep(DEFAULT_DELAY - elapsed)
    _last_request["at"] = time.monotonic()


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, headers=_HEADERS, follow_redirects=True)


def _cache_path(key: str) -> Path:
    return CACHE_DIR / f"{key}.cache"


def cached_get(url: str, key: str, refresh: bool = False, timeout: float = DEFAULT_TIMEOUT) -> str:
    """GET con cache su file. La chiave la decide il chiamante (es. `page_RCS_2025_it`).

    Le pagine tavola sono lo schema, e lo schema cambia di rado: TTL lungo, `--refresh`
    per forzare. L'anno e la lingua fanno già parte della chiave, quindi una cache scaduta
    non può restituire l'anno sbagliato.
    """
    path = _cache_path(key)
    if not refresh and path.exists() and (time.time() - path.stat().st_mtime) < CACHE_TTL:
        return path.read_text("utf-8")
    text = get(url, timeout=timeout)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    return text


def get(url: str, timeout: float = DEFAULT_TIMEOUT) -> str:
    _throttle()
    try:
        with _client(timeout) as client:
            resp = client.get(url)
            resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise DemoError(f"demo.istat.it ha risposto {exc.response.status_code} per {url}") from exc
    except httpx.HTTPError as exc:
        raise DemoError(f"demo.istat.it irraggiungibile: {exc}") from exc
    return resp.text


def post(url: str, data: dict[str, str], timeout: float = DEFAULT_TIMEOUT) -> httpx.Response:
    _throttle()
    try:
        with _client(timeout) as client:
            resp = client.post(url, data=data)
            resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise DemoError(f"demo.istat.it ha risposto {exc.response.status_code} per {url}") from exc
    except httpx.HTTPError as exc:
        raise DemoError(f"demo.istat.it irraggiungibile: {exc}") from exc
    return resp


def cerca(data: dict[str, str], url: str = CERCA_URL, timeout: float = DEFAULT_TIMEOUT) -> dict:
    """POST a `RPCCerca.php` e validazione della risposta secondo il contratto di `cerca.js`."""
    resp = post(url, data, timeout=timeout)
    try:
        # strict=False: le caption del portale contengono newline grezzi dentro le stringhe
        # ("...cittadinanza \n<br>Comune: Velletri"), tecnicamente JSON non valido.
        payload = json.loads(resp.text, strict=False)
    except (json.JSONDecodeError, ValueError) as exc:
        raise DemoError(
            "Risposta non-JSON da RPCCerca.php: il contratto del portale è cambiato. "
            f"Primi 200 caratteri: {resp.text[:200]!r}"
        ) from exc

    if payload.get("type") == "error":
        raise DemoError(f"demo.istat.it ha rifiutato la query: {payload.get('message', 'nessun messaggio')}")
    if "datatable" not in payload:
        raise DemoError(
            f"Risposta senza `datatable` (type={payload.get('type')!r}): "
            "il contratto del portale è cambiato, non è un risultato vuoto."
        )
    return payload


def clear_cache() -> int:
    """Svuota la cache su disco. Restituisce il numero di file rimossi."""
    if not CACHE_DIR.exists():
        return 0
    removed = 0
    for path in CACHE_DIR.glob("*.cache"):
        path.unlink()
        removed += 1
    return removed
