# Berlin Livability Score

**[Explore the Interactive Map](https://prakash023.github.io/berlin-livability-score/)**

A geospatial analysis of residential livability in Berlin, evaluating 85,442 apartment buildings using five indicators of accessibility to urban amenities and public transport.

The score is calculated from OpenStreetMap data with Python. The project covers data acquisition, spatial indicators, a
composite score, validation and an interactive web map.

## 1. Project overview and objectives

How well is each apartment building in Berlin served by everyday amenities? The project measures access to parks,
restaurants and cafes, public transport, schools and supermarkets, and combines the five measurements into one score
from 0 to 100.

Objectives:

- Identify all buildings tagged as apartments in OpenStreetMap within Berlin.
- Calculate five accessibility indicators for every building with transparent rules.
- Combine them into one comparable score.
- Validate the results and show them on an interactive map.

The score is **relative**: it compares Berlin's apartment buildings with each other. It is a project-specific index, not
an official or absolute measure of residential quality.

## 2. Key results

| Statistic | Value |
|---|---|
| Apartment buildings | 85,442 |
| Median score | 51.31 |
| Mean score | 50.58 |
| Lowest / highest score | 0.00 / 98.01 |
| 5th / 95th percentile | 22.33 / 76.63 |

Scores are highest in the centre and fall towards the outskirts:

| Distance from Alexanderplatz | Buildings | Mean score |
|---|---:|---:|
| Under 3 km | 8,062 | 69.04 |
| 3 to under 6 km | 23,467 | 57.98 |
| 6 to under 10 km | 27,460 | 48.75 |
| 10 to under 15 km | 20,427 | 41.98 |
| 15 km or more | 6,026 | 34.52 |

- **Middle scores are the most common:** 46.8 % of the buildings score from 40 to under 60, and only 2.7 % reach 80 or
  more.
- **157 buildings score exactly 0.** They reach the unfavourable end of the scale on all five indicators; their data is
  not missing.
- **Restaurants and cafes influence the top scores most.** Without this indicator, only 56.5 % of the top 10 % of
  buildings stay in that group.

More detail: [Results, sensitivity and validation](docs/results_and_validation.md).

## 3. Methodology

**Data.** Buildings and amenities come from OpenStreetMap, retrieved on 24 and 25 December 2026. Amenities were also
collected up to 1 km beyond the city boundary, and up to 3 km for schools and supermarkets, so that buildings at the edge
are treated fairly.

**Indicators.** Each building is represented by a point inside its outline. All distances are straight lines, calculated
in metres in ETRS89 / UTM zone 33N (EPSG:25833).

| Indicator | Measure | Better | Median | Weight |
|---|---|---|---:|---:|
| Parks | Number within 800 m | More | 12 | 20 % |
| Restaurants and cafes | Number within 800 m | More | 24 | 20 % |
| Public transport | Distance to the nearest stop or station | Shorter | 137 m | 20 % |
| Schools | Distance to the nearest school | Shorter | 217 m | 20 % |
| Supermarkets | Distance to the nearest supermarket | Shorter | 233 m | 20 % |

**Score.** The calculation has three steps:

1. **Clipping:** each indicator is limited to its 5th and 95th percentiles (P5 and P95), so that extreme values do not
   dominate the scale.
2. **Normalisation:** the clipped values are scaled to 0-1, where 1 is always better. The direction is reversed for
   distances.
3. **Equal weighting:** the five values are averaged and multiplied by 100.

```
score = 100 * (0.2 * parks + 0.2 * restaurants_cafes + 0.2 * public_transport + 0.2 * school + 0.2 * supermarket)
```

The equal weights are a simple, provisional choice. Data selection rules, exclusions and percentile values are documented
in [Methodology](docs/methodology.md).

## 4. Visual results and interactive web map

<img src="docs/figures/berlin_livability_overview.png" width="800"
     alt="Map of Berlin showing the livability score of 85,442 apartment buildings in five classes; scores are highest in the centre and lower towards the outskirts">

*Livability score of all 85,442 apartment buildings. Darker colours mean higher scores. The red squares A (Friedrichshain)
and B (Lichtenrade) mark two areas that were examined in more detail; those detail maps are not part of the repository.
Data: © OpenStreetMap contributors, ODbL.*

### Two visualisation modes

The interactive web map has a German user interface and two views. A switch in the page header changes between them
directly, and the selected indicator stays the same.

| Gebäudeansicht (building view) | 3D-Hexagons |
|:---:|:---:|
| <img src="docs/figures/webmap_gebaeudeansicht.png" width="440" alt="Web map in the building view: Berlin's apartment buildings coloured by overall score, with indicator list and legend on the left"> | <img src="docs/figures/webmap_3d_hexagons.png" width="440" alt="Web map in the 3D-Hexagons view: hexagonal columns over Berlin, coloured and raised by mean overall score, with indicator list and legend on the left"> |

*Screenshots of the web map, both showing the overall score (Gesamtbewertung). Data: © OpenStreetMap contributors, ODbL.
Background map of the building view: © CARTO.*

- **Gebäudeansicht** shows every apartment building individually. Clicking a building opens its five indicator values,
  its overall Livability Score and its address.
- **3D-Hexagons** summarises the same buildings in a regular grid of hexagons, each 1,000 m wide. Colour shows the mean
  value of the buildings in a hexagon, and height shows their mean normalised score, so higher columns are always better.
  This makes spatial patterns across the city easier to see. Clicking a hexagon opens its mean values.

**How to read the maps:** each coloured shape is an apartment building, not a school, park or shop. Its colour shows the
value for that building, for example the distance to the nearest school. In the 3D view, each hexagon shows the mean
values of the apartment buildings inside it.

Both views use the same building-level results and the same [scoring methodology](#3-methodology); the hexagons only
aggregate existing values. Both offer the same six layers: overall score (Gesamtbewertung), parks (Parks), restaurants
and cafés (Restaurants und Cafés), public transport (Öffentlicher Verkehr), schools (Schulen) and supermarkets
(Supermärkte). One layer is displayed at a time, and darker colours always mean better values.

**Addresses are for display only.** They are not used in any indicator or in the score. The map labels where each address
comes from: the OpenStreetMap building itself, an OpenStreetMap address point, or the official Berlin address dataset. An
address is available for 80,713 buildings (94.47 %).

The [interactive map](https://prakash023.github.io/berlin-livability-score/) is hosted on GitHub Pages. It can also be run
locally ([section 6](#6-installation-and-usage)). Layers, class breaks and address matching are described in
[Web map and building addresses](docs/web_map.md).

The repository also contains small HTML maps of the buildings used for spot checks
(`outputs/livability_berlin/*_spotcheck_map.html`). Download them and open them in a browser.

## 5. Validation and limitations

**Validation**

- **Independent recalculation:** every indicator and the score were calculated again with a second method. The results
  agree, for distances to within 1 mm.
- **Automated checks:** the scoring run passed all 113 checks, including input checksums, geometry validity, value ranges
  and missing values.
- **Spot checks:** the scripts recalculated selected buildings separately, and all results match.
- **Sensitivity:** the overall ranking is stable when one indicator is left out (Spearman correlation 0.931 to 0.946), but
  30.5 % to 36.4 % of the buildings then move to a different fifth of the ranking.

These checks confirm that the calculation is correct. They do not show that the score reflects how residents experience
their neighbourhood.

**Main limitations**

- **Straight-line distances** ignore the street network and barriers such as rivers, railways and motorways.
- **OpenStreetMap is uneven.** Completeness and tagging vary, and residential buildings that are not tagged as apartments
  are left out.
- **Quality is not measured.** Park size, service frequency, school type and opening hours are not considered.
- **The method involves choices.** The indicators, the 800 m radius, the percentile limits and the equal weights affect
  the result, and a good value on one indicator can offset a poor one on another.
- **Scores are specific to Berlin:** they cannot be compared with other cities or dates without recalculation. Rent,
  housing quality, safety, noise and air quality are not included.

## 6. Installation and usage

The scripts were developed on Windows with Conda. Run all commands in PowerShell.

**1. Get the code and create the environment**

```powershell
git clone https://github.com/prakash023/berlin-livability-score.git
cd berlin-livability-score
conda env create -f environment.yml
conda activate agentic_gis
```

**2. Set the paths.** The scripts contain absolute paths near the top. Change those that a script defines to your own
folders:

- `ENV`: the folder of the Conda environment
- `PROJECT`: the folder of the cloned repository
- `DATA`: the `data\livability_berlin` folder inside it
- `RESPONSE` and `OFFICIAL`: original downloads, only needed for the optional address scripts

**3. Provide the input data.** The accepted input files are not in the repository ([section 7](#7-data-availability)). New
OpenStreetMap data can be downloaded with the scripts in `scripts\livability_berlin\acquisition\`.
[Datasets and reproduction](docs/data_and_reproduction.md) lists their order and arguments.

**4. Run the analysis.** Each script reads the output of the one before, so keep this order:

```powershell
python scripts\livability_berlin\indicator_parks_800m.py
python scripts\livability_berlin\indicator_restaurants_cafes_800m.py
python scripts\livability_berlin\indicator_public_transport_dist.py
python scripts\livability_berlin\indicator_school_dist.py
python scripts\livability_berlin\indicator_supermarket_dist.py
python scripts\livability_berlin\livability_score.py
python scripts\livability_berlin\export_web_data.py
```

The sequence does not run through without edits, because the scripts protect the accepted results:

- **Input checksums:** a script stops if its input differs from the accepted version. This also happens after a rerun,
  because every new file stores the time of its run. Check the new file, then update its checksum in `EXPECTED_MD5` of the
  next script.
- **Existing outputs:** a script stops if its final files already exist, and some of them are included in the repository.
  Work in a separate clone and move these files to a backup folder first.

**5. Start the web map.** This needs `apartments.geojson` in `outputs\livability_berlin\web\data\`. Download it from the
[data release](https://github.com/prakash023/berlin-livability-score/releases/tag/web-data-2026-12-27), or create it with
`export_web_data.py`:

```powershell
python -m http.server 8000 --bind 127.0.0.1 --directory outputs
```

Then open http://localhost:8000/livability_berlin/web/. For a background map, copy `basemap.local.example.json` in
`outputs\livability_berlin\web\config\` to `basemap.local.json` and enter your own CARTO key. Git ignores that file.
Without a key, the buildings are shown without a background map.

## 7. Data availability

The repository contains the code, run logs, spot-check maps and small web map files. The building data of the web map
(`apartments.geojson`) is available as a [GitHub Release file](https://github.com/prakash023/berlin-livability-score/releases/tag/web-data-2026-12-27).
The accepted input datasets and the result GeoPackages are **not in the repository and not yet available for download**.
Publication as GitHub Release files is planned.

Until then, the accepted results cannot be reproduced exactly. New downloads contain the current OpenStreetMap data and
will produce different results. The expected feature counts and reviewed special cases in the scripts must then be updated
as well.

File sizes, checksums and rerun instructions: [Datasets and reproduction](docs/data_and_reproduction.md).

## 8. Licence and attribution

- **Code:** MIT licence, see [LICENSE](LICENSE).
- **OpenStreetMap data and derived datasets:** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
  available under the [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Adapted
  databases that you share must also be offered under the ODbL.
- **Official addresses:** "Adressen Berlin", Amt für Statistik Berlin-Brandenburg / Geoportal Berlin,
  [Datenlizenz Deutschland - Zero - Version 2.0](https://www.govdata.de/dl-de/zero-2-0).
- **Background map of the web map:** © OpenStreetMap contributors, © CARTO. Use is subject to CARTO's terms.

Details: [Licence and attribution](docs/data_and_reproduction.md#3-licence-and-attribution).

## 9. Transferability to Other Cities

The analytical workflow developed for Berlin can be adapted to other cities and urban regions. By combining open geospatial datasets with consistent spatial analysis methods, the approach provides a framework for evaluating residential accessibility and urban livability in different geographical contexts.

Applying the methodology elsewhere would require adapting the input datasets, indicator definitions and relevant spatial parameters to local conditions. This creates opportunities for comparative urban analysis and for exploring how access to everyday amenities and public transport varies between cities.
