"""Test del catalogo, della cascata e di `which`. Nessuna rete."""

from pathlib import Path

from opendemografia import which
from opendemografia.catalog import parse_homepage
from opendemografia.territories import _parse_options

FIXTURES = Path(__file__).parent / "fixtures"


def entries():
    return parse_homepage((FIXTURES / "homepage_it.html").read_text("utf-8"))


def test_trova_tutte_le_tavole_e_le_raccolte_di_file():
    voci = entries()
    assert sum(e.kind == "app" for e in voci) == 34
    assert sum(e.kind == "file" for e in voci) == 8


def test_sezione_tematica_associata():
    per_codice = {e.code: e for e in entries()}
    assert per_codice["ISM"].section == "Decessi e mortalità"
    assert per_codice["RCS"].description.endswith("dal 2002")


def test_card_tematica_vince_sulla_notizia():
    """D7B compare sia come card sia in "Ultimi aggiornamenti": si tiene la più ricca."""
    d7b = {e.code: e for e in entries()}["D7B"]
    assert d7b.title == "Bilancio demografico mensile"
    assert d7b.section == "Dinamica della popolazione"


def test_cdq_segnalato_come_non_interrogabile():
    assert "non interrogabile" in {e.code: e for e in entries()}["CDQ"].note


def test_slug_delle_raccolte_di_file():
    codici = {e.code for e in entries() if e.kind == "file"}
    assert {"indicatori", "apr4", "sepdiv", "serien"} <= codici


def test_cascata_rrpc_parsata():
    fragment = (FIXTURES / "rrpc_comuni_058_2025.html").read_text("utf-8")
    comuni = _parse_options(fragment)
    assert {"codice": "058111", "denominazione": "Velletri"} in comuni
    # Il segnaposto "-" non è un'unità territoriale.
    assert all(c["codice"] for c in comuni)


def test_which_mette_rcs_davanti_sulla_domanda_reale():
    """La domanda che ha originato lo strumento: origine degli stranieri, per comune."""
    risultati = which.rank("origine prevalente degli stranieri a Velletri, esiste per comune?", entries())
    assert risultati[0]["codice"] == "RCS"
    assert "dal 2002" in risultati[0]["descrizione"]


def test_which_senza_match():
    assert which.rank("prezzo del petrolio", entries()) == []


def test_which_suggerisce_files_per_le_raccolte():
    risultati = which.rank("indicatori demografici", entries())
    comandi = {r["codice"]: r["comando"] for r in risultati}
    assert comandi["indicatori"] == "opendemografia files indicatori"
