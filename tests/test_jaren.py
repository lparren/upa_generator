"""Ondersteuning voor meerdere jaren: één XSD per UPA-jaar in ./xsd, elk met een eigen namespace."""
import datetime as dt
import json

import pytest
from lxml import etree

from upa_generator import (
    UpaBuildError, UpaValidationError, UpaXmlBuilder, available_years, builder_for_document,
    combineer_tot_een_bericht, generate_sample, generate_year, latest_year, load_schema, tijdvak,
)
from upa_generator.__main__ import _json_default, main
from upa_generator.testdata import _vierweken_starts

JAREN = available_years()


def ns(year):
    return f"http://www.pensioenfederatie.nl/uniformePensioenAangifte/{year}/01"


def test_years_found():
    assert {2020, 2021, 2022, 2023, 2024, 2025, 2026, 2027} <= set(JAREN)
    assert latest_year() == max(JAREN)


@pytest.mark.parametrize("jaar", JAREN)
def test_namespace_and_year_from_xsd(jaar):
    s = load_schema(year=jaar)
    assert s.year == jaar and s.namespace == ns(jaar)


@pytest.mark.parametrize("jaar", JAREN)
@pytest.mark.parametrize("code,n", [("MND", 12), ("VWK", 13)])
def test_year_generation_valid_with_correct_namespace(jaar, code, n):
    b = UpaXmlBuilder(year=jaar)
    reeks = generate_year(werknemers=25, tijdvak_code=code, seed=jaar, jaar=jaar, buitenland_pct=0.3)
    assert len(reeks) == n
    for tv, data in reeks:
        assert tv.start.year == jaar and tv.eind.year == jaar
        tree = b.build(data)
        assert etree.QName(tree.getroot()).namespace == ns(jaar)
        # elk element staat in de namespace van dat jaar
        assert {etree.QName(e).namespace for e in tree.iter()} == {ns(jaar)}
    b.build(combineer_tot_een_bericht(reeks))


# Elementen die maar in sommige jaren bestaan; de generator moet elke XSD volgen.
@pytest.mark.parametrize("element,present_in", [
    ("ExtrSal", {2020, 2021}),
    ("OpgRchtExtrSal", {2020, 2021}),
    # "vanaf jaar X" = X t/m het nieuwste jaar, zodat een nieuwe XSD geen testwijziging vraagt
    ("OpnAvwb", set(range(2022, max(JAREN) + 1))),
    ("IndEindDln", set(range(2022, max(JAREN) + 1))),
    ("IndGenReg", set(range(2023, max(JAREN) + 1))),
    ("TotPersReg", set(range(2024, max(JAREN) + 1))),
])
def test_year_specific_elements(element, present_in):
    for jaar in JAREN:
        tree = UpaXmlBuilder(year=jaar).build(generate_sample(werknemers=3, seed=1, jaar=jaar))
        found = tree.find(f".//{{{ns(jaar)}}}{element}") is not None
        assert found == (jaar in present_in), f"{element} in {jaar}"


def test_decimals_from_xsd_facets_all_years():
    for jaar in JAREN:
        tree = UpaXmlBuilder(year=jaar).build(generate_sample(werknemers=2, seed=1, jaar=jaar))
        assert "." in tree.findtext(f".//{{{ns(jaar)}}}LnUBruto")
        assert len(tree.findtext(f".//{{{ns(jaar)}}}LnUBruto").split(".")[1]) == 2


JAREN_MET_CODELIJST = [j for j in JAREN if load_schema(year=j).enumeration("DatAanvTv")]


def test_codelijst_jaren():
    assert {2026, 2027} <= set(JAREN_MET_CODELIJST)


@pytest.mark.parametrize("jaar", JAREN_MET_CODELIJST)
def test_vierweken_rule_matches_code_list(jaar):
    """De codelijst is MND en VWK samen: elke MND- en VWK-grens staat erin, en verder niets."""
    s = load_schema(year=jaar)
    vwk = [tijdvak("VWK", n, jaar) for n in range(1, 14)]
    mnd = [tijdvak("MND", n, jaar) for n in range(1, 13)]
    assert [tv.start for tv in vwk] == _vierweken_starts(jaar)
    assert set(s.enumeration("DatAanvTv")) == {tv.start.isoformat() for tv in vwk + mnd}
    assert set(s.enumeration("DatEindTv")) == {tv.eind.isoformat() for tv in vwk + mnd}


def test_vwk_2027_grenzen_op_de_eerste_van_de_maand():
    # In 2027 begint ISO-week 5 op 1 februari en week 9 op 1 maart.
    assert tijdvak("VWK", 1, 2027).eind == dt.date(2027, 1, 31)
    assert tijdvak("VWK", 2, 2027).start == dt.date(2027, 2, 1)
    assert tijdvak("VWK", 3, 2027).start == dt.date(2027, 3, 1)
    assert tijdvak("VWK", 13, 2027).start == dt.date(2027, 12, 6)


def _sample_met_verlof(jaar, verlof):
    data = generate_sample(werknemers=1, seed=1, jaar=jaar)
    ikv = data["AdministratieveEenheid"]["TijdvakAangifte"]["VolledigeAangifte"]["InkomstenverhoudingInitieel"][0]
    ikv["Werknemersgegevens"]["Verlof"] = [dict(verlof)]
    return data


def test_verlof_2027_keuze_uren_of_percentage():
    """2027: Verlof bevat precies één van UrenVerl/PercVerl (in 2026: hoogstens één)."""
    b26, b27 = UpaXmlBuilder(year=2026), UpaXmlBuilder(year=2027)
    for verlof, geldig_2026, geldig_2027 in [
        ({"CdSrtVerl": "OSP"}, True, False),
        ({"CdSrtVerl": "OSP", "UrenVerl": "8.00"}, True, True),
        ({"CdSrtVerl": "OSP", "PercVerl": "50.00"}, True, True),
        ({"CdSrtVerl": "OSP", "UrenVerl": "8.00", "PercVerl": "50.00"}, False, False),
    ]:
        for b, geldig in ((b26, geldig_2026), (b27, geldig_2027)):
            data = _sample_met_verlof(b.year, verlof)
            if geldig:
                b.build(data)
            else:
                with pytest.raises((UpaValidationError, UpaBuildError)):
                    b.build(data)


def test_cli_build_kiest_jaar_uit_invoer(tmp_path, capsys):
    """Zonder --jaar bouwt `build` een JSON-bestand met het jaar van DatAanvTv."""
    for jaar in (2025, 2026, 2027):
        invoer = tmp_path / f"in_{jaar}.json"
        invoer.write_text(json.dumps(generate_sample(werknemers=2, seed=1, jaar=jaar), default=_json_default), "utf-8")
        assert main(["build", str(invoer), "-o", str(tmp_path / str(jaar))]) == 0
        assert f"UPA {jaar}" in capsys.readouterr().out
        out = _enige_xml(tmp_path / str(jaar))
        assert etree.QName(etree.parse(str(out)).getroot()).namespace == ns(jaar)


@pytest.mark.parametrize("jaar", range(2020, 2031))
def test_vierweken_periods_cover_year(jaar):
    tvs = [tijdvak("VWK", n, jaar) for n in range(1, 14)]
    assert tvs[0].start == dt.date(jaar, 1, 1) and tvs[-1].eind == dt.date(jaar, 12, 31)
    for a, b in zip(tvs, tvs[1:]):
        assert (b.start - a.eind).days == 1 and b.start.weekday() == 0
    # tijdvak 2..12 is precies 4 weken; 1 en 13 vangen de gedeeltelijke weken op
    assert all((tv.eind - tv.start).days + 1 == 28 for tv in tvs[1:12])
    assert all(25 <= (tv.eind - tv.start).days + 1 <= 35 for tv in (tvs[0], tvs[-1]))


def test_validate_rejects_other_years_namespace():
    data = generate_sample(werknemers=1, seed=1, jaar=2024)
    xml = UpaXmlBuilder(year=2024).to_bytes(data)
    with pytest.raises(UpaValidationError, match="2025"):
        UpaXmlBuilder(year=2025).validate(xml)
    assert builder_for_document(xml).year == 2024


def test_build_strict_per_year_and_fit():
    data = generate_sample(werknemers=1, seed=1, jaar=2020)
    with pytest.raises(UpaBuildError, match="ExtrSal"):
        UpaXmlBuilder(year=2022).build(data, validate=False)
    fitted, dropped = UpaXmlBuilder(year=2022).fit(data)
    assert any(d.endswith("/ExtrSal") for d in dropped)
    UpaXmlBuilder(year=2022).build(fitted, validate=False)


def test_unknown_year(tmp_path):
    with pytest.raises(FileNotFoundError):
        generate_sample(jaar=1999)
    # alleen een response-XSD voor een jaar: duidelijke melding dat een request-XSD nodig is
    (tmp_path / "upa_2019_response.xsd").write_text("<x/>")
    from upa_generator import xsd_for_year
    with pytest.raises(FileNotFoundError, match="response"):
        xsd_for_year(2019, tmp_path)


def _enige_xml(map_):
    bestanden = sorted(map_.glob("*.xml"))
    assert len(bestanden) == 1, bestanden
    return bestanden[0]


def test_cli_jaar_and_autodetect(tmp_path, capsys):
    assert main(["--jaar", "2022", "sample", "-o", str(tmp_path), "--werknemers", "2", "--seed", "1"]) == 0
    out = _enige_xml(tmp_path)
    assert etree.QName(etree.parse(str(out)).getroot()).namespace == ns(2022)
    assert main(["validate", str(out)]) == 0
    assert "UPA 2022" in capsys.readouterr().out
    assert main(["--jaar", "2026", "validate", str(out)]) == 1
    assert main(["--jaar", "1999", "sample", "-o", str(tmp_path / "x")]) == 1
    assert main(["jaren"]) == 0


def test_cli_jaar_optie_na_subcommando(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert main(["sample", "-o", str(a), "--werknemers", "2", "--seed", "1", "--jaar", "2022"]) == 0
    assert etree.QName(etree.parse(str(_enige_xml(a))).getroot()).namespace == ns(2022)
    # optie vóór het subcommando blijft gelden als hij erna ontbreekt
    assert main(["--jaar", "2023", "sample", "-o", str(b), "--werknemers", "2"]) == 0
    out = _enige_xml(b)
    assert etree.QName(etree.parse(str(out)).getroot()).namespace == ns(2023)
    assert main(["--jaar", "2026", "validate", str(out), "--jaar", "2023"]) == 0


def test_cli_jaar_een_bestand(tmp_path):
    assert main(["--jaar", "2023", "jaar", "-o", str(tmp_path), "--werknemers", "5",
                 "--seed", "2", "--een-bestand"]) == 0
    naam = _enige_xml(tmp_path).name
    assert naam.startswith("UPA_") and naam.endswith("-plus-11-correcties_UPA.xml")


@pytest.mark.parametrize("jaar", JAREN)
@pytest.mark.parametrize("code,n", [("MND", 12), ("VWK", 13)])
def test_alleen_correcties(jaar, code, n):
    reeks = generate_year(werknemers=8, tijdvak_code=code, seed=jaar, jaar=jaar)
    data = combineer_tot_een_bericht(reeks, alleen_correcties=True)
    ae = data["AdministratieveEenheid"]
    assert "TijdvakAangifte" not in ae
    corr = ae["TijdvakCorrectie"]
    assert len(corr) == n
    assert [c["DatAanvTv"] for c in corr] == [tv.start for tv, _ in reeks]
    tree = UpaXmlBuilder(year=jaar).build(data)
    assert tree.find(f".//{{{ns(jaar)}}}TijdvakAangifte") is None
    # met actueel: tijdvak 1 t/m actueel
    assert len(combineer_tot_een_bericht(reeks, 4, alleen_correcties=True)["AdministratieveEenheid"]["TijdvakCorrectie"]) == 4


def test_cli_alleen_correcties(tmp_path):
    assert main(["jaar", "-o", str(tmp_path), "--tijdvak", "VWK", "--werknemers", "4", "--seed", "1",
                 "--alleen-correcties", "--jaar", "2025"]) == 0
    naam = _enige_xml(tmp_path).name
    assert naam.endswith("_correcties-VWK20250101-tm-20251201_UPA.xml"), naam
    tree = etree.parse(str(tmp_path / naam))
    assert len(tree.findall(f".//{{{ns(2025)}}}TijdvakCorrectie")) == 13
    assert main(["validate", str(tmp_path / naam)]) == 0
