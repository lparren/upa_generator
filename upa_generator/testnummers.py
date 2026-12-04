"""Officiële test-BSN's (RvIG "omnummertabel").

Standaard wordt de meegeleverde CSV in ``data/`` gebruikt. Die komt uit
"Test burgerservicenummers en A-nummers inclusief omnummertabel" (.ods), met de
selectie die de toelichting van RvIG aanraadt voor algemeen testen:

Test-BSN 910 t/m 1840, 9 cijfers, voldoet aan de elfproef, zonder de nummers
"Gereserveerd voor RNI Proefomgeving".

Een nieuwere versie van de .ods kan worden opgegeven met ``--testnummers``
(vereist ``pandas`` en ``odfpy``), of een CSV met een kolom ``bsn``.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class TestNummers:
    bsn: tuple[str, ...]


def _read_csv(path: Path, column: str) -> list[str]:
    with path.open(newline="", encoding="utf-8") as f:
        return [row[column].strip() for row in csv.DictReader(f) if row.get(column, "").strip()]


def _read_ods(path: Path) -> TestNummers:
    try:
        import pandas as pd
    except ImportError as e:  # pragma: no cover
        raise ImportError("Voor het inlezen van .ods zijn pandas en odfpy nodig: pip install pandas odfpy") from e
    from .testdata import elfproef_ok

    b = pd.read_excel(path, engine="odf", sheet_name="Test-BSN's", dtype=str)
    b = b.iloc[:, :4]
    b.columns = ["omschrijving", "bsn", "oud", "gebruik"]
    nr = b["omschrijving"].str.extract(r"(\d+)\s*$")[0].astype(float)
    b = b[(nr >= 910)
          & b["bsn"].str.fullmatch(r"\d{9}", na=False)
          & ~b["gebruik"].fillna("").str.contains("RNI")]
    return TestNummers(tuple(x for x in b["bsn"] if elfproef_ok(x)))


@lru_cache(maxsize=4)
def load_testnummers(path: str | None = None) -> TestNummers:
    """Laad de test-BSN's (meegeleverde CSV, een .ods of een CSV met een kolom ``bsn``)."""
    if path is None:
        return TestNummers(tuple(_read_csv(DATA_DIR / "test_bsn.csv", "bsn")))
    p = Path(path)
    if p.suffix.lower() == ".ods":
        return _read_ods(p)
    return TestNummers(tuple(_read_csv(p, "bsn")))
