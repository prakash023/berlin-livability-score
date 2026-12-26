# Acquisition scripts (Steps 2-4)

These are the scripts that produced the accepted boundary, apartment and amenity datasets. They were originally run
from a temporary working folder. Their contents were copied unchanged: each copy was compared byte for byte
(`cmp`) and by MD5 checksum with the file that was run, and the session record was used to confirm which version
produced each dataset. They have not been rewritten or tidied.

The first argument of most scripts is the working folder for raw downloads and caches. The raw downloads themselves
are not part of the repository.

| Script | MD5 | Produced |
|---|---|---|
| `step2_boundary_save.py` | `b1753f93af580a90df89b886ae1be748` | `data/livability_berlin/berlin_boundary.gpkg`, `outputs/livability_berlin/berlin_boundary_map.html` |
| `step3a_download.py` | `fc2e35213a310aeccea9eb8f137ab1c0` | Raw apartment download (`building=apartments`) |
| `step3d_save_map.py` | `5cc54f568bad539debf3d4d9cc371883` | `data/livability_berlin/berlin_apartments.gpkg`, `outputs/livability_berlin/berlin_apartments_map.html` |
| `step3f_save_v2.py` | `185156fac08c038e64fb1371725a0a91` | `data/livability_berlin/berlin_apartments_v2.gpkg` |
| `step4a_download_parks_run.py` | `de425e3a99b4ceca491bd7dc3c73adc1` | Raw parks download (first version of `step4a_download.py`) |
| `step4a_download.py` | `e0c9a5ed3ade21c76def3b4be6c4fffd` | Raw downloads: restaurants and cafes, public transport, schools, supermarkets |
| `step4b_process.py` | `3b899f66bc372a33754d91d6e5b7deb6` | `data/livability_berlin/berlin_amenities.gpkg` |
| `step4c_coverage_map.py` | `08d8cb4c015542ed73454023b18c7cb1` | Coverage diagnostic and `outputs/livability_berlin/berlin_amenities_map.html` |
| `step4d_download_3km.py` | `6b30d85595247bb8bd7c41f50117049a` | Raw downloads: schools and supermarkets for Berlin + 3 km |
| `step4e_build_v2.py` | `fc80a93d671a6b7df88523f892130871` | `data/livability_berlin/berlin_amenities_v2.gpkg` |

Notes:

- **`step4a_download_parks_run.py`.** `step4a_download.py` was edited once after the parks download, to rename OSM
  tag columns whose names differ only in letter case, which GeoPackage cannot store. The version that downloaded the
  parks was recovered word for word from the session record. Applying the one recorded edit to it reproduces
  `step4a_download.py` exactly.
- **Logs.** Run logs for Step 4 are in `outputs/livability_berlin/acquisition_logs/`.
  `step4a_download_run2_log.txt` is the console output of the `step4a_download.py` run. The Step 2-3 scripts and
  the parks run printed to the console only, so no log files exist for them.
