"""Genereer XML-bestanden voor de Uniforme Pensioenaangifte (UPA) uit Python-data of JSON."""
from .builder import UpaBuildError, UpaValidationError, UpaXmlBuilder, builder_for_document
from .schema import (UpaSchema, available_xsds, available_years, latest_year, load_schema,
                     schema_for_namespace, xsd_for_year)
from .testdata import combineer_tot_een_bericht, elfproef_ok, generate_sample, generate_year, tijdvak, werknemers_overzicht
from .testnummers import load_testnummers
from .nepdata import NepData
from .bestandsnaam import maak_bestandsnaam

__version__ = "1.2.0"
__all__ = [
    "UpaXmlBuilder", "UpaBuildError", "UpaValidationError",
    "builder_for_document", "UpaSchema", "load_schema", "schema_for_namespace",
    "available_xsds", "available_years", "latest_year", "xsd_for_year",
    "generate_sample", "generate_year", "combineer_tot_een_bericht", "tijdvak", "werknemers_overzicht", "load_testnummers", "elfproef_ok", "NepData", "maak_bestandsnaam",
]
