"""Genereer realistische, schema-geldige synthetische UPA-data (om te testen).

Alle personen en bedragen zijn fictief. BSN's komen uit de officiële test-BSN-lijst
van RvIG (zie testnummers.py). Met ``random_bsn=True`` worden in plaats daarvan
willekeurige nummers gebruikt die aan de elfproef voldoen. Het loonheffingennummer
is een willekeurig nummer dat aan de elfproef voldoet. Codewaarden (SrtIV, LbTab, ...)
zijn plausibele standaardwaarden en zeggen niets over een echt dienstverband.

Meerdere UPA-jaren: de generator vult de elementen van alle ondersteunde jaren
samen (bijv. ``ExtrSal``, dat alleen in 2020-2021 bestaat, en ``OpnAvwb`` en
``IndGenReg``, die later zijn toegevoegd) en verwijdert daarna alles wat niet in
de XSD van het gekozen jaar staat (:meth:`UpaSchema.prune`). Elementvolgorde,
decimalen, namespace en validatie komen allemaal uit de XSD van dat jaar.
"""
from __future__ import annotations

import calendar
import datetime as dt
import random
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from .schema import UpaSchema, available_years, load_schema
from .buitenland import LANDEN, NAT_NEDERLANDSE, buitenlandse_persoon, kies_land
from .testnummers import load_testnummers

TWO = Decimal("0.01")


def _r(x) -> Decimal:
    return Decimal(str(x)).quantize(TWO, rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------- nummers
def elfproef_ok(number: str) -> bool:
    """Elfproef voor BSN/RSIN: gewichten 9..2 en -1 voor het laatste cijfer."""
    if len(number) != 9 or not number.isdigit() or number == "000000000":
        return False
    weights = [9, 8, 7, 6, 5, 4, 3, 2, -1]
    return sum(int(d) * w for d, w in zip(number, weights)) % 11 == 0


def random_elfproef_number(rng: random.Random) -> str:
    while True:
        first8 = f"{rng.randint(10_000_000, 99_999_999)}"
        total = sum(int(d) * w for d, w in zip(first8, [9, 8, 7, 6, 5, 4, 3, 2]))
        last = total % 11
        if last < 10:
            candidate = first8 + str(last)
            if elfproef_ok(candidate):
                return candidate


def random_loonheffingennummer(rng: random.Random, subnr: int = 1) -> str:
    return f"{random_elfproef_number(rng)}L{subnr:02d}"


# ------------------------------------------------------------------- tijdvakken
@dataclass(frozen=True)
class Tijdvak:
    code: str          # MND of VWK
    nummer: int
    start: dt.date
    eind: dt.date


def schema_year(xsd_path=None, jaar: int | None = None) -> int:
    """UPA-jaar van een XSD (uit de namespace)."""
    return load_schema(xsd_path, jaar).year


def _vierweken_starts(year: int) -> list[dt.date]:
    """Begindatums van de 13 vierwekentijdvakken (VWK) van ``year``.

    Tijdvak 1 loopt van 1 januari tot en met de zondag van ISO-week 4;
    tijdvak n (2..13) begint op de maandag van ISO-week 4(n-1)+1; tijdvak 13 eindigt
    op 31 december (en beslaat in een jaar met 53 weken dus 5 weken). Dit komt
    overeen met de codelijst DatAanvTv in de XSD van 2026 en wordt gebruikt voor
    jaren waarvan de XSD geen codelijst heeft (2025 en eerder).
    """
    return [dt.date(year, 1, 1)] + [dt.date.fromisocalendar(year, 4 * n + 1, 1) for n in range(1, 13)]


def tijdvak(code: str, nummer: int, year: int, xsd_path=None) -> Tijdvak:
    """MND: maand 1-12. VWK: vierwekentijdvak 1-13 (het eerste en laatste zijn onregelmatig)."""
    code = code.upper()
    if code == "MND":
        if not 1 <= nummer <= 12:
            raise ValueError("MND-periode moet 1..12 zijn")
        last = calendar.monthrange(year, nummer)[1]
        return Tijdvak(code, nummer, dt.date(year, nummer, 1), dt.date(year, nummer, last))
    if code == "VWK":
        if not 1 <= nummer <= 13:
            raise ValueError("VWK-periode moet 1..13 zijn")
        starts = _vierweken_starts(year)
        # Sinds 2026 noemt de XSD de toegestane DatAanvTv-waarden: gebruik die
        # (de vierwekenstarts zijn de waarden die niet op de 1e van een maand vallen).
        if xsd_path:
            schema = load_schema(xsd_path)
        else:
            schema = load_schema(year=year) if year in available_years() else None
        enum = schema.enumeration("DatAanvTv") if schema else []
        if enum and schema.year == year:
            starts = sorted(
                dt.date.fromisoformat(v) for v in enum
                if dt.date.fromisoformat(v).day != 1 or v.endswith("-01-01")
            )
        start = starts[nummer - 1]
        eind = starts[nummer] - dt.timedelta(days=1) if nummer < 13 else dt.date(year, 12, 31)
        return Tijdvak(code, nummer, start, eind)
    raise ValueError("tijdvakcode moet MND of VWK zijn")


# ------------------------------------------------------------ fictieve personen
_ACHTERNAMEN = [
    ("", "Jansen"), ("de", "Vries"), ("van den", "Berg"), ("", "Bakker"), ("van", "Dijk"),
    ("", "Visser"), ("", "Smit"), ("", "Meijer"), ("de", "Boer"), ("", "Mulder"),
    ("de", "Groot"), ("", "Bos"), ("", "Vos"), ("", "Peters"), ("", "Hendriks"),
    ("van", "Leeuwen"), ("", "Dekker"), ("", "Brouwer"), ("de", "Wit"), ("", "Dijkstra"),
]
_STRATEN = ["Kerkstraat", "Dorpsstraat", "Schoolstraat", "Molenweg", "Stationsweg",
            "Julianastraat", "Beatrixlaan", "Parallelweg", "Eikenlaan", "Industrieweg"]
_PLAATSEN = [("1011", "Amsterdam"), ("3011", "Rotterdam"), ("2511", "Den Haag"),
             ("3511", "Utrecht"), ("5611", "Eindhoven"), ("9711", "Groningen"),
             ("6811", "Arnhem"), ("8011", "Zwolle")]
_FUNCTIES = ["Medewerker administratie", "Projectleider", "Consultant", "Teamleider",
             "Software developer", "Salarisadministrateur", "Accountmanager", "Adviseur"]

DEFAULT_REGELINGEN = [
    # premie_pct = totale premie als fractie van de grondslag,
    # wkn_aandeel = deel van de premie voor rekening van de werknemer.
    {"RegKnmrk": "OPNP", "premie_pct": 0.245, "wkn_aandeel": 0.375, "franchise_jaar": 18475},
    {"RegKnmrk": "AOP", "premie_pct": 0.008, "wkn_aandeel": 0.0, "franchise_jaar": 18475},
]


def _random_date(rng: random.Random, start: dt.date, end: dt.date) -> dt.date:
    return start + dt.timedelta(days=rng.randint(0, (end - start).days))


# -------------------------------------------------------------------- generator
@dataclass
class Werknemer:
    """Vaste gegevens van een werknemer (blijven gelijk in alle tijdvakken)."""
    num_iv: int
    bsn: str
    voorl: str
    voorv: str | None
    achternaam: str
    gebdat: dt.date
    gesl: int
    dat_aanv: dt.date
    dat_eind: dt.date | None
    norm_uren: Decimal
    pt: Decimal
    jaarsalaris: Decimal
    functie: str
    adres: dict
    nat: str = NAT_NEDERLANDSE      # code uit BRP Tabel 32
    land: str | None = None         # ISO-code woonland; None = Nederland

    @property
    def woont_in_buitenland(self) -> bool:
        return self.land is not None

    def actief_in(self, tv: Tijdvak) -> bool:
        return self.dat_aanv <= tv.eind and (self.dat_eind is None or self.dat_eind >= tv.start)


def _make_werknemer(rng: random.Random, i: int, year: int,
                    aanv_van: dt.date | None, aanv_tot: dt.date,
                    eind_venster: tuple[dt.date, dt.date], kans_uit_dienst: float = 0.1,
                    bsn: str | None = None,
                    buitenland_land: str | None = None) -> Werknemer:
    voorv, achternaam = rng.choice(_ACHTERNAMEN)
    gebdat = _random_date(rng, dt.date(year - 66, 1, 1), dt.date(year - 19, 12, 31))
    eerste_werkdag = max(dt.date(gebdat.year + 19, 1, 1), dt.date(2005, 1, 1))
    van = aanv_van or min(eerste_werkdag, aanv_tot)
    dat_aanv = _random_date(rng, van, aanv_tot)
    dat_eind = None
    if rng.random() < kans_uit_dienst:
        dat_eind = _random_date(rng, max(dat_aanv, eind_venster[0]), eind_venster[1])
    norm_uren = Decimal(rng.choice([36, 38, 40]))
    pc_cijfers, woonplaats = rng.choice(_PLAATSEN)
    letters = "ABCDEFGHJKLMNPRSTVWXZ"
    adres = {
        "Str": rng.choice(_STRATEN),
        "HuisNr": rng.randint(1, 250),
        "Pc": f"{pc_cijfers}{rng.choice(letters)}{rng.choice(letters)}",
        "Woonpl": woonplaats,
    }
    nat, land = NAT_NEDERLANDSE, None
    if buitenland_land:
        bp = buitenlandse_persoon(rng, buitenland_land)
        voorv, achternaam = "", bp["achternaam"]
        nat, land, adres = bp["nat"], bp["land"], bp["adres"]
    return Werknemer(
        num_iv=i,
        bsn=bsn or random_elfproef_number(rng),
        voorl="".join(rng.choice("ABCDEFGHIJKLMNPRSTW") for _ in range(rng.randint(1, 2))),
        voorv=voorv or None,
        achternaam=achternaam,
        gebdat=gebdat,
        gesl=rng.choice([1, 2]),
        dat_aanv=dat_aanv,
        dat_eind=dat_eind,
        norm_uren=norm_uren,
        pt=Decimal(rng.choice([100, 100, 100, 90, 80, 60, 50])),
        jaarsalaris=Decimal(rng.randrange(30_000, 95_000, 500)),
        functie=rng.choice(_FUNCTIES),
        adres=adres,
        nat=nat,
        land=land,
    )


def _kies_woonlanden(rng: random.Random, aantal: int, buitenland_pct: float,
                     landen: list[str] | None) -> list[str | None]:
    """Per werknemer: None (woont in NL, Nederlandse nationaliteit) of het buitenlandse woonland."""
    if landen:
        onbekend = [l for l in landen if l not in LANDEN]
        if onbekend:
            raise ValueError(f"onbekend(e) land(en) {onbekend}; beschikbaar: {sorted(LANDEN)}")
    # Een vast aandeel (afgerond, minimaal 1 als het percentage > 0 is) op willekeurige posities.
    n = min(aantal, max(1, round(aantal * buitenland_pct))) if buitenland_pct > 0 and aantal else 0
    gekozen = set(rng.sample(range(aantal), n))
    return [kies_land(rng, landen) if i in gekozen else None for i in range(aantal)]


def _ken_bsns_toe(rng: random.Random, aantal: int, testnummers, random_bsn: bool) -> list[str | None]:
    """Kies ``aantal`` unieke BSN's uit de officiële test-BSN-lijst (None = willekeurig, met elfproef)."""
    if random_bsn:
        return [None] * aantal
    pools = load_testnummers(None if testnummers is None else str(testnummers))
    if aantal > len(pools.bsn):
        raise ValueError(f"{aantal} werknemers, maar er zijn maar {len(pools.bsn)} test-BSN's beschikbaar")
    return rng.sample(pools.bsn, aantal)


def werknemers_overzicht(staf: list[Werknemer]) -> list[dict]:
    """Regels voor een overzichtsbestand (BSN, naam, datums in/uit dienst)."""
    return [{
        "NumIV": w.num_iv,
        "PersNr": f"P{w.num_iv:06d}",
        "BSN": w.bsn,
        "Voorletters": w.voorl,
        "Voorvoegsel": w.voorv or "",
        "Achternaam": w.achternaam,
        "Geboortedatum": w.gebdat.isoformat(),
        "DatumInDienst": w.dat_aanv.isoformat(),
        "DatumUitDienst": w.dat_eind.isoformat() if w.dat_eind else "",
        "Jaarsalaris": str(w.jaarsalaris),
        "Parttime%": str(w.pt),
        "Nationaliteit": f"{w.nat} {LANDEN[w.land]['nat_oms'] if w.land else 'Nederlandse'}",
        "Woonland": w.land or "NL",
        "Woonplaats": w.adres["Woonpl"],
    } for w in staf]


def _ikv_voor_tijdvak(w: Werknemer, tv: Tijdvak, regelingen: list[dict], totals: dict) -> dict:
    """Inkomstenverhouding van één werknemer voor één tijdvak; telt op in ``totals``."""
    year = tv.start.year
    periods_per_year = 12 if tv.code == "MND" else 13
    reg_start = max(w.dat_aanv, tv.start)
    reg_eind = min(w.dat_eind or tv.eind, tv.eind)
    fractie = Decimal((reg_eind - reg_start).days + 1) / Decimal((tv.eind - tv.start).days + 1)
    pt = w.pt
    cntr_uren = _r(w.norm_uren * pt / 100)

    loon = _r(w.jaarsalaris * pt / 100 / periods_per_year * fractie)
    opgebouwd_vakgeld = _r(loon * Decimal("0.08"))
    vakgeld_uitbetaald = (
        _r(w.jaarsalaris * pt / 100 * Decimal("0.08"))
        if tv.start <= dt.date(year, 5, 31) <= tv.eind else Decimal("0.00")
    )
    uren = int((cntr_uren * 52 / periods_per_year * fractie).to_integral_value())
    loon_lb = loon + vakgeld_uitbetaald
    eindigt_in_tv = w.dat_eind is not None and w.dat_eind <= tv.eind

    reg_gegevens = []
    for reg in regelingen:
        franchise = Decimal(str(reg.get("franchise_jaar", 0)))
        pensioengevend = w.jaarsalaris * Decimal("1.08")
        grondslag_jaar = max(Decimal(0), (pensioengevend - franchise)) * pt / 100
        grondslag = _r(grondslag_jaar / periods_per_year * fractie)
        premie = _r(grondslag * Decimal(str(reg["premie_pct"])))
        premie_wkn = _r(premie * Decimal(str(reg.get("wkn_aandeel", 0))))
        regln = _r(pensioengevend * pt / 100 / periods_per_year * fractie)
        reg_gegevens.append({
            "DatAanvRegGeg": reg_start,
            "DatEindRegGeg": reg_eind,
            "IndEindDln": eindigt_in_tv,
            "RelNrAansl": reg.get("RelNrAansl"),
            "RegKnmrk": reg["RegKnmrk"],
            "RegVrnt": reg.get("RegVrnt"),
            "RegLn": regln,
            "PremieGrslg": grondslag,
            "PremieTot": premie,
            "PremieWkn": premie_wkn,
            "AantVerlUPens": Decimal(uren),
        })
        key = (reg.get("RelNrAansl"), reg["RegKnmrk"], reg.get("RegVrnt"))
        t = totals.setdefault(key, {"RegLn": Decimal(0), "Grsl": Decimal(0),
                                    "Premie": Decimal(0), "Uren": Decimal(0),
                                    "ikv": 0, "pers": set()})
        t["RegLn"] += regln
        t["Grsl"] += grondslag
        t["Premie"] += premie
        t["Uren"] += uren
        t["ikv"] += 1
        t["pers"].add(w.bsn)

    return {
        "NumIV": w.num_iv,
        "DatAanv": w.dat_aanv,
        "DatEind": w.dat_eind if eindigt_in_tv else None,
        "PersNr": f"P{w.num_iv:06d}",
        "NatuurlijkPersoon": {
            "SofiNr": w.bsn,
            "Voorl": w.voorl,
            "Voorv": w.voorv,
            "SignNm": w.achternaam,
            "Gebdat": w.gebdat,
            "Nat": w.nat,
            "Gesl": w.gesl,
            ("AdresBuitenland" if w.woont_in_buitenland else "AdresBinnenland"): dict(w.adres),
        },
        "Inkomstenperiode": [{
            "DatAanv": w.dat_aanv,
            "SrtIV": "15",
            "IndArbovOnbepTd": True,
            "LbTab": "010",
            "FuncOms": w.functie,
            "AantUNormWk": w.norm_uren,
            "AantUCntrWk": cntr_uren,
            "PtPerc": pt,
            "IndGenReg": False,
        }],
        "Werknemersgegevens": {
            "LnUBruto": loon,
            "LnLbPh": loon_lb,
            "LnSV": loon_lb,
            "LnTabBB": loon_lb,
            "VakBsl": vakgeld_uitbetaald,
            "OpgRchtVakBsl": opgebouwd_vakgeld,
            "ExtrSal": 0,           # alleen UPA 2020-2021 (daar verplicht)
            "OpgRchtExtrSal": 0,    # alleen UPA 2020-2021 (daar verplicht)
            "OpnAvwb": 0,
            "OpbAvwb": 0,
            "LnInGld": loon_lb,
            "LnOwrk": 0,
            "AantVerlU": uren,
            "Prov": 0,
            "OnrTsl": 0,
        },
        "RegelingGegevens": reg_gegevens,
    }


def _aangifte(rng: random.Random, tv: Tijdvak, werknemers: list[Werknemer], regelingen: list[dict],
              lhnr: str, relnr: str, werkgever: str, schema: UpaSchema) -> dict:
    totals: "OrderedDict[tuple, dict]" = OrderedDict()
    ikvs = [_ikv_voor_tijdvak(w, tv, regelingen, totals) for w in werknemers if w.actief_in(tv)]
    totaal_regelingen = [
        {
            "RelNrAansl": key[0],
            "RegKnmrk": key[1],
            "RegVrnt": key[2],
            "TotRegLn": t["RegLn"],
            "TotGrslPremie": t["Grsl"],
            "TotPremieReg": t["Premie"],
            "TotAantVerlUReg": t["Uren"],
            "TotIkvReg": t["ikv"],
            "TotPersReg": len(t["pers"]),
        }
        for key, t in totals.items()
    ]
    data = {
        "@Version": "1.0",
        "Bericht": {
            "IdBer": uuid.UUID(int=rng.getrandbits(128)).hex,
            # Ingediend een paar dagen na het einde van het tijdvak.
            "DatTdAanm": dt.datetime.combine(tv.eind + dt.timedelta(days=5), dt.time(9, 0)),
            "ContPers": "Afdeling Salarisadministratie",
            "TelNr": "0201234567",
            "RelNr": relnr,
            "GebrSwPakket": "upa_generator 1.1",
            "IdLcr": "LCR000001",
            "NmLcr": "Voorbeeld Loonsoftware",
        },
        "AdministratieveEenheid": {
            "LhNr": lhnr,
            "NmIP": werkgever,
            "TvkCd": tv.code,
            "TijdvakAangifte": {
                "DatAanvTv": tv.start,
                "DatEindTv": tv.eind,
                "VolledigeAangifte": {
                    "CollectieveAangifte": {"TotaalRegelingen": totaal_regelingen},
                    "InkomstenverhoudingInitieel": ikvs,
                },
            },
        },
    }
    # Bewaar alleen wat de XSD van dit jaar kent (bijv. geen ExtrSal na 2021,
    # geen TotPersReg vóór 2024).
    return schema.prune(data)[0]


def generate_sample(
    werknemers: int = 5,
    tijdvak_code: str = "MND",
    periode: int = 1,
    regelingen: list[dict] | None = None,
    seed: int | None = None,
    loonheffingennummer: str | None = None,
    werkgever: str = "Voorbeeld Werkgever B.V.",
    xsd_path=None,
    jaar: int | None = None,
    testnummers=None,
    random_bsn: bool = False,
    return_werknemers: bool = False,
    buitenland_pct: float = 0.10,
    landen: list[str] | None = None,
):
    """Geef een dict voor :class:`UpaXmlBuilder` met een volledige aangifte voor één tijdvak.

    ``jaar`` kiest het UPA-jaar (de XSD daarvan uit de map ``xsd``); standaard is
    dat het nieuwste jaar. ``xsd_path`` kiest in plaats daarvan een opgegeven XSD.
    """
    rng = random.Random(seed)
    schema = load_schema(xsd_path, jaar)
    year = schema.year
    tv = tijdvak(tijdvak_code, periode, year, schema.xsd_path)
    lhnr = loonheffingennummer or random_loonheffingennummer(rng)
    relnr = f"{rng.randint(0, 99_999_999):08d}"
    bsns = _ken_bsns_toe(rng, werknemers, testnummers, random_bsn)
    woonlanden = _kies_woonlanden(rng, werknemers, buitenland_pct, landen)
    staf = [_make_werknemer(rng, i, year, None, tv.start, (tv.start, tv.eind), bsn=bsns[i - 1],
                            buitenland_land=woonlanden[i - 1])
            for i in range(1, werknemers + 1)]
    data = _aangifte(rng, tv, staf, regelingen or DEFAULT_REGELINGEN, lhnr, relnr, werkgever, schema)
    return (data, staf) if return_werknemers else data


def generate_year(
    werknemers: int = 5,
    tijdvak_code: str = "MND",
    regelingen: list[dict] | None = None,
    seed: int | None = None,
    loonheffingennummer: str | None = None,
    werkgever: str = "Voorbeeld Werkgever B.V.",
    xsd_path=None,
    jaar: int | None = None,
    kans_in_dienst: float = 0.15,
    kans_uit_dienst: float = 0.10,
    testnummers=None,
    random_bsn: bool = False,
    return_werknemers: bool = False,
    buitenland_pct: float = 0.10,
    landen: list[str] | None = None,
):
    """Geef één aangifte per tijdvak van het schemajaar (12 bij MND, 13 bij VWK).

    Dezelfde werknemers (BSN, NumIV, salaris, adres) komen in elk tijdvak terug.
    Ongeveer ``kans_in_dienst`` van hen komt in de loop van het jaar in dienst en
    ``kans_uit_dienst`` gaat in de loop van het jaar uit dienst; ze staan alleen in
    de tijdvakken waarin ze in dienst zijn. ``werknemers`` is het totale aantal
    werknemers over het jaar.
    """
    rng = random.Random(seed)
    schema = load_schema(xsd_path, jaar)
    year = schema.year
    code = tijdvak_code.upper()
    tijdvakken = [tijdvak(code, n, year, schema.xsd_path) for n in range(1, (12 if code == "MND" else 13) + 1)]
    jan1, dec31 = dt.date(year, 1, 1), dt.date(year, 12, 31)
    lhnr = loonheffingennummer or random_loonheffingennummer(rng)
    relnr = f"{rng.randint(0, 99_999_999):08d}"

    bsns = _ken_bsns_toe(rng, werknemers, testnummers, random_bsn)
    woonlanden = _kies_woonlanden(rng, werknemers, buitenland_pct, landen)
    staf = []
    for i in range(1, werknemers + 1):
        bsn = bsns[i - 1]
        if rng.random() < kans_in_dienst:   # komt in de loop van het jaar in dienst
            w = _make_werknemer(rng, i, year, jan1 + dt.timedelta(days=1), dt.date(year, 12, 1),
                                (jan1, dec31), kans_uit_dienst, bsn=bsn,
                                buitenland_land=woonlanden[i - 1])
        else:                               # al in dienst op 1 januari
            w = _make_werknemer(rng, i, year, None, jan1 - dt.timedelta(days=1),
                                (jan1, dec31), kans_uit_dienst, bsn=bsn,
                                buitenland_land=woonlanden[i - 1])
        staf.append(w)

    regs = regelingen or DEFAULT_REGELINGEN
    reeks = [(tv, _aangifte(rng, tv, staf, regs, lhnr, relnr, werkgever, schema)) for tv in tijdvakken]
    return (reeks, staf) if return_werknemers else reeks


def combineer_tot_een_bericht(reeks: list[tuple[Tijdvak, dict]], actueel: int | None = None) -> dict:
    """Voeg aangiftes per tijdvak samen tot één bericht.

    De XSD staat per bestand één TijdvakAangifte (met de VolledigeAangifte) toe,
    plus TijdvakCorrectie-blokken voor eerdere tijdvakken. Tijdvak ``actueel``
    (standaard: het laatste) wordt de VolledigeAangifte; alle eerdere tijdvakken
    worden toegevoegd als TijdvakCorrectie met hun totalen en inkomstenverhoudingen.
    Tijdvakken na ``actueel`` vervallen.
    """
    nummers = [tv.nummer for tv, _ in reeks]
    actueel = actueel or nummers[-1]
    if actueel not in nummers:
        raise ValueError(f"actueel tijdvak {actueel} komt niet voor in {nummers}")
    idx = nummers.index(actueel)
    _, basis = reeks[idx]
    data = {k: (dict(v) if isinstance(v, dict) else v) for k, v in basis.items()}
    ae = dict(data["AdministratieveEenheid"])
    correcties = []
    for tv, d in reeks[:idx]:
        va = d["AdministratieveEenheid"]["TijdvakAangifte"]["VolledigeAangifte"]
        correcties.append({
            "DatAanvTv": tv.start,
            "DatEindTv": tv.eind,
            "CollectieveAangifte": {"TotaalRegelingen": va["CollectieveAangifte"]["TotaalRegelingen"]},
            "InkomstenverhoudingInitieel": va["InkomstenverhoudingInitieel"],
        })
    if correcties:
        ae["TijdvakCorrectie"] = correcties
    data["AdministratieveEenheid"] = ae
    return data
