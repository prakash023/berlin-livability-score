# Berlin Livability Score

A building-level livability score for apartment buildings in Berlin, calculated from OpenStreetMap data.

Status: data acquisition, the five indicators and a web map frontend are complete and validated. The scoring step
(normalisation and final score, Step 6) has an approved method but has not yet been run; the methodology and
validation report will follow.

## 1. Project overview and objectives

The project measures how well each apartment building in Berlin is served by five everyday amenities and combines
these measurements into one comparable livability score.

Objectives:

- Identify all apartment buildings in Berlin from OpenStreetMap.
- Calculate one indicator per amenity for every building, using transparent and reproducible rules.
- Normalise the indicators and combine them into a livability score from 0 to 100.
- Validate every step (checksums, independent recalculation, manual spot checks, sensitivity analysis).
- Deliver a GeoPackage with one attribute per indicator plus the score, and a methodology and validation report.

## 2. Study area and data sources

| Data | Source | Retrieved |
|---|---|---|
| Berlin administrative boundary | OpenStreetMap relation 62422, via OSMnx geocoding (Nominatim) | 24 Dec 2026 |
| Apartment buildings: 85,442 features tagged `building=apartments` within the boundary | OpenStreetMap, via OSMnx and the Overpass API | 24 Dec 2026 |
| Parks, restaurants and cafes, public transport, schools, supermarkets | OpenStreetMap, via OSMnx and the Overpass API | 24-25 Dec 2026 |

- Amenities were downloaded for Berlin plus a 1 km buffer, so that buildings near the city boundary can reach
  facilities just outside it.
- Schools and supermarkets were downloaded again for Berlin plus 3 km, because the 1 km buffer was not enough for
  some edge buildings.
- Exclusions (for example lifecycle tags such as `disused:`) and possible duplicates are recorded as flags. No
  feature was deleted.
- Small footprints under 20 m² are flagged (`small_footprint`) but kept.
- The OSM tags used for each amenity are stored in the `download_metadata` layer of `berlin_amenities_v2.gpkg`.

All measurements use ETRS89 / UTM zone 33N (EPSG:25833), in metres. Each building is represented by a point
guaranteed to lie inside its footprint (`representative_point()`). Distances are straight-line distances, not
network distances.

## 3. Livability indicators

| Field | Indicator | Rule | Better |
|---|---|---|---|
| `parks_800m` | Parks nearby | Number of retained park polygons (`leisure=park`) that intersect an 800 m buffer around the building point | Higher |
| `restaurants_cafes_800m` | Restaurants and cafes nearby | Number of restaurants and cafes (one point per OSM feature) within an 800 m buffer | Higher |
| `public_transport_dist_m` | Public transport access | Distance to the nearest eligible stop, station, platform or entrance | Lower |
| `school_dist_m` | School access | Distance to the nearest school geometry (`amenity=school`) | Lower |
| `supermarket_dist_m` | Supermarket access | Distance to the nearest supermarket geometry (`shop=supermarket`) | Lower |

A distance of 0 means the building point lies inside the facility's geometry.

## 4. Scoring methodology (Step 6, approved, not yet run)

1. **Clipping.** Each indicator is clipped at its 5th and 95th percentiles across all 85,442 buildings (NumPy
   `linear` method). This stops a few extreme values from setting the scale.
2. **Normalisation to 0-1, where 1 is always better.**
   - Counts: `(x_c - P5) / (P95 - P5)`
   - Distances: `(P95 - x_c) / (P95 - P5)`
3. **Score.** `livability_score = 100 * sum(w_i * s_i)`, with equal provisional weights of 0.2.
4. **Missing values.** Missing or invalid values stop the run; nothing is imputed.
5. **Sensitivity analysis.** The ranking is compared, using Spearman rank correlation, against these alternatives:
   - five scenarios that each leave out one indicator;
   - a scenario that balances counts and distances;
   - 500 m instead of 800 m for the two count indicators.

Results and the final GeoPackage will be added when Step 6 has been run and accepted.

## 5. Validation procedures

Every analytical script follows the same safeguards:

- **Checksums.** Each script checks the MD5 checksums of its inputs before it starts, and again after it finishes
  to show the inputs were not changed.
- **No partial results.** Outputs go to temporary files first. They get their final names only if every check
  passes, and existing files are never overwritten.
- **Checks.** Feature counts, CRS, geometry validity, unique OSM ids, value ranges, missing values, and confirmation
  that all earlier attributes and geometries are unchanged.
- **Independent recalculation.** Each indicator is recalculated by a second, independent method and must match.
- **Coverage.** For distance indicators, the script confirms that the nearest facility lies inside the downloaded
  area, so a closer facility cannot be missing.
- **Spot checks.** Manual checks on representative buildings (central, outer, inner west, near the boundary), each
  with a Folium map (`*_spotcheck_map.html`).
- **Duplicates.** The effect of possible duplicate facilities is measured and reported.
- **Records.** Each GeoPackage holds a `validation_checks` layer and a `processing_metadata` layer. A copy of the
  console output is kept as a run log (`*_run_log.txt`).

## 6. Limitations

- **OpenStreetMap coverage.** Completeness and tagging vary across the city. Missing or wrongly tagged buildings
  and amenities directly affect the results.
- **Fixed snapshot.** The data reflects OpenStreetMap on 24-25 Dec 2026. Running the download scripts again
  retrieves the current OpenStreetMap data, which will differ.
- **Distance method.** Distances are straight lines, not walking routes. Barriers such as rivers, railways and
  motorways are ignored.
- **Amenity quality ignored.** Counts and distances say nothing about park size, opening hours, service frequency
  or school type.
- **Weighting is a choice.** Equal weights are a value judgement. Percentile clipping makes the score relative to
  Berlin, not an absolute standard.
- **Missing logs.**
  - The Step 2-4 scripts were run from a temporary working folder and have been recovered (see
    `scripts/livability_berlin/acquisition/README.md`).
  - Steps 2-3 printed to the console only, so no run logs exist for them.
  - Step 5.1 (parks) has no saved run log. Its checks are stored in the `validation_checks` layer of its GeoPackage.
- **Absolute paths.** The scripts contain absolute Windows paths and must be adapted before running on another
  machine.

## 7. Licence and attribution

**Code.** The original source code (Python, JavaScript, HTML, CSS) is released under the MIT licence; see `LICENSE`.

**OpenStreetMap-derived data.** The MIT licence does not cover data. All geodata in this project is derived from
OpenStreetMap: © OpenStreetMap contributors (https://www.openstreetmap.org/copyright). This data is available under
the Open Data Commons Open Database License (ODbL) 1.0 (https://opendatacommons.org/licenses/odbl/1-0/).

- **Which files this covers.**
  - `outputs/livability_berlin/web/data/*.geojson`
  - the data embedded in the HTML maps
  - the GeoPackages published as Release assets
  - any other derived dataset published from this project
- **Share-alike.** These derived databases are made available under ODbL 1.0. If you publicly use or share an
  adapted version of them, ODbL requires you to credit OpenStreetMap and to offer your adapted database under ODbL
  as well.

**Basemaps.**

| Where | Tiles | Attribution shown |
|---|---|---|
| Folium maps (`outputs/livability_berlin/*.html`) | OpenStreetMap standard tiles (Mapnik), `tile.openstreetmap.org` | © OpenStreetMap contributors |
| Web frontend (`outputs/livability_berlin/web/`) | CARTO Positron raster tiles | © OpenStreetMap contributors, © CARTO |

- **OpenStreetMap tiles.** Use is subject to the OpenStreetMap Tile Usage Policy.
- **CARTO tiles.**
  - Use is subject to CARTO's terms and requires a CARTO API key.
  - The key is not included in this repository. Each user provides their own (see section 9).
  - Leaflet loads tiles from the browser, so the key is visible in browser network requests. Restrict it to your
    own domain or localhost.

## 8. AI-Assisted Development

This project was developed with the assistance of generative AI tools, primarily Claude (Anthropic) and ChatGPT (OpenAI).

AI assistance was used throughout the development process, including workflow planning, Python script development, geospatial data processing, debugging, validation design, methodological discussions and technical documentation.

The AI tools served as development and analytical assistants, not as project authors. All methodological decisions, critical reviews, validation approvals and responsibility for the final results remain with the human project author.

## 9. Project milestones

The dates below are when each piece of work was completed. Git commits carry the dates they were actually made: the
repository was created after the earlier milestones were complete, and no commit is backdated.

| Milestone | Completed | Status |
|---|---|---|
| Berlin boundary and apartment-building acquisition (Steps 2-3) | 24 Dec 2026 | Complete |
| OSM amenity acquisition and processing (Step 4) | 25 Dec 2026 | Complete |
| Indicator calculations (Steps 5.1-5.5) | 25-26 Dec 2026 | Complete |
| Web map frontend (Leaflet; indicators 5.1-5.4) | 26 Dec 2026 | Complete |
| Repository setup | 26 Dec 2026 | In progress |
| Scoring methodology and implementation (Step 6) | - | Method approved, not yet run |
| Validation and sensitivity analysis of the score | - | Planned |
| Final report and map outputs | - | Planned |

## 10. Repository structure

```
README.md, LICENSE, environment.yml, .gitignore, .gitattributes
docs/                                  methodology and validation report (planned:
                                       docs/livability_methodology_validation.pdf)
scripts/livability_berlin/
  acquisition/                         Steps 2-4: boundary, apartments, amenities (recovered as run)
  inspection/                          Steps 2-3: diagnostic and inspection scripts (not part of the pipeline)
  indicator_*.py                       Steps 5.1-5.5: one script per indicator
  export_web_data.py                   GeoPackage -> GeoJSON for the web frontend
outputs/livability_berlin/
  *_run_log.txt                        console output of each indicator run
  *_spotcheck_map.html                 manual spot-check maps (Folium, OpenStreetMap tiles)
  berlin_boundary_map.html             boundary inspection map
  acquisition_logs/                    run logs of the Step 4 acquisition scripts
  web/                                 Leaflet frontend (HTML, CSS, JS, config, small data files)
```

**Not in Git history:** large and regenerable files, shared instead as GitHub Release assets where useful.

- the indicator GeoPackages
- the final score GeoPackage
- `web/data/apartments.geojson` (62 MB)
- the full apartment and amenity maps (47 MB and 11 MB)
- raw OSM downloads

## 11. Reproduction

1. **Create the environment.**

   ```
   conda env create -f environment.yml
   conda activate agentic_gis
   ```

2. **Adapt the paths.** Set the `PROJECT`, `DATA` and `ENV` constants at the top of each script to your own
   folders. The scripts set the PROJ and GDAL data paths for their own process only.
3. **Run the acquisition scripts in order.** Pass the working folder for raw downloads as the argument:
   1. `acquisition/step2_boundary_save.py <preview.png>` (boundary)
   2. `acquisition/step3a_download.py <work>`, then `step3d_save_map.py <work>`, then `step3f_save_v2.py`
      (apartments)
   3. `acquisition/step4a_download.py <work>`, `step4b_process.py <work>`, `step4c_coverage_map.py <work>`,
      `step4d_download_3km.py <work>`, `step4e_build_v2.py <work>` (amenities)

   The original parks download was made with `step4a_download_parks_run.py`.
4. **Calculate the indicators in order.**
   1. `indicator_parks_800m.py`
   2. `indicator_restaurants_cafes_800m.py`
   3. `indicator_public_transport_dist.py`
   4. `indicator_school_dist.py`
   5. `indicator_supermarket_dist.py`
5. **Export the web data.** Run `export_web_data.py`.

**Before you start.** Each script checks the MD5 checksums of its inputs against the accepted versions, and never
overwrites an existing output. A rerun on newly downloaded data therefore stops at the checksum check until the
expected checksums are updated. This is intentional: it prevents silent changes to validated results.

**Web map.**

1. Copy `outputs/livability_berlin/web/config/basemap.local.example.json` to `basemap.local.json` in the same
   folder, and enter your own CARTO key. That file is excluded from Git.
2. Make sure `web/data/apartments.geojson` exists: run `export_web_data.py`, or download it from the Releases page.
3. Serve the outputs folder and open http://localhost:8000/livability_berlin/web/

   ```
   python -m http.server 8000 --directory outputs
   ```
