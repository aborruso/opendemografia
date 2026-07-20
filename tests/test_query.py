"""Test di costruzione del POST, validazione e decodifica. Nessuna rete."""

import json
from pathlib import Path

import pytest

from opendemografia import decode, query
from opendemografia.base import DemoError
from opendemografia.forms import parse_table_page

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def rcs():
    return parse_table_page((FIXTURES / "RCS.html").read_text("utf-8"), "RCS")


@pytest.fixture
def risposta():
    return json.loads((FIXTURES / "rpccerca_RCS_velletri_2025.json").read_text("utf-8"))


def test_payload_identico_a_quello_del_browser(rcs):
    """Il corpo generato deve coincidere con il POST catturato dal browser reale."""
    catturato = (
        "a=2025&cittadinanza=9999&ripartizione=3&regione=12&provincia=058&comune=058111"
        "&hid-i=RCS&hid-a=2025&hid-l=it&hid-cat=RCS&hid-dati=dati-form-0&hid-tavola=tavola-form-0"
    )
    atteso = dict(pair.split("=") for pair in catturato.split("&"))
    costruito = query.build_payload(
        rcs.query(0),
        {"a": "2025", "cittadinanza": "9999", "ripartizione": "3",
         "regione": "12", "provincia": "058", "comune": "058111"},
    )
    assert costruito == atteso


def test_parametro_sconosciuto_elenca_i_validi(rcs):
    with pytest.raises(DemoError) as exc:
        query.build_payload(rcs.query(0), {"citizenship": "9999"})
    assert "cittadinanza" in str(exc.value)


def test_valore_fuori_dominio_mostra_esempi(rcs):
    with pytest.raises(DemoError) as exc:
        query.build_payload(rcs.query(0), {"a": "1899"})
    assert "2025" in str(exc.value)


def test_default_inviati_come_farebbe_il_browser(rcs):
    payload = query.build_payload(rcs.query(0), {})
    assert payload["a"] == "2025"
    assert payload["cittadinanza"] == "9999"
    # Le select a cascata sono vuote: non hanno default da inviare.
    assert "comune" not in payload


def test_query_inesistente(rcs):
    with pytest.raises(DemoError) as exc:
        query.run(rcs, 9, {})
    assert "0, 1" in str(exc.value)


def test_action_non_supportata():
    cdq = parse_table_page((FIXTURES / "CDQ.html").read_text("utf-8"), "CDQ")
    with pytest.raises(DemoError) as exc:
        query.run(cdq, 0, {})
    assert "cdq.php" in str(exc.value)


def test_query_ampia_riconosciuta(rcs):
    assert query.is_broad(rcs.query(0), {"a": "2025"}) is True
    assert query.is_broad(rcs.query(0), {"comune": "058111"}) is False


def test_decodifica_scarta_le_colonne_interne(risposta):
    righe = decode.decode_rows(risposta)
    assert len(righe) == 106
    assert "ordine" not in righe[0] and "gerarchia" not in righe[0]
    assert righe[0]["denominazione"] == "Italia"
    assert righe[0]["totale"] == 47612


def test_decodifica_guidata_dai_targets_della_risposta():
    """Quali colonne decodificare lo dice la risposta, non una mappa per-tavola."""
    payload = {
        "datatable": {
            "columns": [{"data": "sesso", "title": "Sesso"}, {"data": "eta", "title": "Età"},
                        {"data": "mese", "title": "Mese"}, {"data": "tipo", "title": "Tipo"}],
            "data": [{"sesso": 1, "eta": 999, "mese": 3, "tipo": 7}],
            "targets": {"targets_num_sex": [0], "targets_num_age": [1], "targets_num_mese": [2],
                        "targets_num_custom": [3], "targets_num_custom_decode": {"7": "Rito civile"}},
        }
    }
    riga = decode.decode_rows(payload)[0]
    assert riga == {"sesso": "Maschi", "eta": "Totale", "mese": "Marzo", "tipo": "Rito civile"}

    inglese = decode.decode_rows(payload, lang="en")[0]
    assert inglese["sesso"] == "Males" and inglese["mese"] == "March"


def test_codice_ignoto_resta_tale():
    payload = {"datatable": {"columns": [{"data": "sesso", "title": "Sesso"}],
                             "data": [{"sesso": 42}], "targets": {"targets_num_sex": [0]}}}
    assert decode.decode_rows(payload)[0]["sesso"] == 42


def test_caption_ripulita(risposta):
    testo = decode.caption(risposta)
    assert "<br>" not in testo and "\n" not in testo
    assert "Velletri" in testo
