"""Faker-gegevens: lengtes volgens de XSD, formaten, reproduceerbaarheid."""
import random
import re

import pytest

from upa_generator import UpaXmlBuilder, generate_sample, generate_year, load_schema
from upa_generator.buitenland import LANDEN
from upa_generator.nepdata import NepData, _splits_voorvoegsel, _voorletters


@pytest.mark.parametrize("naam,verwacht", [
    ("van der Sloot", ("van der", "Sloot")),
    ("de Vries", ("de", "Vries")),
    ("van 't Hek", ("van 't", "Hek")),
    ("Jansen", (None, "Jansen")),
    ("Van Damme", (None, "Van Damme")),
])
def test_splits_voorvoegsel(naam, verwacht):
    assert _splits_voorvoegsel(naam) == verwacht


def test_voorletters():
    assert _voorletters("Jan Willem", 6) == "JW"
    assert _voorletters("Anne-Marie Sophie", 6) == "AMS"
    assert _voorletters("A B C D E F G H", 6) == "ABCDEF"


@pytest.mark.parametrize("jaar", [2020, 2026])
def test_lengtes_en_formaten_volgens_xsd(jaar):
    schema = load_schema(year=jaar)
    nep = NepData(random.Random(1), schema)
    for _ in range(150):
        p = nep.persoon(random.choice([1, 2]))
        a = p["adres"]
        assert re.fullmatch(r"[1-9][0-9]{3}[A-Z]{2}", a["Pc"])
        assert len(a["Str"]) <= schema.max_lengte("AdresBinnenland/Str")
        assert len(a["Woonpl"]) <= schema.max_lengte("AdresBinnenland/Woonpl")
        assert isinstance(a["HuisNr"], int) and 0 < a["HuisNr"] < 100_000
        assert 1 <= len(p["voorl"]) <= schema.max_lengte("Voorl")
        assert p["voorv"] is None or len(p["voorv"]) <= schema.max_lengte("Voorv")
    for land in LANDEN:
        for _ in range(30):
            p = nep.persoon(1, land)
            assert p["nat"] == LANDEN[land]["nat"] and p["land"] == land and p["voorv"] is None
            for veld in ("Str", "HuisNr", "Pc", "Woonpl", "Reg"):
                assert len(p["adres"][veld]) <= schema.max_lengte(f"AdresBuitenland/{veld}"), (land, veld)
            assert p["adres"]["LandCd"] == land
    tel = nep.telefoonnummer()
    assert re.fullmatch(r"0\d{9}", tel)
    assert len(nep.contactpersoon()) <= schema.max_lengte("ContPers")


def test_reproduceerbaar_met_seed():
    assert generate_sample(werknemers=20, seed=9) == generate_sample(werknemers=20, seed=9)
    assert generate_sample(werknemers=20, seed=9) != generate_sample(werknemers=20, seed=10)


def test_werkgever_en_contact_van_faker_en_overschrijfbaar():
    d = generate_sample(werknemers=1, seed=1)
    assert d["AdministratieveEenheid"]["NmIP"] and d["Bericht"]["ContPers"]
    assert re.fullmatch(r"0\d{9}", d["Bericht"]["TelNr"])
    d = generate_sample(werknemers=1, seed=1, werkgever="Mijn Werkgever B.V.")
    assert d["AdministratieveEenheid"]["NmIP"] == "Mijn Werkgever B.V."


def test_jaar_zelfde_werkgever_en_personen_in_elk_tijdvak():
    reeks = generate_year(werknemers=10, seed=4)
    assert len({d["AdministratieveEenheid"]["NmIP"] for _, d in reeks}) == 1
    assert len({d["Bericht"]["ContPers"] for _, d in reeks}) == 1


def test_veel_buitenlanders_alle_jaren_geldig():
    for jaar in (2020, 2023, 2026):
        UpaXmlBuilder(year=jaar).build(generate_sample(werknemers=150, seed=jaar, buitenland_pct=1.0, jaar=jaar))
