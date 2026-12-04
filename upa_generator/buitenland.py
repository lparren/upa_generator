"""Buitenlandse namen en adressen voor werknemers die buiten Nederland wonen.

``nat`` is de 4-cijferige code uit BRP Tabel 32 (Nationaliteitentabel, RvIG);
``land`` is de ISO 3166 alpha-2 landcode die in AdresBuitenland/LandCd staat.
De veldlengtes volgen de XSD (Str/Woonpl/Reg max. 24, HuisNr max. 9, Pc max. 9).
"""
from __future__ import annotations

import random

NAT_NEDERLANDSE = "0001"

LANDEN: dict[str, dict] = {
    "BE": {
        "nat": "0052", "nat_oms": "Belgische", "gewicht": 25,
        "namen": ["Peeters", "Janssens", "Maes", "Jacobs", "Mertens", "Willems", "Claes", "Goossens"],
        "straten": ["Kerkstraat", "Stationsstraat", "Meir", "Veldstraat", "Grote Markt", "Nieuwstraat"],
        "plaatsen": [("2000", "Antwerpen", "Antwerpen"), ("9000", "Gent", "Oost-Vlaanderen"),
                     ("3500", "Hasselt", "Limburg"), ("2300", "Turnhout", "Antwerpen"),
                     ("3600", "Genk", "Limburg")],
        "huisnr": "num",
    },
    "DE": {
        "nat": "0055", "nat_oms": "Burger van de Bondsrepubliek Duitsland", "gewicht": 25,
        "namen": ["Müller", "Schmidt", "Schneider", "Fischer", "Weber", "Becker", "Hoffmann", "Wagner"],
        "straten": ["Hauptstraße", "Bahnhofstraße", "Schulstraße", "Gartenstraße", "Dorfstraße"],
        "plaatsen": [("47533", "Kleve", "Nordrhein-Westfalen"), ("52062", "Aachen", "Nordrhein-Westfalen"),
                     ("48143", "Münster", "Nordrhein-Westfalen"), ("26789", "Leer", "Niedersachsen"),
                     ("46395", "Bocholt", "Nordrhein-Westfalen")],
        "huisnr": "num_letter",
    },
    "PL": {
        "nat": "0072", "nat_oms": "Poolse", "gewicht": 15,
        "namen": ["Nowak", "Wiśniewski", "Wójcik", "Kowalczyk", "Kamiński", "Lewandowski", "Zieliński"],
        "straten": ["ul. Marszałkowska", "ul. Długa", "ul. Polna", "ul. Lipowa", "ul. Słoneczna"],
        "plaatsen": [("00-950", "Warszawa", "Mazowieckie"), ("31-005", "Kraków", "Małopolskie"),
                     ("80-001", "Gdańsk", "Pomorskie"), ("50-001", "Wrocław", "Dolnośląskie")],
        "huisnr": "slash",
    },
    "ES": {
        "nat": "0077", "nat_oms": "Spaanse", "gewicht": 7,
        "namen": ["García", "Martínez", "López", "Sánchez", "Fernández", "González"],
        "straten": ["Calle Mayor", "Calle de Alcalá", "Avenida Diagonal", "Calle Real"],
        "plaatsen": [("28013", "Madrid", "Madrid"), ("08001", "Barcelona", "Cataluña"),
                     ("46001", "Valencia", "Comunidad Valenciana")],
        "huisnr": "num",
    },
    "IT": {
        "nat": "0064", "nat_oms": "Italiaanse", "gewicht": 7,
        "namen": ["Rossi", "Russo", "Ferrari", "Esposito", "Bianchi", "Romano"],
        "straten": ["Via Roma", "Via Garibaldi", "Corso Italia", "Via Dante"],
        "plaatsen": [("00184", "Roma", "Lazio"), ("20121", "Milano", "Lombardia"),
                     ("10121", "Torino", "Piemonte")],
        "huisnr": "num",
    },
    "FR": {
        "nat": "0057", "nat_oms": "Franse", "gewicht": 7,
        "namen": ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Petit"],
        "straten": ["Rue de la Paix", "Rue Victor Hugo", "Avenue Jean Jaurès", "Rue Pasteur"],
        "plaatsen": [("75011", "Paris", "Île-de-France"), ("59000", "Lille", "Hauts-de-France"),
                     ("69001", "Lyon", "Auvergne-Rhône-Alpes")],
        "huisnr": "num",
    },
    "GB": {
        "nat": "0060", "nat_oms": "Brits burger", "gewicht": 6,
        "namen": ["Smith", "Jones", "Williams", "Taylor", "Brown", "Davies"],
        "straten": ["High Street", "Station Road", "Church Lane", "Victoria Road"],
        "plaatsen": [("M1 1AE", "Manchester", "Greater Manchester"), ("LS1 4AP", "Leeds", "West Yorkshire"),
                     ("BS1 4DJ", "Bristol", "Bristol")],
        "huisnr": "num",
    },
    "RO": {
        "nat": "0074", "nat_oms": "Roemeense", "gewicht": 5,
        "namen": ["Popescu", "Ionescu", "Popa", "Dumitru", "Stan", "Constantin"],
        "straten": ["Strada Mihai Eminescu", "Bulevardul Unirii", "Strada Florilor"],
        "plaatsen": [("010011", "București", "București"), ("400001", "Cluj-Napoca", "Cluj"),
                     ("700001", "Iași", "Iași")],
        "huisnr": "num",
    },
    "PT": {
        "nat": "0073", "nat_oms": "Portugese", "gewicht": 3,
        "namen": ["Silva", "Santos", "Ferreira", "Pereira", "Oliveira", "Costa"],
        "straten": ["Rua Augusta", "Avenida da Liberdade", "Rua do Carmo"],
        "plaatsen": [("1100-148", "Lisboa", "Lisboa"), ("4000-322", "Porto", "Porto")],
        "huisnr": "num",
    },
}


def _huisnr(rng: random.Random, stijl: str) -> str:
    n = rng.randint(1, 180)
    if stijl == "num_letter" and rng.random() < 0.25:
        return f"{n}{rng.choice('abc')}"
    if stijl == "slash":
        return f"{n}/{rng.randint(1, 60)}"
    return str(n)


def kies_land(rng: random.Random, landen: list[str] | None = None) -> str:
    codes = landen or list(LANDEN)
    return rng.choices(codes, weights=[LANDEN[c]["gewicht"] for c in codes])[0]


def buitenlandse_persoon(rng: random.Random, land: str) -> dict:
    """Naam, nationaliteit en AdresBuitenland voor iemand die in ``land`` woont."""
    info = LANDEN[land]
    pc, woonpl, regio = rng.choice(info["plaatsen"])
    return {
        "achternaam": rng.choice(info["namen"]),
        "nat": info["nat"],
        "land": land,
        "adres": {
            "Str": rng.choice(info["straten"]),
            "HuisNr": _huisnr(rng, info["huisnr"]),
            "Pc": pc,
            "Woonpl": woonpl,
            "Reg": regio,
            "LandCd": land,
        },
    }
