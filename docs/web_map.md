# Web map and building addresses

The web map is a static application in `outputs/livability_berlin/web/`, built with Leaflet (building view) and MapLibre
GL JS (3D view). Its user interface is in German. It needs no build step, but it must be opened through a web server. It displays the validated results; it does not calculate anything.

Part of the [Berlin Livability Score](../README.md) documentation. The [interactive map](https://prakash023.github.io/berlin-livability-score/)
is hosted on GitHub Pages.

## 1. Map layers

One layer is shown at a time. Parks within 800 m is the default. The five raw indicators and the composite score are
kept apart in the layer list and in the building details. In the map, the layers have the German names Parks, Restaurants
und Cafés, Öffentlicher Verkehr, Schulen, Supermärkte and Gesamtbewertung.

| Layer | Field | Better | Class breaks |
|---|---|---|---|
| Parks within 800 m | `parks_800m` | Higher | 5 / 10 / 15 / 20 parks |
| Restaurants and cafes within 800 m | `restaurants_cafes_800m` | Higher | 5 / 20 / 50 / 150 places |
| Distance to nearest public transport stop | `public_transport_dist_m` | Lower | 100 / 200 / 300 / 500 m |
| Distance to nearest school | `school_dist_m` | Lower | 250 / 500 / 750 / 1000 m |
| Distance to nearest supermarket | `supermarket_dist_m` | Lower | 250 / 500 / 750 / 1000 m |
| **Livability score (0-100)** | `livability_score` | Higher | 20 / 40 / 60 / 80 |

- **Colours:** each layer has its own five-class palette, listed below. Darker always means better, so the palette is
  reversed for distances.
- **Classes are for display only.** They do not affect the indicators or the score. A value equal to a break belongs to
  the class above it.
- **Building details:** clicking a building shows its OSM link, name and address where available, all five indicator
  values and the score. [Section 4](#4-building-addresses) explains where the addresses come from.

Layer palettes, from the lightest colour (least favourable class) to the darkest (most favourable class):

| Layer | Colours | HEX values |
|---|---|---|
| Parks within 800 m | Yellow to green | `#e1ba00`, `#78ab00`, `#178529`, `#025835`, `#00291f` |
| Restaurants and cafes within 800 m | Amber to brown | `#e39f02`, `#c07806`, `#9a5203`, `#6f3306`, `#431c0c` |
| Distance to nearest public transport stop | Blue | `#4ebceb`, `#0091e4`, `#0066c2`, `#003e9b`, `#0a2163` |
| Distance to nearest school | Purple | `#c995e9`, `#a865e4`, `#7e36cf`, `#5415a3`, `#2d0d67` |
| Distance to nearest supermarket | Teal | `#40d9c1`, `#1ab6a7`, `#00948d`, `#067272`, `#005257` |
| **Livability score (0-100)** | Yellow, green, teal, blue, purple | `#d8b00a`, `#3fa656`, `#07767b`, `#00428a`, `#1f0d66` |

Buildings per score class:

| Score | Below 20 | 20-<40 | 40-<60 | 60-<80 | 80 or more |
|---|---|---|---|---|---|
| Buildings | 3,317 (3.9 %) | 17,772 (20.8 %) | 40,004 (46.8 %) | 22,038 (25.8 %) | 2,311 (2.7 %) |

The score is relative to Berlin's apartment buildings and uses provisional equal weights. [Section 3.1 of methodology.md](methodology.md#31-what-the-score-is-and-what-it-is-not) to [section 3.4 of methodology.md](methodology.md#34-weighting-and-final-score) explain
the method and what the score does and does not measure.

**Two views** can be switched in the page header:

- **Gebäudeansicht** shows every apartment building individually.
- **3D-Hexagons** shows the same six layers for 773 hexagons, each 1,000 m wide (EPSG:25833). Colour is the mean value of the
  buildings in a hexagon, in the same classes and colours as above. Height is their mean normalised score, on a thin base
  that is equal for all hexagons, so higher is always better. Areas without apartment buildings stay empty.

## 2. Map data

`export_web_data.py` copies the values, without rounding, from the final score GeoPackage
(`berlin_apartments_livability_score.gpkg`) to `web/data/apartments.geojson`. It also exports the Berlin boundary and
writes the source, checksums and value ranges to `web/data/data_info.json`.

- **Validation:** the export passed all 46 checks (`web_export_run_log.txt`). All indicator values and scores in the
  GeoJSON are identical to those in the GeoPackage.
- **Coordinates** are written with 7 decimal places (about 1 cm).
- **Configuration:** class breaks and colours are set in `web/config/indicators.json`, the German names and descriptions
  in `web/js/texts.js`.
- **Hexagons:** the aggregated values are in `web/data/hexagons.geojson`, their source and checksums in
  `web/data/hexagons_info.json`.

## 3. Running the web map

1. Make sure `web/data/apartments.geojson` (68 MiB) exists. It is not in the repository. Download it from the
   [data release](https://github.com/prakash023/berlin-livability-score/releases/tag/web-data-2026-12-27), or create it
   with `export_web_data.py`, which needs the final score GeoPackage.
2. Optional, for the background map: copy `web/config/basemap.local.example.json` to `basemap.local.json` in the same
   folder, and enter your own CARTO key. That file is excluded from Git. Without a key, the buildings are shown without
   a background map.
3. From the repository root, start a local server that only your own computer can reach:

   ```
   python -m http.server 8000 --bind 127.0.0.1 --directory outputs
   ```

4. Open http://localhost:8000/livability_berlin/web/

**Known limitations of the web map:**

- **Memory:** all 85,442 buildings are loaded at once, which used more than 500 MB of browser memory in testing. Phones
  may not cope.
- **Background map:** CARTO delivers tiles up to zoom level 18. At levels 19 and 20 the map enlarges them, so they look
  less sharp.
- **Internet access** is needed for the Leaflet and MapLibre libraries and the background map.

## 4. Building addresses

Clicking a building shows its address. Many apartment buildings have no address tag of their own in OpenStreetMap, so
the web map uses three separate sources. Addresses are for display only and are not used in any indicator or in the
score.

Only one source is shown per building, in this order. The sources are never mixed, and each has its own label:

| Order | Source | Label in the map | Buildings |
|---|---|---|---:|
| 1 | Address tag of the OSM building | direkt am OSM-Gebäude eingetragen | 19,824 |
| 2 | OSM address points of the building | aus einem OSM-Adresspunkt | 14,941 |
| 3 | Official Berlin addresses | amtliche Berliner Adresse, Qualität A | 45,948 |
| | **With an address** | | **80,713 (94.47 %)** |
| | Without an address | Keine Adresse am OSM-Gebäude eingetragen | 4,729 |
| | **Total** | | **85,442** |

Without the official addresses, 34,765 buildings (40.69 %) have an address.

**OSM address points** (`recover_addresses.py`):

- **Existing addresses are kept unchanged.** A building with its own street or house number is never given a recovered
  address.
- **Own geometry only.** For all other buildings, address points (`addr:street` and `addr:housenumber`) are used only
  if they lie on the building's own OSM outline or inside its polygon.
- **Shared points are excluded.** An address point that belongs to two or more apartment buildings is not used.
- **Identical addresses** within a building are merged.

| Category | Buildings |
|---|---:|
| Existing direct addresses | 19,824 |
| One recovered address | 10,273 |
| Multiple recovered addresses | 4,668 |
| Only shared points | 7 |
| No matching address point | 50,670 |
| **Total** | **85,442** |

**Official Berlin addresses** (`add_official_addresses.py`):

- **Only for buildings without an OSM address.** No OSM address is replaced or changed.
- **Only Quality A.** According to the publisher, these points lie inside the outline of a building. Points without
  this quality, and midpoints of streets and squares, are not used.
- **Strictly inside one building.** The point must lie inside exactly one apartment building. The three points that lie
  in two overlapping OSM buildings are not used.
- **No conflicts with OSM.** A building is left out completely if one of its official addresses already belongs to
  another apartment building in OSM. Addresses are compared by street, number and postcode.

| Category | Buildings |
|---|---:|
| No OSM address, at least one official Quality A address | 46,654 |
| Left out after the review of doubtful cases (`official_address_exclusions.csv`) | 619 |
| Left out: same address on another apartment building in OSM | 39 |
| Left out as a precaution: OSM postcode unknown, street name exists several times in Berlin | 48 |
| **Shown with official addresses** | **45,948** |
| of these with one address | 30,715 |
| of these with several addresses | 15,233 |

The 45,948 buildings have 80,407 official addresses. Of the 619 reviewed exclusions, 562 have an address that OSM gives
to another building nearby. The others lie close to a building outline, have an unusual number of addresses or belong
to overlapping buildings.

**For both sources:** nearest-neighbour or distance-based matching is not used. No address is selected arbitrarily: if
a building has several, all are shown, grouped by street. Official addresses also show the postcode, because a building
can have addresses in two postcodes. Lists of ten or more addresses are folded and open with a click.

Distance measurements were used during the review of the official addresses to identify potentially doubtful cases.
They were not used to assign official addresses to buildings.

**Files:**

| File | Role |
|---|---|
| `scripts/livability_berlin/recover_addresses.py` | Applies the rules for OSM address points and writes the first lookup file |
| `scripts/livability_berlin/add_official_addresses.py` | Applies the rules for official addresses and writes the second lookup file |
| `scripts/livability_berlin/official_address_exclusions.csv` | The 619 reviewed exclusions with reasons |
| `outputs/livability_berlin/web/data/recovered_addresses.json` | Recovered OSM addresses per building, with the OSM node ID of every address point and the MD5 checksum of the source response |
| `outputs/livability_berlin/web/data/official_addresses.json` | Official addresses per building, with street, postcode, house number and official IDs; source, quality, licence and checksum are in the file header |
| `outputs/livability_berlin/web/js/main.js` | Loads both lookup files; if one is missing, the map still works without these addresses |
| `outputs/livability_berlin/web/js/controls.js` | Shows the address and its label in the building details |

**Sources and reproducibility.** Both lookup files are in the repository and can be used directly. Regenerating them
requires `berlin_apartments_v2.gpkg` and the original downloads, which are preserved outside the Git repository and are
not available for download:

- **OpenStreetMap:** the original response of the apartment download (24 Dec 2026, MD5
  `38060e0f23ce1923808949b9718cdbe4`), needed by both scripts.
- **Official addresses:** "Adressen Berlin", Amt für Statistik Berlin-Brandenburg, provided by Geoportal Berlin through
  the WFS https://gdi.berlin.de/services/wfs/adressen_berlin (revision 30 Jun 2026, downloaded 27 Dec 2026, MD5
  `a73b34096900fa19fc4cd1d254f510a9`), needed by `add_official_addresses.py`.

A new download would have a different checksum and could contain different data, so it would not reproduce the same
files.

**Limitations:**

- **Not verified on site.** Recovered addresses depend on how address points are mapped in OpenStreetMap. Official
  addresses are assigned through OSM building outlines, which differ from the official outlines, so an address can
  belong to a neighbouring building.
- **The sources do not always agree.** Of 32,828 buildings with both a complete OSM address and an official one, 94.2 %
  have identical addresses, and 186 (0.6 %) have a difference that could not be explained. The map shows the OSM
  address in all these cases. Agreement is not independent proof, because OSM addresses may partly come from official
  data. The 94.2 % comes from an external comparison; the full comparison dataset is not included in this repository.
- **Several addresses can be correct,** for example for a building with several entrances or on a street corner.
- **Other buildings are unknown.** An address that belongs to a building outside the apartment-building dataset cannot
  be recognised.
- **Different dates.** The official data has the revision of 30 Jun 2026, the OSM data is from 24 Dec 2026.
