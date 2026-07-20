"""Test del parser generico: è il pezzo su cui poggia tutto il resto.

Tutto offline, su pagine reali salvate in `fixtures/`. Ogni caso qui è una stranezza
osservata sul portale vero, non un'ipotesi.
"""

from pathlib import Path

import pytest

from opendemografia.forms import parse_table_page

FIXTURES = Path(__file__).parent / "fixtures"


def load(code: str):
    return parse_table_page((FIXTURES / f"{code}.html").read_text("utf-8"), code)


def test_una_query_per_form():
    # FE1 ha undici `<form>`: undici query, indicizzate come i `form-N`.
    assert [q.index for q in load("FE1").queries] == list(range(11))
    assert len(load("RCS").queries) == 2


def test_titoli_dai_tab():
    query = load("RCS").query(0)
    assert query.title == "Vista per Paese di cittadinanza"
    assert "cittadinanza" in query.description


def test_campi_hidden_rispediti_verbatim():
    query = load("RCS").query(0)
    assert query.fixed == {
        "hid-i": "RCS",
        "hid-a": "2025",
        "hid-l": "it",
        "hid-cat": "RCS",
        "hid-dati": "dati-form-0",
        "hid-tavola": "tavola-form-0",
    }


def test_hid_cat_puo_differire_dal_codice_tavola():
    # FE1 dichiara hid-cat=FE2, ed è quello il valore che RRPC.php vuole come `cat`.
    query = load("FE1").query(0)
    assert query.fixed["hid-i"] == "FE1"
    assert query.cat == "FE2"


def test_query_hidden_seleziona_la_variante():
    assert load("FE1").query(0).fixed["query"] == "0"


def test_stesso_nome_select_in_un_form_hidden_fisso_in_un_altro():
    # In FE1 `indicatore` è una select nel form-0 e un hidden fisso nel form-4.
    table = load("FE1")
    assert table.query(0).param("indicatore").kind == "select"
    assert table.query(4).param("indicatore") is None
    assert table.query(4).fixed["indicatore"] == "TOTFERRC"


def test_radio_group_diventa_un_parametro_solo():
    # D7B ripete `territorio` quattro volte come radio.
    param = load("D7B").query(1).param("territorio")
    assert param.kind == "radio"
    assert [o.value for o in param.options] == ["rip", "reg", "pro", "procom"]
    assert param.options[3].label.startswith("Tutti i comuni")


def test_gerarchia_delle_option_dalle_nbsp():
    # `cittadinanza` è un albero continente → area → paese, codificato con &nbsp;.
    options = load("RCS").query(0).param("cittadinanza").options
    livelli = {o.label: o.level for o in options}
    assert livelli["Tutti i Paesi"] == 0
    assert livelli["Europa"] == 0
    assert livelli["Unione Europea"] == 1
    assert livelli["Italia"] == 2


def test_select_a_cascata_dichiarata_dinamica():
    # regione/provincia/comune sono vuote nell'HTML: le riempie RRPC.php.
    query = load("RCS").query(0)
    assert query.param("ripartizione").dynamic is False
    for name in ("regione", "provincia", "comune"):
        assert query.param(name).dynamic is True


def test_etichette_contro_nomi_dei_parametri():
    # PPC riusa `ripartizione` e `regione` per Provincia e Comune: le etichette dicono
    # la verità, i nomi no. È il motivo per cui l'introspezione batte le assunzioni.
    query = load("PPC").query(0)
    assert query.param("ripartizione").label == "Provincia"
    assert query.param("regione").label == "Comune"


def test_action_diversa_viene_riportata():
    # CDQ invia a cdq.php, non a RPCCerca.php.
    assert load("CDQ").query(0).action == "cdq.php"


@pytest.mark.parametrize("code,attesi", [("RCS", 51), ("D7B", 6), ("PPC", 84), ("FE1", 0)])
def test_file_bulk_estratti_dalla_pagina(code, attesi):
    assert len(load(code).files) == attesi


def test_file_bulk_con_anno_e_url_assoluto():
    files = {f.label: f for f in load("RCS").files}
    item = files["Dati_RCS_cittadinanza_2025.zip"]
    # L'href è relativo (`../data/...`): va reso assoluto o il download non parte.
    assert item.url == "https://demo.istat.it/data/rcs/Dati_RCS_cittadinanza_2025.zip"
    assert item.year == "2025"
    # La descrizione viene dalla riga della tabella, ed è ciò che rende il file scegliibile.
    assert item.description == "Dati per Paese di cittadinanza, anno 2025"
    # L'archivio dell'intera serie non ha anno: non va confuso con quelli annuali.
    assert files["Dati_RCS.zip"].year is None
