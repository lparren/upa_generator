"""Zet een geneste dict (bijv. ingelezen uit JSON) om naar een UPA XML-document.

Invoerafspraken
---------------
* Sleutels zijn de elementnamen uit de XSD (``Bericht``, ``AdministratieveEenheid``, ...).
* Een herhaalbaar element krijgt een lijst; een enkel element een dict of een waarde.
* Attributen beginnen met ``@`` (``{"@Version": "1.0"}``).
* ``True`` / ``False`` worden ``J`` / ``N`` (voor Indicatie-velden).
* Waarden van het type ``date`` / ``datetime`` / ``Decimal`` / ``int`` / ``float``
  worden automatisch opgemaakt; bedragen krijgen het aantal decimalen uit de XSD.
* ``None``-waarden worden overgeslagen (handig voor optionele velden).

De volgorde van de sleutels in de invoer maakt niet uit: de uitvoer volgt de XSD.
Onbekende sleutels geven een :class:`UpaBuildError`, zodat typefouten direct opvallen.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from lxml import etree

from .bestandsnaam import maak_bestandsnaam
from .schema import ElementDef, UpaSchema, load_schema, schema_for_namespace


class UpaBuildError(ValueError):
    pass


class UpaValidationError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("XML is niet geldig volgens de XSD:\n  " + "\n  ".join(errors))


def _format_value(value: Any, el: ElementDef) -> str:
    if isinstance(value, bool):
        return "J" if value else "N"
    if isinstance(value, dt.datetime):
        return value.replace(microsecond=0).isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    # Bedragen / uren / percentages: aantal decimalen uit het XSD-facet
    # (typenamen verschillen per jaar, bijv. LoonSpecificatieIndividueel en
    # UPALoonSpecificatieIndividueel in 2026).
    if el.fraction_digits and isinstance(value, (int, float, Decimal)):
        q = Decimal(1).scaleb(-el.fraction_digits)
        return str(Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP))
    if isinstance(value, float):
        return repr(value)
    return str(value)


class UpaXmlBuilder:
    """Bouw / valideer UPA XML voor één UPA-jaar.

    ``UpaXmlBuilder(year=2024)`` gebruikt ``xsd/upa_2024_request.xsd`` en de
    namespace daarvan; ``UpaXmlBuilder(xsd_path=...)`` gebruikt een opgegeven XSD.
    Zonder argumenten wordt het nieuwste beschikbare jaar gebruikt.
    """

    def __init__(self, xsd_path: str | Path | None = None, year: int | None = None):
        self.schema: UpaSchema = load_schema(xsd_path, year)
        self.ns = self.schema.namespace
        self.year = self.schema.year

    def fit(self, data: dict) -> tuple[dict, list[str]]:
        """Laat elementen weg die de XSD van dit jaar niet kent; geeft (data, weggelaten paden)."""
        root_name = self.schema.root.name
        if set(data) == {root_name}:
            data = data[root_name]
        return self.schema.prune(data)

    # ------------------------------------------------------------------ publiek
    def build(self, data: dict, validate: bool = True) -> etree._ElementTree:
        """Bouw een ElementTree uit ``data``.

        ``data`` mag de root-sleutel bevatten (``{"PensioenAangifte": {...}}``) of
        alleen de inhoud (``{"Bericht": ..., "AdministratieveEenheid": ...}``).
        """
        root_def = self.schema.root
        if set(data) == {root_def.name}:
            data = data[root_def.name]
        root = etree.Element(f"{{{self.ns}}}{root_def.name}", nsmap={None: self.ns})
        self._fill(root, root_def, data, path=root_def.name)
        tree = etree.ElementTree(root)
        if validate:
            self.validate(tree)
        return tree

    def to_bytes(self, data: dict, validate: bool = True) -> bytes:
        tree = self.build(data, validate=validate)
        return etree.tostring(tree, xml_declaration=True, encoding="UTF-8", pretty_print=True)

    def write(self, data: dict, path: str | Path, validate: bool = True) -> Path:
        """Schrijf naar een opgegeven pad (naam naar keuze)."""
        path = Path(path)
        path.write_bytes(self.to_bytes(data, validate=validate))
        return path

    def write_to_dir(self, data: dict, map: str | Path = ".", vrije_tekst: str | None = None,
                     validate: bool = True) -> Path:
        """Schrijf naar ``map`` met een naam volgens de UPA-conventie:
        ``UPA_<LhNr>_<IdBer>_<DatTdAanm>_<VrijeTekst>_UPA.xml`` (zie bestandsnaam.py)."""
        tree = self.build(data, validate=validate)
        map = Path(map)
        map.mkdir(parents=True, exist_ok=True)
        path = map / maak_bestandsnaam(tree, vrije_tekst)
        path.write_bytes(etree.tostring(tree, xml_declaration=True, encoding="UTF-8", pretty_print=True))
        return path

    def validate(self, xml: etree._ElementTree | etree._Element | str | Path | bytes) -> None:
        """Valideer tegen de XSD; geeft bij fouten een :class:`UpaValidationError`."""
        if isinstance(xml, (str, Path)):
            xml = etree.parse(str(xml))
        elif isinstance(xml, bytes):
            xml = etree.fromstring(xml)
        root = xml.getroot() if isinstance(xml, etree._ElementTree) else xml
        ns = etree.QName(root).namespace
        if ns != self.ns:
            other = ""
            try:
                other = f" (dat is de namespace van UPA {schema_for_namespace(ns).year})"
            except (ValueError, FileNotFoundError):
                pass
            raise UpaValidationError(
                [f"namespace {ns} komt niet overeen met de XSD van UPA {self.year} ({self.ns}){other}"]
            )
        validator = self.schema.validator
        if not validator.validate(xml):
            errors = [f"regel {e.line}: {e.message}" for e in validator.error_log]
            raise UpaValidationError(errors)

    # ---------------------------------------------------------------- intern
    def _fill(self, parent: etree._Element, el_def: ElementDef, data: Any, path: str) -> None:
        if not el_def.is_complex:
            parent.text = _format_value(data, el_def)
            return
        if not isinstance(data, dict):
            raise UpaBuildError(f"{path}: object/dict verwacht, maar {type(data).__name__} gekregen")

        known = {c.name for c in el_def.children} | {f"@{a}" for a in el_def.attributes}
        unknown = [k for k in data if k not in known]
        if unknown:
            raise UpaBuildError(
                f"{path}: onbekend(e) element(en) {unknown} voor UPA {self.year}. "
                f"Toegestaan: {sorted(known)}"
            )

        for attr in el_def.attributes:
            if data.get(f"@{attr}") is not None:
                parent.set(attr, str(data[f"@{attr}"]))

        for child_def in el_def.children:  # volgorde volgens de XSD
            value = data.get(child_def.name)
            if value is None:
                continue
            values = value if isinstance(value, list) else [value]
            if len(values) > 1 and not child_def.repeatable:
                raise UpaBuildError(f"{path}/{child_def.name}: mag maar één keer voorkomen")
            for i, v in enumerate(values):
                if v is None:
                    continue
                child = etree.SubElement(parent, f"{{{self.ns}}}{child_def.name}")
                suffix = f"[{i}]" if len(values) > 1 else ""
                self._fill(child, child_def, v, f"{path}/{child_def.name}{suffix}")


def builder_for_document(xml: str | Path | bytes | etree._ElementTree,
                         xsd_dir: str | Path | None = None) -> UpaXmlBuilder:
    """Een builder voor het UPA-jaar van een bestaand document, gekozen op basis van de namespace."""
    if isinstance(xml, (str, Path)):
        xml = etree.parse(str(xml))
    elif isinstance(xml, bytes):
        xml = etree.ElementTree(etree.fromstring(xml))
    root = xml.getroot() if isinstance(xml, etree._ElementTree) else xml
    return UpaXmlBuilder(schema_for_namespace(etree.QName(root).namespace, xsd_dir).xsd_path)
