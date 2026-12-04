"""Bestandsnamen: UPA_<LhNr>_<IdBer>_<DatTdAanm>_<VrijeTekst>_UPA.xml"""
import json
import re

import pytest

from upa_generator import (
    UpaXmlBuilder, combineer_tot_een_bericht, generate_sample, generate_year, latest_year, maak_bestandsnaam,
)
from upa_generator.__main__ import main
from upa_generator.bestandsnaam import MAX_LENGTE, datum_tijd, schoon

JAAR = latest_year()
PATROON = re.compile(r"^UPA_(\w+?)_([^_\s]+)_(\d{8}_\d{8})_([^_\s]+)_UPA\.xml$")


@pytest.mark.parametrize("waarde,verwacht", [
    ("2026-01-05T09:00:00", "20260105_09000000"),
    ("2026-01-05T09:07:03.456", "20260105_09070345"),
    ("2026-01-05T09:07:03.4", "20260105_09070340"),
    ("2026-01-05T09:07:03+01:00", "20260105_09070300"),   # tijdzone weggelaten
    ("2026-01-05T09:07:03Z", "20260105_09070300"),
])
def test_datum_tijd(waarde, verwacht):
    assert datum_tijd(waarde) == verwacht


def test_schoon():
    assert schoon("Test bestand  voor_Leon / maart?") == "Test-bestand-voor-Leon-maart"
    assert " " not in schoon("a b\tc\nd")


def test_naam_uit_bericht_en_standaard_omschrijving():
    data = generate_sample(werknemers=2, seed=1, periode=3, loonheffingennummer="123456782L01")
    tree = UpaXmlBuilder().build(data)
    naam = maak_bestandsnaam(tree)
    m = PATROON.match(naam)
    assert m, naam
    assert m.group(1) == "123456782L01"
    assert m.group(2) == data["Bericht"]["IdBer"]
    assert m.group(3) == data["Bericht"]["DatTdAanm"].strftime("%Y%m%d_%H%M%S") + "00"
    assert m.group(4) == f"MND{JAAR}0301"


def test_eigen_omschrijving_zonder_spaties():
    tree = UpaXmlBuilder().build(generate_sample(werknemers=1, seed=1))
    naam = maak_bestandsnaam(tree, "Test maart voor_acceptatie")
    assert naam.endswith("_Test-maart-voor-acceptatie_UPA.xml") and " " not in naam


def test_max_1000_tekens():
    tree = UpaXmlBuilder().build(generate_sample(werknemers=1, seed=1))
    naam = maak_bestandsnaam(tree, "x" * 5000)
    assert len(naam) == MAX_LENGTE and naam.endswith("_UPA.xml")


def test_omschrijving_met_correcties():
    tree = UpaXmlBuilder().build(combineer_tot_een_bericht(generate_year(werknemers=3, seed=1)))
    assert maak_bestandsnaam(tree).endswith(f"_MND{JAAR}1201-plus-11-correcties_UPA.xml")


def test_cli_sample_build_jaar(tmp_path):
    assert main(["sample", "-o", str(tmp_path / "s"), "--seed", "1", "--omschrijving", "mijn test"]) == 0
    [s] = (tmp_path / "s").glob("*.xml")
    assert s.name.endswith("_mijn-test_UPA.xml") and PATROON.match(s.name)

    assert main(["jaar", "-o", str(tmp_path / "j"), "--seed", "1", "--werknemers", "3", "--json"]) == 0
    xmls = sorted((tmp_path / "j").glob("*.xml"))
    assert len(xmls) == 12 and all(PATROON.match(p.name) for p in xmls)
    assert len(list((tmp_path / "j").glob("UPA_*_UPA.json"))) == 12

    assert main(["build", "examples/correctie_input.json", "-o", str(tmp_path / "b")]) == 0
    [b] = (tmp_path / "b").glob("*.xml")
    assert PATROON.match(b.name) and "correctie" in b.name

    # -o met een .xml-bestandsnaam geeft een duidelijke fout
    assert main(["sample", "-o", str(tmp_path / "x.xml")]) == 1
