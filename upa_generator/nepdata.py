"""Fictieve namen, adressen en contactgegevens met Faker.

Alle persoonsgegevens die niet uit de XSD of uit een officiële tabel komen,
maakt Faker: namen, voorletters, straten, huisnummers, postcodes, woonplaatsen,
regio's, functies, bedrijfsnaam, contactpersoon en telefoonnummer. Per land
wordt de Faker-locale uit :data:`buitenland.LANDEN` gebruikt (Nederland: ``nl_NL``).

Reproduceerbaar: :class:`NepData` haalt één startwaarde uit de ``random.Random``
van de generator en zaait daarmee elke Faker-instantie. Dezelfde ``--seed`` geeft
dus dezelfde personen, zolang dezelfde Faker-versie geïnstalleerd is (Faker kan
tussen versies andere waarden geven).

De maximale lengtes (straat 24, woonplaats 24, voorletters 6, ...) worden uit de
XSD gelezen. Is een Faker-waarde te lang, dan wordt een nieuwe gevraagd; na een
aantal pogingen wordt de waarde ingekort.
"""
from __future__ import annotations

import random
import re
import zlib
from typing import Callable

from faker import Faker

from .buitenland import LANDEN, LOCALE_NEDERLAND, NAT_NEDERLANDSE
from .schema import UpaSchema, load_schema

_PC_NL = re.compile(r"[1-9][0-9]{3}[A-Z]{2}")   # patroon van de Nederlandse postcode in de XSD
_POGINGEN = 25


def _kort(maak: Callable[[], str], max_lengte: int | None, extra: Callable[[str], bool] | None = None) -> str:
    """Vraag waarden aan ``maak`` tot er één past (lengte en eventuele extra eis)."""
    waarde = ""
    for _ in range(_POGINGEN):
        waarde = str(maak()).strip()
        if (max_lengte is None or len(waarde) <= max_lengte) and (extra is None or extra(waarde)):
            return waarde
    return waarde[:max_lengte].rstrip() if max_lengte else waarde


def _voorletters(voornamen: str, max_lengte: int | None) -> str:
    """'Jan Willem' → 'JW', 'Anne-Marie' → 'AM'."""
    letters = "".join(deel[0].upper() for deel in re.split(r"[\s\-]+", voornamen) if deel and deel[0].isalpha())
    return (letters or "X")[: max_lengte or None]


def _splits_voorvoegsel(achternaam: str) -> tuple[str | None, str]:
    """'van der Sloot' → ('van der', 'Sloot'); 'Jansen' → (None, 'Jansen').

    Faker nl_NL levert achternamen inclusief voorvoegsel; in de UPA staat het
    voorvoegsel in ``Voorv`` en de rest in ``SignNm``.
    """
    delen = achternaam.split()
    i = 0
    while i < len(delen) - 1 and (delen[i][0].islower() or delen[i][0] == "'"):
        i += 1
    return (" ".join(delen[:i]) or None), " ".join(delen[i:])


class NepData:
    """Faker-instanties per locale, gezaaid vanuit de generator, met lengtegrenzen uit de XSD."""

    def __init__(self, rng: random.Random, schema: UpaSchema | None = None):
        self._rng = rng
        self._basis = rng.getrandbits(32)
        self._fakers: dict[str, Faker] = {}
        schema = schema or load_schema()
        m = schema.max_lengte
        self.max = {
            "Voorl": m("Voorl"), "Voorv": m("Voorv"), "SignNm": m("SignNm"),
            "FuncOms": m("FuncOms"), "ContPers": m("ContPers"), "TelNr": m("TelNr"), "NmIP": m("NmIP"),
            "nl_Str": m("AdresBinnenland/Str"), "nl_Woonpl": m("AdresBinnenland/Woonpl"),
            "bl_Str": m("AdresBuitenland/Str"), "bl_HuisNr": m("AdresBuitenland/HuisNr"),
            "bl_Pc": m("AdresBuitenland/Pc"), "bl_Woonpl": m("AdresBuitenland/Woonpl"),
            "bl_Reg": m("AdresBuitenland/Reg"),
        }

    def faker(self, locale: str = LOCALE_NEDERLAND) -> Faker:
        if locale not in self._fakers:
            f = Faker(locale)
            f.seed_instance(self._basis ^ zlib.crc32(locale.encode()))
            self._fakers[locale] = f
        return self._fakers[locale]

    # ------------------------------------------------------------------ personen
    def _voornamen(self, f: Faker, gesl: int) -> str:
        maak = f.first_name_male if gesl == 1 else f.first_name_female
        return " ".join(maak() for _ in range(self._rng.choice([1, 1, 2, 2, 3])))

    def persoon(self, gesl: int, land: str | None = None) -> dict:
        """Voorletters, voorvoegsel, achternaam, nationaliteit en adres.

        ``gesl`` is de UPA-code (1 = man, 2 = vrouw) en bepaalt de voornamen.
        ``land`` None = Nederland (AdresBinnenland), anders een code uit LANDEN.
        """
        if land is None:
            f = self.faker(LOCALE_NEDERLAND)
            voorv, achternaam = None, ""
            for _ in range(_POGINGEN):
                voorv, achternaam = _splits_voorvoegsel(f.last_name())
                if voorv is None or len(voorv) <= (self.max["Voorv"] or 99):
                    break
            return {
                "voorl": _voorletters(self._voornamen(f, gesl), self.max["Voorl"]),
                "voorv": voorv,
                "achternaam": achternaam[: self.max["SignNm"] or None],
                "nat": NAT_NEDERLANDSE,
                "land": None,
                "adres": self.adres_nl(),
            }
        info = LANDEN[land]
        f = self.faker(info["locale"])
        return {
            "voorl": _voorletters(self._voornamen(f, gesl), self.max["Voorl"]),
            "voorv": None,
            "achternaam": _kort(f.last_name, self.max["SignNm"]),
            "nat": info["nat"],
            "land": land,
            "adres": self.adres_buitenland(land),
        }

    # ------------------------------------------------------------------ adressen
    def adres_nl(self) -> dict:
        """AdresBinnenland: Str, HuisNr (geheel getal), Pc (1234AB), Woonpl."""
        f = self.faker(LOCALE_NEDERLAND)
        huisnr = re.sub(r"\D", "", f.building_number())
        return {
            "Str": _kort(f.street_name, self.max["nl_Str"]),
            "HuisNr": int(huisnr[:5]) if huisnr and int(huisnr[:5]) > 0 else self._rng.randint(1, 250),
            "Pc": _kort(lambda: f.postcode().replace(" ", "").upper(), 6, _PC_NL.fullmatch),
            "Woonpl": _kort(f.city, self.max["nl_Woonpl"]),
        }

    def adres_buitenland(self, land: str) -> dict:
        """AdresBuitenland in de stijl van het land (Faker-locale)."""
        f = self.faker(LANDEN[land]["locale"])
        adres = {
            "Str": _kort(f.street_name, self.max["bl_Str"]),
            "HuisNr": _kort(f.building_number, self.max["bl_HuisNr"]),
            "Pc": _kort(f.postcode, self.max["bl_Pc"]),
            "Woonpl": _kort(f.city, self.max["bl_Woonpl"]),
            "Reg": _kort(f.administrative_unit, self.max["bl_Reg"]),
            "LandCd": land,
        }
        return adres

    # ------------------------------------------------------------------ overig
    def functie(self) -> str:
        """Functieomschrijving (Faker heeft voor nl_NL alleen Engelstalige beroepen)."""
        return _kort(self.faker().job, self.max["FuncOms"])

    def bedrijfsnaam(self) -> str:
        return _kort(self.faker().company, self.max["NmIP"])

    def contactpersoon(self) -> str:
        f = self.faker()
        return _kort(lambda: f"{f.first_name()} {f.last_name()}", self.max["ContPers"])

    def telefoonnummer(self) -> str:
        """Nederlands nummer, alleen cijfers (zo vraagt de XSD het): '+31(0)20-1234567' → '0201234567'."""
        f = self.faker()

        def maak() -> str:
            ruw = f.phone_number()
            cijfers = re.sub(r"\D", "", ruw)
            if ruw.lstrip().startswith("+31"):
                cijfers = "0" + cijfers[2:].lstrip("0")
            return cijfers

        return _kort(maak, self.max["TelNr"], lambda s: len(s) == 10 and s.startswith("0"))
