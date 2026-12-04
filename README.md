# upa_generator

Genereert XML-bestanden voor de Uniforme Pensioenaangifte (UPA) voor meerdere UPA-jaren.
Elk jaar heeft een eigen XSD in `xsd/` en een eigen namespace
(`http://www.pensioenfederatie.nl/uniformePensioenAangifte/<jaar>/01`). Elk bestand wordt
gecontroleerd tegen de XSD van dat jaar voordat het wordt weggeschreven.

## Installatie

```bash
pip install -r requirements.txt      # lxml en Faker (plus pytest voor de tests)
```

## UPA-jaren

```bash
python -m upa_generator jaren
#   2020  upa_2020_request.zip   http://www.pensioenfederatie.nl/uniformePensioenAangifte/2020/01
#   2021  upa_2021_request.xsd   .../2021/01
#   2022  upa_2022_request.xsd   .../2022/01
#   ...
#   2026  upa_2026_request.xsd   .../2026/01
#   2027  upa_2027_request.xsd   .../2027/01
```

* `--jaar JJJJ` (vóór of na het subcommando) kiest `xsd/upa_JJJJ_request.xsd` (of een
  `upa_JJJJ_request.zip` waarin die zit). Zonder `--jaar` wordt het nieuwste jaar gebruikt.
* `--xsd bestand.xsd` gebruikt in plaats daarvan een opgegeven XSD; `--xsd-dir` (of de
  omgevingsvariabele `UPA_XSD_DIR`) wijst naar een andere map met XSD's.
* Nieuw jaar: zet `upa_<jaar>_request.xsd` in `xsd/`. Er is geen codewijziging nodig; het
  nieuwe jaar wordt automatisch de standaard.
* `validate` kiest de XSD op basis van de namespace van elk bestand, zodat bestanden van
  verschillende jaren in één keer gecontroleerd kunnen worden. Met `--jaar` wordt alleen
  tegen dat jaar gecontroleerd, en een bestand met de namespace van een ander jaar wordt als
  ongeldig gemeld.

**Hoe verschillen tussen jaren worden afgehandeld.** Alles komt uit de gekozen XSD:
namespace, elementvolgorde, welke elementen bestaan, welke verplicht zijn, het aantal
decimalen (`fractionDigits`) en, waar aanwezig, de toegestane tijdvakdatums. De generator
vult de elementen van alle jaren samen en laat weg wat de XSD van het gekozen jaar niet
kent. De belangrijkste structurele verschillen:

| Jaar | Verschillen die voor de generator van belang zijn |
|---|---|
| 2020 | `ExtrSal` en `OpgRchtExtrSal` verplicht; `RekNr` en `PartnerNatuurlijkPersoon` bestaan; geen `OpnAvwb`/`OpbAvwb`, `IndEindDln`, `TaalVoorkeur`, `IndPubAanOnbepTd` |
| 2021 | Als 2020, plus `IndPubAanOnbepTd` (optioneel) en code 53 voor `SrtIV` |
| 2022 | `ExtrSal` vervallen; `OpnAvwb`/`OpbAvwb`, `IndEindDln`, `TaalVoorkeur` toegevoegd; nog geen `IndGenReg` |
| 2023 | `IndGenReg` toegevoegd (verplicht); `IndMeet` bestaat; nog geen `TotPersReg` |
| 2024 | `TotPersReg` toegevoegd (verplicht), `IndMeet` vervallen |
| 2025 | `VerlofUReg` toegevoegd (optioneel) |
| 2026 | Herzien in lijn met de XSD van de Loonaangifte (types hernoemd naar `UPA…`); adres is een verplichte keuze; codelijsten voor `DatAanvTv`/`DatEindTv` |
| 2027 | Als 2026, met de codelijsten `DatAanvTv`/`DatEindTv` voor 2027; in `Verlof` is één van `UrenVerl`/`PercVerl` verplicht (in 2026: hoogstens één). De generator vult `Verlof` niet; bij eigen JSON-invoer controleert de validatie dit |

Vierwekentijdvakken (VWK) worden voor elk jaar met dezelfde regel berekend: tijdvak 1 loopt
van 1 januari tot en met de zondag van ISO-week 4, tijdvak 2–12 zijn vier weken vanaf de
maandag van ISO-week 5, 9, …, 45, en tijdvak 13 loopt van de maandag van week 49 tot en met
31 december. Sinds 2026 staan de toegestane datums ook in de XSD (MND en VWK samen in één
codelijst); de berekende datums worden daartegen gecontroleerd en geven een duidelijke fout
als ze er niet in staan. De VWK-tijdvakken zijn niet uit die codelijst af te leiden: in 2027
vallen de VWK-grenzen van 1 februari en 1 maart samen met het begin van een maand.

## Bestandsnamen

Gegenereerde bestanden krijgen altijd een naam volgens de UPA-conventie:

```
UPA_<LhNr>_<IdBer>_<DatTdAanm>_<VrijeTekst>_UPA.xml
UPA_863972500L01_dc2574bdb94067edfe175330a11d459a_20260205_09000000_Test-acceptatie-maart_UPA.xml
```

* `LhNr`, `IdBer` en `DatTdAanm` komen uit het bericht zelf.
* `DatTdAanm` staat als `YYYYMMDD_HH24MISSFF` (`FF` = honderdsten van seconden), zonder
  tijdzone. Een tijdzone in het bericht wordt weggelaten; de tijd blijft zoals hij er staat.
* `VrijeTekst` geef je op met `--omschrijving`. Zonder `--omschrijving` wordt die uit het
  bericht gemaakt: `MND20260301` (tijdvakcode + begindatum),
  `MND20261201-plus-11-correcties` (bij `--een-bestand`),
  `correcties-MND20260101-tm-20261201` (bij `--alleen-correcties`) of
  `correctie-MND20260201` (één correctie).
* Geen spaties: spaties, tekens die niet in een bestandsnaam mogen en `_` in de
  omschrijving worden `-`.
* Maximaal 1000 tekens; zo nodig wordt de omschrijving ingekort.
* `-o` is bij `sample`, `jaar` en `build` een **map** (bij `sample` en `build` standaard de
  huidige map). Met `--json` / `--json-out` krijgt het JSON-bestand dezelfde naam met `.json`
  (bij `--json-out` kies je zelf de naam).

## Opdrachtregel

```bash
# Synthetisch testbestand: 10 werknemers, maart, maandaangifte (MND)
python -m upa_generator sample -o out --werknemers 10 --tijdvak MND --periode 3

# Vierwekelijks (VWK), tijdvak 13, reproduceerbaar, en de invoer ook als JSON wegschrijven
python -m upa_generator sample -o out --tijdvak VWK --periode 13 --seed 42 --json-out invoer.json --omschrijving "VWK 13 test"

# Heel jaar: één bestand per tijdvak (12 x MND of 13 x VWK) in één map
python -m upa_generator jaar -o out/2027 --werknemers 25 --tijdvak MND --seed 1
#   -> out/2027/UPA_<LhNr>_<IdBer>_<DatTdAanm>_MND20270101_UPA.xml ... _MND20271201_UPA.xml
#      (--json schrijft ook de JSON per tijdvak)
#   -> out/2027/werknemers.csv   (BSN, naam, datums per werknemer)

# Heel jaar in ÉÉN bestand: laatste tijdvak als VolledigeAangifte + eerdere tijdvakken als TijdvakCorrectie
python -m upa_generator jaar -o out/2027 --werknemers 25 --een-bestand
#   -> out/2027/UPA_..._MND20271201-plus-11-correcties_UPA.xml   (dec + 11 correcties; VWK: tijdvak 13 + 12)
python -m upa_generator jaar -o out/2027 --een-bestand --actueel 6   # juni + correcties jan-mei

# Heel jaar in ÉÉN bestand met ALLEEN correcties (geen TijdvakAangifte): 12 x MND of 13 x VWK
python -m upa_generator jaar -o out/2027 --werknemers 25 --alleen-correcties
#   -> out/2027/UPA_..._correcties-MND20270101-tm-20271201_UPA.xml
python -m upa_generator jaar -o out/2027 --tijdvak VWK --alleen-correcties              # 13 correcties
python -m upa_generator jaar -o out/2027 --alleen-correcties --actueel 6               # correcties jan-jun

# XML bouwen uit eigen JSON (bijvoorbeeld een export uit het salarissysteem)
python -m upa_generator build examples/correctie_input.json -o out --omschrijving correctie-februari

# Bestaande bestanden valideren (elk tegen de XSD van het eigen jaar)
python -m upa_generator validate *.xml

# Eerdere UPA-jaren
python -m upa_generator --jaar 2024 sample -o out/2024 --periode 3
python -m upa_generator --jaar 2022 jaar -o out/2022 --tijdvak VWK --een-bestand

# JSON van een ander jaar omzetten: elementen weglaten die het doeljaar niet kent
python -m upa_generator --jaar 2025 build invoer_2026.json -o out/2025 --fit
```

Zonder `--jaar` gebruikt `build` het jaar van de eerste `DatAanvTv` in de JSON (als daar een
XSD voor is), zodat bijvoorbeeld `examples/correctie_input.json` (2026) ook na de komst van
de XSD van 2027 werkt. Met `--fit` of zonder bruikbare datum is de standaard het nieuwste jaar.

`build` is standaard streng: een element dat in het gekozen jaar niet bestaat, geeft een
foutmelding. `--fit` laat zulke elementen weg (en toont ze). Elementen die in het doeljaar
verplicht zijn maar in de invoer ontbreken, worden niet toegevoegd; die meldt de validatie.

Bij `jaar` komen dezelfde werknemers (BSN, NumIV, salaris, adres) in elk tijdvak terug.
Ongeveer 15% komt in de loop van het jaar in dienst en 10% gaat uit dienst (met `DatEind` en
`IndEindDln=J` in het tijdvak van uitdiensttreding); ze staan alleen in de tijdvakken waarin
ze in dienst zijn. `LhNr` en `RelNr` blijven het hele jaar gelijk. Elk bestand krijgt een eigen
`IdBer`, en `DatTdAanm` ligt 5 dagen na het einde van het tijdvak. Vakantiegeld (`VakBsl`)
wordt uitbetaald in het tijdvak waarin 31 mei valt.

**Eén bestand met meerdere tijdvakken:** de XSD staat per bestand één `TijdvakAangifte` (met
de `VolledigeAangifte`) toe, gevolgd door `TijdvakCorrectie`-blokken voor eerdere tijdvakken.
Met `--een-bestand` wordt elk eerder tijdvak een `TijdvakCorrectie` met de bijbehorende
`TotaalRegelingen` en alle `InkomstenverhoudingInitieel`-records. Er wordt geen
`SaldoCorrectiesVoorgaandAangifteTijdvak` toegevoegd: de correcties herhalen de oorspronkelijke
cijfers, dus het saldo is 0. In Python: `combineer_tot_een_bericht(reeks, actueel=None)`.

**Alleen correcties:** de XSD staat ook een bericht toe met alleen `TijdvakCorrectie`-blokken
(1 tot 13), zonder `TijdvakAangifte`. Met `--alleen-correcties` worden alle tijdvakken van het
jaar een `TijdvakCorrectie` (12 bij MND, 13 bij VWK), of tijdvak 1 t/m `--actueel`. Het
`Bericht` (IdBer, DatTdAanm) hoort bij het laatste tijdvak. In Python:
`combineer_tot_een_bericht(reeks, alleen_correcties=True)`.

In Python geeft `generate_year(werknemers=25, tijdvak_code="MND", seed=1)` een lijst met
`(tijdvak, data)`; met `return_werknemers=True` krijg je `(lijst, werknemers)`.

## Test-BSN's

Werknemers krijgen BSN's uit de officiële RvIG-lijst
"Test burgerservicenummers en A-nummers inclusief omnummertabel". Deze nummers kunnen nooit
van echte personen zijn. De meegeleverde selectie (`upa_generator/data/test_bsn.csv`) volgt
de toelichting van RvIG: Test-BSN 910 t/m 1840 (de reeks `99999…` plus de `7998…`-nummers van
Testdorp), die aan de elfproef voldoen, zonder de RNI-reserveringen. Dat zijn 807 BSN's. Elke
werknemer krijgt een uniek BSN.

* `--testnummers bestand.ods` gebruikt een nieuwere versie van de lijst (vereist
  `pip install pandas odfpy`). Een CSV met een kolom `bsn` werkt ook.
* `--random-bsn` gebruikt in plaats daarvan willekeurige nummers die aan de elfproef voldoen.
* Maximaal 807 werknemers per run met de standaardlijst.

## Namen en adressen (Faker)

Namen, voorletters, adressen, functies, de werkgeversnaam, de contactpersoon en het
telefoonnummer komen van [Faker](https://faker.readthedocs.io), met de locale van het
woonland (`nl_NL` voor Nederland, `de_DE` voor Duitsland, enz.). De code staat in
`upa_generator/nepdata.py`.

* De voornamen passen bij `Gesl` (1 = man, 2 = vrouw); `Voorl` zijn de beginletters ervan.
* Faker levert Nederlandse achternamen mét voorvoegsel; dat wordt gesplitst in `Voorv`
  ("van der") en `SignNm` ("Sloot").
* Maximale lengtes (straat en woonplaats 24, voorletters 6, voorvoegsel 10, ...) komen uit
  de XSD. Is een Faker-waarde te lang, dan wordt een nieuwe gevraagd en in het uiterste
  geval ingekort. De Nederlandse postcode volgt het XSD-patroon `1234AB`.
* `TelNr` bevat alleen cijfers, zoals de XSD-toelichting vraagt.
* Zonder `--werkgever` maakt Faker de bedrijfsnaam (`NmIP`); bij `jaar` is dat het hele
  jaar dezelfde.
* `--seed` maakt ook de Faker-gegevens reproduceerbaar, zolang dezelfde Faker-versie is
  geïnstalleerd.

Beperkingen van Faker: postcode, woonplaats en regio zijn los van elkaar gekozen en horen
dus niet echt bij elkaar, en functienamen zijn Engelstalig (Faker heeft geen Nederlandse
beroepenlijst).

## Buitenlandse werknemers

Standaard heeft 10% van de werknemers (afgerond, minimaal 1) een buitenlandse nationaliteit
en woont in het buitenland:

* Naam en adres van Faker in de locale van het woonland (met diakrieten: Müller, Wiśniewski, García, …).
* `Nat` gebruikt de code uit BRP Tabel 32 (Nationaliteitentabel). Nederlandse werknemers krijgen `0001`.
* `AdresBuitenland` met `Str`, `HuisNr`, `Pc`, `Woonpl`, `Reg` en `LandCd` (ISO 3166 alpha-2),
  in de stijl van het land zelf (bijvoorbeeld een Poolse postcode `43-684` en huisnummer `24/33`).
  `Reg` komt van Faker's `administrative_unit` (provincie, deelstaat, regio).

| LandCd | Nat | Nationaliteit | Faker-locale | Gewicht |
|---|---|---|---|---|
| BE | 0052 | Belgische | nl_BE | 25 |
| DE | 0055 | Burger van de Bondsrepubliek Duitsland | de_DE | 25 |
| PL | 0072 | Poolse | pl_PL | 15 |
| ES | 0077 | Spaanse | es_ES | 7 |
| IT | 0064 | Italiaanse | it_IT | 7 |
| FR | 0057 | Franse | fr_FR | 7 |
| GB | 0060 | Brits burger | en_GB | 6 |
| RO | 0074 | Roemeense | ro_RO | 5 |
| PT | 0073 | Portugese | pt_PT | 3 |

`--buitenland-pct 20` wijzigt het aandeel (`0` = iedereen Nederlands en woonachtig in NL), en
`--landen BE,DE` beperkt de landen. De overzichts-CSV toont per werknemer nationaliteit,
woonland en woonplaats. De tabel hierboven (Tabel 32-codes, locale, gewicht) staat in
`upa_generator/buitenland.py`; een land toevoegen is één regel met een bestaande Faker-locale.

Opties van `sample`: `--werknemers`, `--tijdvak MND|VWK`, `--periode`, `--seed`, `--lhnr`,
`--werkgever`, `--regelingen regelingen.json`, `--json-out`, `--overzicht werknemers.csv`,
`--testnummers`, `--random-bsn`, `--buitenland-pct`, `--landen`. Gebruik `--jaar` of `--xsd`
voor een ander UPA-jaar.

Voorbeeld `regelingen.json`:

```json
[
  {"RegKnmrk": "OPNP", "RelNrAansl": "AANSL001", "premie_pct": 0.245, "wkn_aandeel": 0.375, "franchise_jaar": 18475},
  {"RegKnmrk": "AOP",  "premie_pct": 0.008, "wkn_aandeel": 0.0, "franchise_jaar": 18475}
]
```

## Python

```python
from upa_generator import UpaXmlBuilder, generate_sample, available_years, builder_for_document

builder = UpaXmlBuilder(year=2024)              # nieuwste jaar: UpaXmlBuilder(); of UpaXmlBuilder("andere.xsd")
data = generate_sample(werknemers=5, tijdvak_code="MND", periode=1, seed=1, jaar=2024)
data["AdministratieveEenheid"]["NmIP"] = "Mijn Werkgever B.V."
pad = builder.write_to_dir(data, "out", "mijn test")   # valideert tegen de XSD van 2024
# -> out/UPA_<LhNr>_<IdBer>_<DatTdAanm>_mijn-test_UPA.xml
# builder.write(data, "eigen_naam.xml") schrijft naar een zelfgekozen pad

available_years()                               # [2020, 2021, ..., 2026, 2027]
builder_for_document(pad).year                  # 2024, uit de namespace
data, weggelaten = UpaXmlBuilder(year=2025).fit(data)   # elementen weglaten die 2025 niet kent
```

## Invoerformaat (JSON / dict)

* Sleutels zijn de elementnamen uit de XSD (`Bericht`, `AdministratieveEenheid`,
  `TijdvakAangifte`, `InkomstenverhoudingInitieel`, ...). De volgorde maakt niet uit:
  de generator schrijft de elementen in de volgorde die de XSD voorschrijft.
* Herhaalbare elementen krijgen een lijst, enkele elementen een object of waarde.
* Attributen beginnen met `@` (`"@Version": "1.0"`).
* `true`/`false` worden `J`/`N`. Bedragen, uren en percentages krijgen het aantal decimalen
  uit de XSD (`fractionDigits`, 2 in alle huidige jaren). `null` wordt overgeslagen.
* Onbekende sleutels (typefouten) geven een duidelijke foutmelding. Ongeldige waarden geven
  de validatiefouten van de XSD met regelnummers.

Alle berichtvarianten uit de XSD worden ondersteund: `VolledigeAangifte`, `AanvullendeAangifte`,
`TijdvakCorrectie` (met of zonder actueel tijdvak), `InkomstenverhoudingIntrekking`
en `SaldoCorrectiesVoorgaandAangifteTijdvak`. Zie `examples/`.

## Opbouw

| Bestand | Doel |
|---|---|
| `upa_generator/schema.py` | Vindt de XSD per jaar in `xsd/`; leest elementvolgorde, types, decimalen, opsommingen en namespace |
| `upa_generator/builder.py` | dict/JSON → XML + XSD-validatie |
| `upa_generator/testnummers.py` + `data/` | Officiële test-BSN's van RvIG |
| `upa_generator/nepdata.py` | Namen, adressen, functies, werkgever, contactpersoon en telefoonnummer via Faker |
| `upa_generator/buitenland.py` | Landen: nationaliteitscodes (Tabel 32), Faker-locale en gewicht |
| `upa_generator/testdata.py` | Synthetische data: personen via `nepdata.py`, test-BSN's, LhNr met elfproef, MND/VWK-tijdvakken, collectieve totalen berekend uit de individuele regels |
| `upa_generator/bestandsnaam.py` | Bestandsnaam `UPA_<LhNr>_<IdBer>_<DatTdAanm>_<VrijeTekst>_UPA.xml` |
| `upa_generator/__main__.py` | Opdrachtregel (CLI) |
| `xsd/` | `upa_<jaar>_request.xsd` per UPA-jaar (2020 als zip) |
| `tests/` | pytest: alle 12 MND- en 13 VWK-tijdvakken, jaarreeksen, totalen, foutafhandeling; `test_jaren.py`: elk jaar, namespaces, jaarspecifieke elementen, VWK-datums |

## Opmerkingen

* De synthetische data is fictief. De codewaarden (`SrtIV=15`, `LbTab=010`, enz.),
  premiepercentages en franchise zijn plaatsvervangende waarden, geen echte regelingparameters.
* Deze waarden zijn voor elk jaar gelijk (bijvoorbeeld de franchise); het zijn niet de echte
  parameters van dat jaar.
* De XSD controleert alleen structuur en formaten. Bedrijfsregels uit de UPA-specificatie
  (bijvoorbeeld controles tussen velden door de pensioenuitvoerder) worden niet gecontroleerd.
