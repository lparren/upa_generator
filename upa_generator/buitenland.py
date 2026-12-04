"""Referentiegegevens voor werknemers die buiten Nederland wonen.

Namen en adressen worden met Faker gemaakt (zie ``nepdata.py``); hier staat
alleen wat Faker niet kent:

* ``nat``: de 4-cijferige code uit BRP Tabel 32 (Nationaliteitentabel, RvIG);
* ``nat_oms``: de omschrijving uit die tabel;
* ``locale``: de Faker-locale voor namen en adressen in dat land;
* ``gewicht``: hoe vaak het land gekozen wordt (relatief).

De sleutel is de ISO 3166 alpha-2 landcode die in AdresBuitenland/LandCd staat.
Een land toevoegen = een regel toevoegen met een Faker-locale die bestaat.
"""
from __future__ import annotations

import random

NAT_NEDERLANDSE = "0001"
LOCALE_NEDERLAND = "nl_NL"

LANDEN: dict[str, dict] = {
    "BE": {"nat": "0052", "nat_oms": "Belgische", "locale": "nl_BE", "gewicht": 25},
    "DE": {"nat": "0055", "nat_oms": "Burger van de Bondsrepubliek Duitsland", "locale": "de_DE", "gewicht": 25},
    "PL": {"nat": "0072", "nat_oms": "Poolse", "locale": "pl_PL", "gewicht": 15},
    "ES": {"nat": "0077", "nat_oms": "Spaanse", "locale": "es_ES", "gewicht": 7},
    "IT": {"nat": "0064", "nat_oms": "Italiaanse", "locale": "it_IT", "gewicht": 7},
    "FR": {"nat": "0057", "nat_oms": "Franse", "locale": "fr_FR", "gewicht": 7},
    "GB": {"nat": "0060", "nat_oms": "Brits burger", "locale": "en_GB", "gewicht": 6},
    "RO": {"nat": "0074", "nat_oms": "Roemeense", "locale": "ro_RO", "gewicht": 5},
    "PT": {"nat": "0073", "nat_oms": "Portugese", "locale": "pt_PT", "gewicht": 3},
}


def kies_land(rng: random.Random, landen: list[str] | None = None) -> str:
    codes = landen or list(LANDEN)
    return rng.choices(codes, weights=[LANDEN[c]["gewicht"] for c in codes])[0]
