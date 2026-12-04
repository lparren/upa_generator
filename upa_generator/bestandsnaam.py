"""Bestandsnamen volgens de UPA-conventie.

    UPA_<LhNr>_<IdBer>_<DatTdAanm>_<VrijeTekst>_UPA.xml

* ``LhNr``, ``IdBer`` en ``DatTdAanm`` komen uit het bericht zelf.
* ``DatTdAanm`` wordt geschreven als ``YYYYMMDD_HH24MISSFF`` (``FF`` = honderdsten
  van seconden), zonder tijdzone: een eventuele tijdzone in het bericht wordt
  weggelaten, de tijd blijft zoals hij in het bericht staat.
* ``VrijeTekst`` is een korte omschrijving (CLI: ``--omschrijving``). Is die leeg,
  dan wordt hij gemaakt uit het bericht, bijv. ``MND20260301`` of
  ``MND20261201-plus-11-correcties`` of ``correcties-MND20260101-tm-20261201``.
* Geen spaties: spaties en tekens die niet in een bestandsnaam mogen, worden ``-``.
  Een ``_`` in de vrije tekst wordt ook ``-``, zodat de onderdelen van de naam te
  herkennen blijven.
* De naam is maximaal :data:`MAX_LENGTE` tekens; zo nodig wordt de vrije tekst ingekort.
"""
from __future__ import annotations

import re
from pathlib import Path

from lxml import etree

MAX_LENGTE = 1000
FF_CIJFERS = 2          # aantal cijfers voor FF (fractie van seconden)

_DATUMTIJD = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?(?:Z|[+-]\d{2}:\d{2})?$"
)
_ONGELDIG = re.compile(r'[\s<>:"/\\|?*\x00-\x1f]+')


def _tekst(tree, naam: str) -> str | None:
    """Tekst van het eerste element met deze lokale naam (namespace maakt niet uit)."""
    root = tree.getroot() if isinstance(tree, etree._ElementTree) else tree
    gevonden = root.xpath(f"//*[local-name()='{naam}']")
    return gevonden[0].text.strip() if gevonden and gevonden[0].text else None


def datum_tijd(waarde: str) -> str:
    """'2026-01-05T09:00:00' → '20260105_09000000'; tijdzone wordt weggelaten."""
    m = _DATUMTIJD.match(waarde.strip())
    if not m:
        raise ValueError(f"DatTdAanm {waarde!r} is geen geldige datum-tijd")
    j, mnd, d, u, mi, s, frac = m.groups()
    ff = (frac or "").ljust(FF_CIJFERS, "0")[:FF_CIJFERS]
    return f"{j}{mnd}{d}_{u}{mi}{s}{ff}"


def schoon(tekst: str, underscore: bool = False) -> str:
    """Spaties en ongeldige tekens → '-' (en '_' ook, tenzij ``underscore``)."""
    tekst = _ONGELDIG.sub("-", tekst or "")
    if not underscore:
        tekst = tekst.replace("_", "-")
    return re.sub(r"-{2,}", "-", tekst).strip("-.")


def standaard_omschrijving(tree) -> str:
    """Vrije tekst uit het bericht: tijdvakcode, begindatum en aantal correcties."""
    root = tree.getroot() if isinstance(tree, etree._ElementTree) else tree
    tvk = _tekst(root, "TvkCd") or ""
    aangifte = root.xpath("//*[local-name()='TijdvakAangifte']/*[local-name()='DatAanvTv']")
    n_corr = len(root.xpath("//*[local-name()='TijdvakCorrectie']"))
    if aangifte:
        tekst = f"{tvk}{aangifte[0].text.strip().replace('-', '')}"
        if n_corr:
            tekst += f"-plus-{n_corr}-correctie" + ("s" if n_corr > 1 else "")
        return tekst
    begins = [e.text.strip().replace("-", "") for e in
              root.xpath("//*[local-name()='TijdvakCorrectie']/*[local-name()='DatAanvTv']") if e.text]
    if len(begins) > 1:
        return f"correcties-{tvk}{begins[0]}-tm-{begins[-1]}"
    return f"correctie-{tvk}{begins[0] if begins else ''}"


def maak_bestandsnaam(tree, vrije_tekst: str | None = None) -> str:
    """Bestandsnaam voor een gebouwd UPA-bericht (ElementTree, Element of pad)."""
    if isinstance(tree, (str, Path)):
        tree = etree.parse(str(tree))
    lhnr, idber, dat = (_tekst(tree, n) for n in ("LhNr", "IdBer", "DatTdAanm"))
    ontbreekt = [n for n, v in (("LhNr", lhnr), ("IdBer", idber), ("DatTdAanm", dat)) if not v]
    if ontbreekt:
        raise ValueError(f"bericht mist {', '.join(ontbreekt)}; nodig voor de bestandsnaam")
    vast = f"UPA_{schoon(lhnr, True)}_{schoon(idber, True)}_{datum_tijd(dat)}_"
    einde = "_UPA.xml"
    tekst = schoon(vrije_tekst or "") or schoon(standaard_omschrijving(tree)) or "UPA"
    ruimte = MAX_LENGTE - len(vast) - len(einde)
    if ruimte < 1:
        raise ValueError(f"LhNr en IdBer zijn te lang voor een bestandsnaam van max. {MAX_LENGTE} tekens")
    tekst = tekst[:ruimte].rstrip("-.") or "UPA"
    return f"{vast}{tekst}{einde}"
