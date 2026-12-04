"""Lees de UPA-XSD's en geef per element de geordende lijst met kindelementen.

De builder gebruikt dit om elementen in precies de volgorde te schrijven die de
XSD voorschrijft, zodat de invoer (dict / JSON) de sleutels in willekeurige
volgorde mag bevatten. Omdat de structuur uit de XSD zelf wordt gelezen, is voor
een nieuwe UPA-versie (bijv. 2027) alleen een nieuw XSD-bestand in de map ``xsd``
nodig, met de naam ``upa_<jaar>_request.xsd`` (of een ``upa_<jaar>_request.zip``
waarin dat bestand zit).

Elk jaar heeft een eigen target namespace,
``http://www.pensioenfederatie.nl/uniformePensioenAangifte/<jaar>/01``; die wordt
uit de XSD gehaald en staat nergens vast in de code.
"""
from __future__ import annotations

import os
import re
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from lxml import etree

XS = "http://www.w3.org/2001/XMLSchema"

#: Map met de XSD's per jaar. Te overschrijven met de omgevingsvariabele UPA_XSD_DIR.
XSD_DIR = Path(os.environ.get("UPA_XSD_DIR", Path(__file__).resolve().parent.parent / "xsd"))

_FILE_RE = re.compile(r"^upa_(\d{4})_request\.(xsd|zip)$", re.IGNORECASE)
_NS_YEAR_RE = re.compile(r"/uniformePensioenAangifte/(\d{4})/(\d{2})/?$")


def _q(tag: str) -> str:
    return f"{{{XS}}}{tag}"


# ------------------------------------------------------------- XSD's per jaar
def available_xsds(xsd_dir: str | Path | None = None) -> dict[int, Path]:
    """``{jaar: pad}`` van alle request-XSD's (``.xsd`` gaat voor ``.zip``)."""
    folder = Path(xsd_dir) if xsd_dir else XSD_DIR
    found: dict[int, Path] = {}
    if not folder.is_dir():
        return found
    for p in sorted(folder.iterdir()):
        m = _FILE_RE.match(p.name)
        if not m:
            continue
        year = int(m.group(1))
        if year not in found or p.suffix.lower() == ".xsd":
            found[year] = p
    return dict(sorted(found.items()))


def available_years(xsd_dir: str | Path | None = None) -> list[int]:
    return list(available_xsds(xsd_dir))


def latest_year(xsd_dir: str | Path | None = None) -> int:
    years = available_years(xsd_dir)
    if not years:
        raise FileNotFoundError(f"geen upa_<jaar>_request.xsd-bestanden gevonden in {xsd_dir or XSD_DIR}")
    return years[-1]


def xsd_for_year(year: int, xsd_dir: str | Path | None = None) -> Path:
    xsds = available_xsds(xsd_dir)
    if year in xsds:
        return xsds[year]
    folder = Path(xsd_dir) if xsd_dir else XSD_DIR
    other = sorted(p.name for p in folder.glob(f"upa_{year}_*")) if folder.is_dir() else []
    hint = f" (alleen gevonden: {', '.join(other)}; er is een *request*-XSD nodig)" if other else ""
    raise FileNotFoundError(
        f"geen request-XSD voor {year} in {folder}{hint}. Beschikbare jaren: {list(xsds) or 'geen'}"
    )


def resolve_xsd(xsd_path: str | Path | None = None, year: int | None = None,
                xsd_dir: str | Path | None = None) -> Path:
    """Een opgegeven ``xsd_path`` gaat voor; anders de XSD van ``year``; anders het nieuwste jaar."""
    if xsd_path:
        return Path(xsd_path)
    return xsd_for_year(year if year is not None else latest_year(xsd_dir), xsd_dir)


def namespace_year(namespace: str) -> int | None:
    m = _NS_YEAR_RE.search(namespace or "")
    return int(m.group(1)) if m else None


def _read_xsd(path: Path) -> etree._ElementTree:
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".xsd")]
            if len(names) != 1:
                raise ValueError(f"{path}: verwacht precies één .xsd in de zip, gevonden: {names}")
            return etree.ElementTree(etree.fromstring(z.read(names[0]), base_url=str(path)))
    return etree.parse(str(path))


# ---------------------------------------------------------------------- model
@dataclass
class ElementDef:
    """Een (lokale of globale) elementdeclaratie."""
    name: str
    type_name: str | None          # benoemd type, zonder prefix; None = anoniem
    complex_node: etree._Element | None  # complexType-node bij een complex element
    max_occurs: str = "1"
    min_occurs: str = "1"
    children: list["ElementDef"] = field(default_factory=list)
    attributes: list[str] = field(default_factory=list)
    fraction_digits: int | None = None   # uit de facetten van het simple type
    max_length: int | None = None        # maxLength (of length) uit de facetten
    in_choice: bool = False              # alternatief binnen een xs:choice

    @property
    def is_complex(self) -> bool:
        return self.complex_node is not None

    @property
    def repeatable(self) -> bool:
        return self.max_occurs == "unbounded" or int(self.max_occurs) > 1

    @property
    def required(self) -> bool:
        return self.min_occurs != "0" and not self.in_choice

    def child(self, name: str) -> "ElementDef | None":
        for c in self.children:
            if c.name == name:
                return c
        return None


class UpaSchema:
    """Ingelezen UPA-schema: namespace, jaar, root-element en content models."""

    def __init__(self, xsd_path: str | Path | None = None, year: int | None = None):
        self.xsd_path = resolve_xsd(xsd_path, year)
        self.doc = _read_xsd(self.xsd_path)
        root = self.doc.getroot()
        self.namespace: str = root.get("targetNamespace")
        self.year: int | None = namespace_year(self.namespace)
        m = _FILE_RE.match(self.xsd_path.name)
        if m and self.year and int(m.group(1)) != self.year:
            raise ValueError(
                f"{self.xsd_path.name}: de bestandsnaam zegt {m.group(1)}, "
                f"maar de targetNamespace is {self.namespace}"
            )
        self._complex_types = {ct.get("name"): ct for ct in root.findall(_q("complexType"))}
        self._simple_types = {st.get("name"): st for st in root.findall(_q("simpleType"))}
        root_el = root.find(_q("element"))
        self.root = self._element_def(root_el)
        self._validator: etree.XMLSchema | None = None

    def __repr__(self) -> str:
        return f"<UpaSchema {self.year} {self.xsd_path.name}>"

    # ------------------------------------------------------------------ inlezen
    @staticmethod
    def _strip(type_name: str | None) -> str | None:
        return type_name.split(":", 1)[1] if type_name and ":" in type_name else type_name

    def _facet(self, node: etree._Element, type_name: str | None, *facets: str) -> int | None:
        """Eerste gevonden facet (bijv. fractionDigits) van het simple type van een
        element; volgt de restriction-bases."""
        st = node.find(_q("simpleType"))
        seen = set()
        if st is None and type_name in self._simple_types:
            st = self._simple_types[type_name]
        while st is not None:
            res = st.find(_q("restriction"))
            if res is None:
                return None
            for facet in facets:
                f = res.find(_q(facet))
                if f is not None:
                    return int(f.get("value"))
            base = self._strip(res.get("base"))
            if base in seen:
                return None
            seen.add(base)
            st = self._simple_types.get(base)
        return None

    def _fraction_digits(self, node: etree._Element, type_name: str | None) -> int | None:
        return self._facet(node, type_name, "fractionDigits")

    def _element_def(self, node: etree._Element, _stack: tuple[str, ...] = (),
                     in_choice: bool = False) -> ElementDef:
        name = node.get("name")
        type_name = self._strip(node.get("type"))
        complex_node = node.find(_q("complexType"))
        if complex_node is None and type_name in self._complex_types:
            complex_node = self._complex_types[type_name]
        el = ElementDef(
            name=name,
            type_name=type_name,
            complex_node=complex_node,
            max_occurs=node.get("maxOccurs", "1"),
            min_occurs=node.get("minOccurs", "1"),
            in_choice=in_choice,
        )
        if complex_node is None:
            el.fraction_digits = self._fraction_digits(node, type_name)
            el.max_length = self._facet(node, type_name, "maxLength", "length")
            return el
        key = type_name or f"anon:{name}"
        if key in _stack:  # bescherming tegen recursieve types
            return el
        seen: dict[str, ElementDef] = {}
        for particle, choice in self._particles(complex_node):
            child = self._element_def(particle, _stack + (key,), choice)
            # Dezelfde naam kan in meerdere choice-takken voorkomen
            # (bijv. TijdvakCorrectie); de eerste positie wordt gebruikt.
            if child.name in seen:
                prev = seen[child.name]
                if child.repeatable and not prev.repeatable:
                    prev.max_occurs = child.max_occurs
                prev.in_choice = prev.in_choice or child.in_choice
                continue
            seen[child.name] = child
            el.children.append(child)
        el.attributes = [a.get("name") for a in complex_node.findall(_q("attribute"))]
        return el

    def _particles(self, node: etree._Element, in_choice: bool = False):
        """Geef (elementdeclaratie, binnen-een-choice) van een content model in documentvolgorde."""
        for child in node:
            if not isinstance(child.tag, str):
                continue  # commentaar
            if child.tag == _q("element"):
                yield child, in_choice
            elif child.tag in (_q("sequence"), _q("all")):
                yield from self._particles(child, in_choice)
            elif child.tag == _q("choice"):
                yield from self._particles(child, True)

    # ---------------------------------------------------------------- hulpfuncties
    def enumeration(self, simple_type: str) -> list[str]:
        """Toegestane waarden van een opgesomd simpleType (bijv. 'DatAanvTv'); [] als het ontbreekt."""
        st = self._simple_types.get(simple_type)
        if st is None:
            return []
        return [e.get("value") for e in st.iter(_q("enumeration"))]

    def has_simple_type(self, name: str) -> bool:
        return name in self._simple_types

    def find(self, path: str) -> ElementDef | None:
        """Element via een pad met schuine strepen onder de root, bijv. ``'AdministratieveEenheid/LhNr'``."""
        el = self.root
        for part in [p for p in path.split("/") if p]:
            el = el.child(part) if el else None
        return el

    def zoek(self, naam: str) -> ElementDef | None:
        """Eerste element met deze naam, ergens in de boom (diepte eerst)."""
        stapel = [self.root]
        while stapel:
            el = stapel.pop(0)
            if el.name == naam:
                return el
            stapel[0:0] = el.children
        return None

    def max_lengte(self, pad: str) -> int | None:
        """maxLength van een element, gezocht als ``'Ouder/Kind'`` (``Ouder`` overal in de boom).

        Voorbeeld: ``max_lengte('AdresBuitenland/Str')`` → 24.
        """
        delen = [p for p in pad.split("/") if p]
        el = self.zoek(delen[0])
        for deel in delen[1:]:
            el = el.child(deel) if el else None
        return el.max_length if el else None

    def prune(self, data: Any, el_def: ElementDef | None = None, path: str = "") -> tuple[Any, list[str]]:
        """Laat sleutels weg die de XSD van dit jaar niet kent.

        Geeft ``(opgeschoonde_kopie, weggelaten_paden)``. Wordt gebruikt door de
        generator, die de velden van alle jaren samen vult; ook gebruikt door
        ``build --fit`` om JSON van het ene jaar naar het andere om te zetten.
        """
        el_def = el_def or self.root
        if not el_def.is_complex or not isinstance(data, dict):
            return data, []
        known = {c.name: c for c in el_def.children}
        attrs = {f"@{a}" for a in el_def.attributes}
        out, dropped = {}, []
        for k, v in data.items():
            if k in attrs:
                out[k] = v
            elif k in known:
                sub = f"{path}/{k}" if path else k
                if isinstance(v, list):
                    items = []
                    for item in v:
                        p, d = self.prune(item, known[k], sub)
                        items.append(p)
                        dropped += d
                    out[k] = items
                else:
                    out[k], d = self.prune(v, known[k], sub)
                    dropped += d
            elif v is not None:
                dropped.append(f"{path}/{k}" if path else k)
        return out, dropped

    @property
    def validator(self) -> etree.XMLSchema:
        if self._validator is None:
            self._validator = etree.XMLSchema(self.doc)
        return self._validator


@lru_cache(maxsize=16)
def _load(path: str) -> UpaSchema:
    return UpaSchema(path)


def load_schema(xsd_path: str | Path | None = None, year: int | None = None) -> UpaSchema:
    """Gecachet :class:`UpaSchema` voor een XSD-bestand of een jaar (standaard: nieuwste jaar)."""
    return _load(str(resolve_xsd(xsd_path, year).resolve()))


def schema_for_namespace(namespace: str, xsd_dir: str | Path | None = None) -> UpaSchema:
    """Het schema waarvan de targetNamespace gelijk is aan ``namespace`` (voor ``validate``)."""
    year = namespace_year(namespace)
    if year is None:
        raise ValueError(f"geen UPA-namespace: {namespace!r}")
    schema = load_schema(xsd_for_year(year, xsd_dir))
    if schema.namespace != namespace:
        raise ValueError(f"namespace van het document {namespace} komt niet overeen met de XSD van {year} "
                         f"({schema.namespace})")
    return schema


def __getattr__(name: str):
    # DEFAULT_XSD wordt pas bij gebruik bepaald, zodat de XSD van een nieuw jaar
    # in de map zonder codewijziging de standaard wordt.
    if name == "DEFAULT_XSD":
        return xsd_for_year(latest_year())
    raise AttributeError(name)
