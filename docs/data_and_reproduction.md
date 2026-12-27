# Datasets and reproduction

Part of the [Berlin Livability Score](../README.md) documentation.

## 1. Dataset files

These files are needed to reproduce the accepted results. They are not in the repository; see
[Data availability](../README.md#7-data-availability) in the README.

| File | Role | Size | MD5 |
|---|---|---|---|
| `berlin_boundary.gpkg` | Input | 0.2 MiB | `62f43e6cd6ed59e2b8b69a67f02f27c6` |
| `berlin_apartments_v2.gpkg` | Input | 36.1 MiB | `290435c7aef802186b1933186ce35084` |
| `berlin_amenities_v2.gpkg` | Input | 10.3 MiB | `3c17478ecff734d55564dd4752dea95f` |
| `berlin_apartments_livability_score.gpkg` | Final result, for comparison | 43.5 MiB | `fb25ea16efdc23d4a1b856d5485869f4` |

## 2. Reproduction

The scripts were developed and run on Windows with Conda. Set up the environment and the paths as described in the
[README](../README.md#6-installation-and-usage).

**Input data.** The three input GeoPackages belong in `data/livability_berlin/`. The alternative is to download new
OpenStreetMap data with the scripts in `scripts/livability_berlin/acquisition/`, in this order. `<work>` is a new, empty folder for raw downloads:

1. `step2_boundary_save.py <preview.png>`
2. `step3a_download.py <work>`, `step3d_save_map.py <work>`, `step3f_save_v2.py`
3. `step4a_download.py <work>`, `step4b_process.py <work>`, `step4c_coverage_map.py <work>`,
   `step4d_download_3km.py <work>`, `step4e_build_v2.py <work>`

The original parks download was made with `step4a_download_parks_run.py`.

**Input checksums.** The indicator scripts, `livability_score.py`, `export_web_data.py`, `recover_addresses.py` and
`add_official_addresses.py` check the MD5 checksums of their input datasets against the accepted versions and stop if
one differs. The acquisition scripts do not check input checksums, and `indicator_parks_800m.py` does not check the
boundary file, which it uses only to choose a spot-check building.

This prevents silent changes to validated results, but it also limits what a rerun can do:

- **Reproducing the accepted results from the input snapshot.** Place the three input files listed in [section 1](#1-dataset-files) in
  `data/livability_berlin/`, skip the acquisition scripts and start with `indicator_parks_800m.py`. These files are the
  only external data needed, but they are the direct input of `indicator_parks_800m.py` only. Every later script also
  reads the GeoPackage written by an earlier one:

  | Script | GeoPackage it needs from an earlier step (in `outputs/livability_berlin/`) |
  |---|---|
  | `indicator_parks_800m.py` | none |
  | `indicator_restaurants_cafes_800m.py` | `berlin_apartments_parks_800m.gpkg` |
  | `indicator_public_transport_dist.py` | `berlin_apartments_parks_restaurants_800m.gpkg` |
  | `indicator_school_dist.py` | `berlin_apartments_parks_restaurants_pt.gpkg` |
  | `indicator_supermarket_dist.py` | `berlin_apartments_parks_restaurants_pt_school.gpkg` |
  | `livability_score.py` | `berlin_apartments_parks_restaurants_pt_school_supermarket.gpkg` |
  | `export_web_data.py` | `berlin_apartments_livability_score.gpkg` |

- **The sequence does not run through without edits.** Each new GeoPackage stores the time of the run, so its checksum
  differs from the accepted one even if all results are the same. Every script after `indicator_parks_800m.py`
  therefore stops at first. Before running it, compare the new GeoPackage with the documented results (or with the
  accepted GeoPackage, if you have it), then replace that file's checksum in the script's `EXPECTED_MD5`.
- **Running one script on its own.** With the accepted GeoPackage from the table above and the input snapshot in place,
  no checksum needs to be changed.
- **With newly downloaded OpenStreetMap data,** the expected feature counts in the scripts (such as 85,442 buildings)
  will probably no longer match either. The checksums, the counts and the reviewed special cases must then be checked
  and updated step by step. The results will differ from those reported here.

**Existing outputs.** The scripts stop rather than overwrite a final dataset or map that already exists. Some of these
files are included in the repository, so in a fresh clone the following scripts stop until the files are moved:

| Script | Files in the repository that stop it |
|---|---|
| `step2_boundary_save.py` | `berlin_boundary_map.html` |
| `indicator_parks_800m.py` | `parks_800m_spotcheck_map.html` |
| `indicator_restaurants_cafes_800m.py` | `restaurants_cafes_800m_spotcheck_map.html` |
| `indicator_public_transport_dist.py` | `public_transport_dist_spotcheck_map.html` |
| `indicator_school_dist.py` | `school_dist_spotcheck_map.html` |
| `indicator_supermarket_dist.py` | `supermarket_dist_spotcheck_map.html` |
| `livability_score.py` | `livability_score_spotcheck_map.html` |
| `export_web_data.py` | `web/data/berlin_boundary.geojson`, `web/data/data_info.json` |
| `recover_addresses.py` | `web/data/recovered_addresses.json` |
| `add_official_addresses.py` | `web/data/official_addresses.json` |

All paths are relative to `outputs/livability_berlin/`. To rerun scripts safely:

1. **Use a separate clone,** and set `PROJECT` and `DATA` to that clone, so the validated results stay untouched.
2. **Use a new, empty working folder** for raw downloads. `step3a_download.py` replaces an earlier raw file there, and
   the amenity download scripts reuse earlier ones.
3. **Move the existing files to a backup folder; do not delete them.** Move only the files for the scripts you want to
   rerun, and keep the inputs of those scripts in place.
4. **Compare the new results** with the files in the backup folder and the documented results.

**Optional: address lookups.** Run `recover_addresses.py`, then `add_official_addresses.py`. The finished lookup files are
included in the repository; the original downloads they need are not ([section 4 of web_map.md](web_map.md#4-building-addresses)).

## 3. Licence and attribution

**Code.** The original source code (Python, JavaScript, HTML, CSS) is released under the MIT licence; see `LICENSE`.

**OpenStreetMap-derived data.** The MIT licence does not cover data. Except for the official addresses described below,
all geodata in this project is derived from OpenStreetMap: © OpenStreetMap contributors
(https://www.openstreetmap.org/copyright). This data is available under the Open Data Commons Open Database License
(ODbL) 1.0 (https://opendatacommons.org/licenses/odbl/1-0/).

- **Which files this covers.**
  - `outputs/livability_berlin/web/data/*.geojson` and `recovered_addresses.json` in the same folder
  - the data embedded in the HTML maps
  - the GeoPackages, if they are published ([section 1](#1-dataset-files))
  - any other derived dataset published from this project
- **Share-alike.** These derived databases are made available under ODbL 1.0. If you publicly use or share an
  adapted version of them, ODbL requires you to credit OpenStreetMap and to offer your adapted database under ODbL
  as well.

**Official Berlin addresses.** The addresses in `outputs/livability_berlin/web/data/official_addresses.json` come from
"Adressen Berlin" (Amt für Statistik Berlin-Brandenburg / Geoportal Berlin). They are published under the
Datenlizenz Deutschland - Zero - Version 2.0 (https://www.govdata.de/dl-de/zero-2-0), which does not require
attribution; the source is named here and in the web map. The assignment to buildings in this file uses OpenStreetMap
building IDs and outlines, so the OpenStreetMap attribution and the ODbL apply to that part.

**Basemaps.** Map tiles are a separate matter from the data licence. The tiles are images rendered by tile
services. They carry their own attribution requirements and usage terms, independent of the ODbL terms for the
data above.

| Where | Tiles | Attribution shown |
|---|---|---|
| Folium maps (`outputs/livability_berlin/*.html`) | OpenStreetMap standard tiles (Mapnik), `tile.openstreetmap.org` | © OpenStreetMap contributors |
| Web frontend (`outputs/livability_berlin/web/`) | CARTO Positron raster tiles | © OpenStreetMap contributors, © CARTO |

- **OpenStreetMap tiles.** Use is subject to the OpenStreetMap Tile Usage Policy.
- **CARTO tiles.**
  - Use is subject to CARTO's terms and requires a CARTO API key.
  - The key is not included in this repository. Each user provides their own (see [section 3 of web_map.md](web_map.md#3-running-the-web-map)).
  - Leaflet loads tiles from the browser, so the key is visible in browser network requests. Restrict it to your
    own domain or localhost.
