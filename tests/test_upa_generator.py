import json
from pathlib import Path

import pytest
from lxml import etree

from upa_generator import (
    UpaBuildError, UpaValidationError, UpaXmlBuilder, elfproef_ok, generate_sample, latest_year,
)

EXAMPLES = Path(__file__).parent.parent / "examples"
JAAR = latest_year()   # de tests draaien op het nieuwste jaar (de standaard)
NS = {"u": f"http://www.pensioenfederatie.nl/uniformePensioenAangifte/{JAAR}/01"}


@pytest.fixture(scope="module")
def builder():
    return UpaXmlBuilder()


@pytest.mark.parametrize("periode", range(1, 13))
def test_sample_mnd_all_periods_valid(builder, periode):
    builder.build(generate_sample(werknemers=10, tijdvak_code="MND", periode=periode, seed=periode))


@pytest.mark.parametrize("periode", range(1, 14))
def test_sample_vwk_all_periods_valid(builder, periode):
    builder.build(generate_sample(werknemers=10, tijdvak_code="VWK", periode=periode, seed=periode))


def test_totals_match_individual_data(builder):
    tree = builder.build(generate_sample(werknemers=30, seed=1))
    for tot in tree.findall(".//u:TotaalRegelingen", NS):
        knmrk = tot.findtext("u:RegKnmrk", namespaces=NS)
        regs = [r for r in tree.findall(".//u:RegelingGegevens", NS)
                if r.findtext("u:RegKnmrk", namespaces=NS) == knmrk]
        premie = sum(float(r.findtext("u:PremieTot", namespaces=NS)) for r in regs)
        assert float(tot.findtext("u:TotPremieReg", namespaces=NS)) == pytest.approx(premie)
        assert int(tot.findtext("u:TotIkvReg", namespaces=NS)) == len(regs)


def test_bsn_and_lhnr_pass_elfproef(builder):
    tree = builder.build(generate_sample(werknemers=20, seed=3))
    for bsn in tree.findall(".//u:SofiNr", NS):
        assert elfproef_ok(bsn.text)
    assert elfproef_ok(tree.findtext(".//u:LhNr", namespaces=NS)[:9])


def test_key_order_does_not_matter(builder):
    data = generate_sample(werknemers=1, seed=5)
    data["Bericht"] = dict(reversed(list(data["Bericht"].items())))
    builder.build(data)


def test_unknown_key_raises(builder):
    data = generate_sample(werknemers=1, seed=5)
    data["Bericht"]["Onbekend"] = "x"
    with pytest.raises(UpaBuildError, match="Onbekend"):
        builder.build(data)


def test_invalid_value_raises(builder):
    data = generate_sample(werknemers=1, seed=5)
    data["AdministratieveEenheid"]["TijdvakAangifte"]["DatAanvTv"] = f"{JAAR}-01-02"
    with pytest.raises(UpaValidationError):
        builder.build(data)


@pytest.mark.parametrize("name", ["sample_input.json", "correctie_input.json"])
def test_example_json_files(name):
    # de voorbeelden in examples/ zijn gegevens van 2026
    UpaXmlBuilder(year=2026).build(json.loads((EXAMPLES / name).read_text("utf-8")))


@pytest.mark.parametrize("code,aantal", [("MND", 12), ("VWK", 13)])
def test_year_all_periods_valid_and_consistent(builder, code, aantal):
    from upa_generator import generate_year
    reeks = generate_year(werknemers=40, tijdvak_code=code, seed=11)
    assert len(reeks) == aantal
    bsn_per_numiv = {}
    lhnrs = set()
    for tv, data in reeks:
        builder.build(data)
        ae = data["AdministratieveEenheid"]
        lhnrs.add(ae["LhNr"])
        for ikv in ae["TijdvakAangifte"]["VolledigeAangifte"]["InkomstenverhoudingInitieel"]:
            bsn = ikv["NatuurlijkPersoon"]["SofiNr"]
            assert bsn_per_numiv.setdefault(ikv["NumIV"], bsn) == bsn   # elk tijdvak dezelfde persoon
            assert ikv["DatAanv"] <= tv.eind
            if ikv.get("DatEind"):
                assert tv.start <= ikv["DatEind"] <= tv.eind
    assert len(lhnrs) == 1
    # opeenvolgende tijdvakken sluiten zonder gaten op elkaar aan
    for (a, _), (b, _) in zip(reeks, reeks[1:]):
        assert (b.start - a.eind).days == 1


def test_uses_official_test_bsns(builder):
    from upa_generator import generate_year, load_testnummers
    pools = load_testnummers()
    reeks, staf = generate_year(werknemers=50, seed=4, return_werknemers=True)
    bsns = [w.bsn for w in staf]
    assert len(set(bsns)) == 50 and set(bsns) <= set(pools.bsn)
    assert not hasattr(staf[0], "a_nummer")
    tree = builder.build(reeks[0][1])
    assert {e.text for e in tree.findall(".//u:SofiNr", NS)} <= set(pools.bsn)


def test_random_bsn_option(builder):
    data = generate_sample(werknemers=5, seed=4, random_bsn=True)
    builder.build(data)


def test_too_many_employees_for_pool():
    with pytest.raises(ValueError, match="test-BSN"):
        generate_sample(werknemers=10_000)


@pytest.mark.parametrize("code,actueel,n_corr", [("MND", None, 11), ("VWK", None, 12), ("MND", 6, 5), ("MND", 1, 0)])
def test_een_bestand_volledig_plus_correcties(builder, code, actueel, n_corr):
    from upa_generator import combineer_tot_een_bericht, generate_year
    reeks = generate_year(werknemers=15, tijdvak_code=code, seed=8)
    tree = builder.build(combineer_tot_een_bericht(reeks, actueel))
    assert len(tree.findall(".//u:TijdvakAangifte", NS)) == 1
    corr = tree.findall(".//u:TijdvakCorrectie", NS)
    assert len(corr) == n_corr
    starts = [c.findtext("u:DatAanvTv", namespaces=NS) for c in corr]
    assert starts == [tv.start.isoformat() for tv, _ in reeks[:n_corr]]


def test_buitenlandse_werknemers(builder):
    from upa_generator import generate_year
    from upa_generator.buitenland import LANDEN
    reeks, staf = generate_year(werknemers=40, seed=12, buitenland_pct=0.1, return_werknemers=True)
    buitenland = [w for w in staf if w.woont_in_buitenland]
    assert len(buitenland) == 4
    for w in buitenland:
        assert w.nat == LANDEN[w.land]["nat"] and w.nat != "0001"
        assert w.adres["LandCd"] == w.land
    tree = builder.build(reeks[0][1])
    for np_ in tree.findall(".//u:NatuurlijkPersoon", NS):
        nat = np_.findtext("u:Nat", namespaces=NS)
        assert (np_.find("u:AdresBuitenland", NS) is not None) == (nat != "0001")
        assert (np_.find("u:AdresBinnenland", NS) is not None) == (nat == "0001")


def test_alle_landen_valid(builder):
    # 100% buitenland over veel werknemers dekt elk land en elk adresformaat
    builder.build(generate_sample(werknemers=200, seed=2, buitenland_pct=1.0))


def test_landen_filter_and_zero_pct():
    _, staf = generate_sample(werknemers=20, seed=1, buitenland_pct=0.5, landen=["BE"], return_werknemers=True)
    assert {w.land for w in staf} == {None, "BE"}
    _, staf = generate_sample(werknemers=20, seed=1, buitenland_pct=0, return_werknemers=True)
    assert all(w.land is None for w in staf)
