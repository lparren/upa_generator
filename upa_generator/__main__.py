"""Opdrachtregel (CLI).

    python -m upa_generator [--jaar 2024] sample   -o uit.xml [--werknemers 10 --tijdvak MND --periode 3]
    python -m upa_generator [--jaar 2024] jaar     -o uitmap [--werknemers 10 --tijdvak MND]
    python -m upa_generator [--jaar 2024] build    invoer.json -o uitmap [--fit]
        (zonder --jaar: het jaar van DatAanvTv in de invoer)
    python -m upa_generator validate uit.xml ...   (UPA-jaar wordt bepaald uit de namespace)
    python -m upa_generator jaren                  (beschikbare UPA-jaren tonen)

``--jaar`` kiest ``xsd/upa_<jaar>_request.xsd`` (standaard: het nieuwste jaar);
``--xsd`` gebruikt in plaats daarvan een opgegeven XSD-bestand.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from decimal import Decimal
from pathlib import Path

from lxml import etree

from .builder import UpaBuildError, UpaValidationError, UpaXmlBuilder, builder_for_document
from .schema import XSD_DIR, available_xsds, load_schema, resolve_xsd
from .testdata import combineer_tot_een_bericht, generate_sample, generate_year, werknemers_overzicht


def _json_default(o):
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    if isinstance(o, Decimal):
        return str(o)
    raise TypeError(type(o))


def _strip_none(o):
    if isinstance(o, dict):
        return {k: _strip_none(v) for k, v in o.items() if v is not None}
    if isinstance(o, list):
        return [_strip_none(v) for v in o]
    return o


def _write_overzicht(staf, path: Path) -> None:
    rows = werknemers_overzicht(staf)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
        w.writeheader()
        w.writerows(rows)


def _add_nummer_args(sp) -> None:
    sp.add_argument("--testnummers", help="RvIG test-BSN .ods (of CSV met een kolom bsn); "
                                          "standaard: de meegeleverde lijst")
    sp.add_argument("--random-bsn", action="store_true",
                    help="willekeurige BSN's die aan de elfproef voldoen in plaats van de officiële test-BSN's")
    sp.add_argument("--buitenland-pct", type=float, default=10,
                    help="percentage werknemers met een buitenlandse nationaliteit dat in het buitenland "
                         "woont (AdresBuitenland); standaard 10")
    sp.add_argument("--landen", help="ISO-landcodes om uit te kiezen, gescheiden door komma's, bijv. BE,DE,PL "
                                     "(standaard: BE,DE,PL,ES,IT,FR,GB,RO,PT)")


def _landen(arg: str | None):
    return [x.strip().upper() for x in arg.split(",") if x.strip()] if arg else None


OMSCHRIJVING_HELP = ("korte omschrijving voor het VrijeTekst-deel van de bestandsnaam; spaties en "
                     "ongeldige tekens worden '-'. Leeg: gemaakt uit het bericht, bijv. MND20260301")


def _uitvoermap(waarde: str) -> Path:
    if waarde.lower().endswith(".xml"):
        raise ValueError(f"-o is een map, geen bestand ({waarde}); de bestandsnaam wordt "
                         f"UPA_<LhNr>_<IdBer>_<DatTdAanm>_<omschrijving>_UPA.xml")
    return Path(waarde)


def _schrijf_json(data, xml_pad: Path) -> Path:
    pad = xml_pad.with_suffix(".json")
    pad.write_text(json.dumps(_strip_none(data), indent=2, default=_json_default, ensure_ascii=False),
                   encoding="utf-8")
    return pad


def _jaar_uit_invoer(data: dict, xsd_dir=None) -> int | None:
    """UPA-jaar uit de eerste DatAanvTv in de JSON-invoer; None als dat jaar geen XSD heeft."""
    ae = data.get("AdministratieveEenheid") or {}
    blokken = [ae.get("TijdvakAangifte")] + list(ae.get("TijdvakCorrectie") or [])
    for blok in blokken:
        if isinstance(blok, dict) and str(blok.get("DatAanvTv", ""))[:4].isdigit():
            jaar = int(str(blok["DatAanvTv"])[:4])
            return jaar if jaar in available_xsds(xsd_dir) else None
    return None


def _validate(args) -> int:
    """Valideer elk bestand tegen de XSD van zijn eigen jaar (uit de namespace),
    of tegen --xsd / --jaar als die zijn opgegeven."""
    fixed = UpaXmlBuilder(resolve_xsd(args.xsd, args.jaar, args.xsd_dir)) if (args.xsd or args.jaar) else None
    failed = 0
    for f in args.files:
        try:
            tree = etree.parse(str(f))
            builder = fixed or builder_for_document(tree, args.xsd_dir)
            builder.validate(tree)
            print(f"OK      {f}  (UPA {builder.year})")
        except (UpaValidationError, ValueError, OSError, etree.XMLSyntaxError) as e:
            failed += 1
            print(f"ONGELDIG {f}")
            for err in getattr(e, "errors", [str(e)]):
                print(f"        {err}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    def jaar_opties(parser, default):
        parser.add_argument("--jaar", type=int, default=default,
                            help="UPA-jaar; gebruikt xsd/upa_<jaar>_request.xsd en de namespace "
                                 "daarvan (standaard: het nieuwste beschikbare jaar)")
        parser.add_argument("--xsd", default=default, help="opgegeven XSD-bestand (gaat voor --jaar)")
        parser.add_argument("--xsd-dir", default=default,
                            help=f"map met de XSD's per jaar (standaard: {XSD_DIR})")

    p = argparse.ArgumentParser(prog="upa_generator", description="Genereer UPA XML-bestanden.")
    jaar_opties(p, None)
    # --jaar / --xsd / --xsd-dir mogen vóór én na het subcommando staan. In de
    # subcommando's is de standaard SUPPRESS, zodat een waarde van vóór het
    # subcommando niet wordt overschreven als de optie erna ontbreekt.
    gemeenschappelijk = argparse.ArgumentParser(add_help=False)
    jaar_opties(gemeenschappelijk, argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    _add_parser = sub.add_parser
    sub.add_parser = lambda *a, **kw: _add_parser(*a, parents=[gemeenschappelijk], **kw)

    sub.add_parser("jaren", help="toon de beschikbare UPA-jaren, XSD's en namespaces")

    s = sub.add_parser("sample", help="genereer een synthetisch, geldig UPA-bestand")
    s.add_argument("-o", "--output-dir", default=".",
                   help="map voor het XML-bestand (standaard: huidige map); de naam wordt "
                        "UPA_<LhNr>_<IdBer>_<DatTdAanm>_<omschrijving>_UPA.xml")
    s.add_argument("--omschrijving", help=OMSCHRIJVING_HELP)
    s.add_argument("--werknemers", type=int, default=5)
    s.add_argument("--tijdvak", choices=["MND", "VWK"], default="MND")
    s.add_argument("--periode", type=int, default=1, help="1-12 (MND) of 1-13 (VWK)")
    s.add_argument("--seed", type=int, help="startwaarde voor de toevalsgenerator (reproduceerbare uitvoer)")
    s.add_argument("--lhnr", help="loonheffingennummer, bijv. 123456782L01")
    s.add_argument("--werkgever", help="naam van de werkgever (NmIP); standaard een bedrijfsnaam van Faker")
    s.add_argument("--regelingen", help="JSON-bestand met een lijst regelingen (zie README)")
    s.add_argument("--json-out", help="schrijf de invoergegevens ook als JSON (om aan te passen en opnieuw te bouwen)")
    s.add_argument("--overzicht", help="schrijf ook een CSV met BSN en naam per werknemer")
    _add_nummer_args(s)

    j = sub.add_parser("jaar", help="genereer één bestand per tijdvak voor het hele jaar")
    j.add_argument("-o", "--output-dir", required=True, help="map voor de XML-bestanden")
    j.add_argument("--omschrijving", help=OMSCHRIJVING_HELP)
    j.add_argument("--werknemers", type=int, default=5, help="totaal aantal werknemers over het jaar")
    j.add_argument("--tijdvak", choices=["MND", "VWK"], default="MND")
    j.add_argument("--seed", type=int, help="startwaarde voor de toevalsgenerator (reproduceerbare uitvoer)")
    j.add_argument("--lhnr", help="loonheffingennummer, bijv. 123456782L01")
    j.add_argument("--werkgever", help="naam van de werkgever (NmIP); standaard een bedrijfsnaam van Faker")
    j.add_argument("--regelingen", help="JSON-bestand met een lijst regelingen (zie README)")
    j.add_argument("--json", action="store_true", help="schrijf de invoergegevens ook als JSON per tijdvak")
    j.add_argument("--een-bestand", action="store_true",
                   help="schrijf ÉÉN bestand: het laatste (of --actueel) tijdvak als VolledigeAangifte en "
                        "alle eerdere tijdvakken als TijdvakCorrectie")
    j.add_argument("--alleen-correcties", action="store_true",
                   help="schrijf ÉÉN bestand met alleen TijdvakCorrectie-blokken, zonder TijdvakAangifte: "
                        "alle 12 (MND) of 13 (VWK) tijdvakken, of tijdvak 1 t/m --actueel")
    j.add_argument("--actueel", type=int,
                   help="bij --een-bestand: het actuele tijdvak (standaard: het laatste); latere tijdvakken "
                        "vervallen. Bij --alleen-correcties: het laatste tijdvak dat wordt meegenomen")
    _add_nummer_args(j)

    b = sub.add_parser("build", help="bouw UPA XML uit een JSON-bestand")
    b.add_argument("input", help="JSON-invoerbestand")
    b.add_argument("-o", "--output-dir", default=".",
                   help="map voor het XML-bestand (standaard: huidige map); de naam wordt "
                        "UPA_<LhNr>_<IdBer>_<DatTdAanm>_<omschrijving>_UPA.xml")
    b.add_argument("--omschrijving", help=OMSCHRIJVING_HELP)
    b.add_argument("--no-validate", action="store_true", help="sla de XSD-validatie over")
    b.add_argument("--fit", action="store_true",
                   help="laat elementen weg die de XSD van het gekozen jaar niet kent (bijv. om een "
                        "JSON-bestand van een ander jaar om te zetten) in plaats van te stoppen; elementen "
                        "die in dat jaar verplicht zijn, moeten wel in de invoer staan")

    v = sub.add_parser("validate", help="valideer bestaande UPA XML-bestanden")
    v.add_argument("files", nargs="+")

    args = p.parse_args(argv)

    if args.cmd == "jaren":
        xsds = available_xsds(args.xsd_dir)
        if not xsds:
            print(f"Geen upa_<jaar>_request.xsd-bestanden in {args.xsd_dir or XSD_DIR}", file=sys.stderr)
            return 1
        for year, path in xsds.items():
            s = load_schema(path)
            print(f"{year}  {path.name:28} {s.namespace}")
        return 0

    try:
        if args.cmd == "validate":
            return _validate(args)
        jaar = args.jaar
        if args.cmd == "build":
            data = json.loads(Path(args.input).read_text("utf-8"))
            if not (args.xsd or args.jaar or args.fit):
                # Zonder --jaar: het jaar van de tijdvakken in de invoer (als die XSD er is),
                # zodat bijv. een JSON-bestand van 2026 ook na de komst van 2027 blijft werken.
                jaar = _jaar_uit_invoer(data, args.xsd_dir)
        xsd = resolve_xsd(args.xsd, jaar, args.xsd_dir)
        builder = UpaXmlBuilder(xsd)
        print(f"UPA {builder.year} ({xsd.name}, namespace {builder.ns})")
        if args.cmd == "sample":
            regelingen = json.loads(Path(args.regelingen).read_text("utf-8")) if args.regelingen else None
            data, staf = generate_sample(
                werknemers=args.werknemers, tijdvak_code=args.tijdvak, periode=args.periode,
                regelingen=regelingen, seed=args.seed, loonheffingennummer=args.lhnr,
                werkgever=args.werkgever, xsd_path=xsd,
                testnummers=args.testnummers, random_bsn=args.random_bsn,
                buitenland_pct=args.buitenland_pct / 100, landen=_landen(args.landen), return_werknemers=True,
            )
            pad = builder.write_to_dir(data, _uitvoermap(args.output_dir), args.omschrijving)
            if args.overzicht:
                _write_overzicht(staf, Path(args.overzicht))
            if args.json_out:
                Path(args.json_out).write_text(
                    json.dumps(_strip_none(data), indent=2, default=_json_default, ensure_ascii=False),
                    encoding="utf-8",
                )
            print(f"Geschreven: {pad} ({args.werknemers} werknemers, {args.tijdvak} {args.periode}) - geldig")

        elif args.cmd == "jaar":
            regelingen = json.loads(Path(args.regelingen).read_text("utf-8")) if args.regelingen else None
            out = _uitvoermap(args.output_dir)
            out.mkdir(parents=True, exist_ok=True)
            reeks, staf = generate_year(
                werknemers=args.werknemers, tijdvak_code=args.tijdvak, regelingen=regelingen,
                seed=args.seed, loonheffingennummer=args.lhnr, werkgever=args.werkgever,
                xsd_path=xsd, testnummers=args.testnummers, random_bsn=args.random_bsn,
                buitenland_pct=args.buitenland_pct / 100, landen=_landen(args.landen),
                return_werknemers=True,
            )
            overzicht = out / "werknemers.csv"
            _write_overzicht(staf, overzicht)
            print(f"Geschreven: {overzicht} (BSN, naam per werknemer)")
            if args.alleen_correcties:
                data = combineer_tot_een_bericht(reeks, args.actueel, alleen_correcties=True)
                pad = builder.write_to_dir(data, out, args.omschrijving)
                if args.json:
                    _schrijf_json(data, pad)
                corr = data["AdministratieveEenheid"]["TijdvakCorrectie"]
                print(f"Geschreven: {pad} ({len(corr)} TijdvakCorrectie, {corr[0]['DatAanvTv']} - "
                      f"{corr[-1]['DatEindTv']}, geen TijdvakAangifte) - geldig")
                return 0
            if args.een_bestand:
                data = combineer_tot_een_bericht(reeks, args.actueel)
                tv_act = next(tv for tv, _ in reeks if tv.nummer == (args.actueel or reeks[-1][0].nummer))
                pad = builder.write_to_dir(data, out, args.omschrijving)
                if args.json:
                    _schrijf_json(data, pad)
                n_corr = len(data["AdministratieveEenheid"].get("TijdvakCorrectie", []))
                print(f"Geschreven: {pad} (VolledigeAangifte {tv_act.start} - {tv_act.eind} "
                      f"+ {n_corr} TijdvakCorrectie) - geldig")
                return 0
            for tv, data in reeks:
                pad = builder.write_to_dir(data, out, args.omschrijving)
                if args.json:
                    _schrijf_json(data, pad)
                n = len(data["AdministratieveEenheid"]["TijdvakAangifte"]["VolledigeAangifte"]["InkomstenverhoudingInitieel"])
                print(f"Geschreven: {pad} ({tv.start} - {tv.eind}, {n} ikv's) - geldig")

        elif args.cmd == "build":
            if args.fit:
                data, dropped = builder.fit(data)
                for d in dropped:
                    print(f"  weggelaten (niet in UPA {builder.year}): {d}")
            pad = builder.write_to_dir(data, _uitvoermap(args.output_dir), args.omschrijving,
                                       validate=not args.no_validate)
            print(f"Geschreven: {pad}" + ("" if args.no_validate else " - geldig"))

    except (UpaBuildError, UpaValidationError, ValueError, FileNotFoundError) as e:
        print(f"Fout: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
