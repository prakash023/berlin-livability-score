# Methodology

Part of the [Berlin Livability Score](../README.md) documentation. It describes how the data was
selected, how the five indicators are calculated and how they are combined into the score.

## 1. Study area, apartment buildings and spatial reference

### 1.1. Data sources

| Data | Source | Retrieved |
|---|---|---|
| Berlin administrative boundary | OpenStreetMap relation 62422, via OSMnx geocoding (Nominatim) | 24 Dec 2026 |
| Apartment buildings | OpenStreetMap, via OSMnx and the Overpass API | 24 Dec 2026 |
| Parks, restaurants and cafes, public transport, schools, supermarkets | OpenStreetMap, via OSMnx and the Overpass API | 24-25 Dec 2026 |
| Official Berlin addresses (shown in the web map only, [section 4 of web_map.md](web_map.md#4-building-addresses)) | "Adressen Berlin", Geoportal Berlin (WFS) | 27 Dec 2026 |

The amenity categories were downloaded separately, so they are not one simultaneous snapshot. The tags, server and
OpenStreetMap timestamp of each download are stored in the `download_metadata` layer of `berlin_amenities_v2.gpkg`.

### 1.2. Study area

The study area is the administrative boundary of Berlin (OSM relation 62422).

- **Apartment buildings** are selected within this boundary.
- **Amenities** were downloaded for Berlin plus a 1 km buffer (`study_area_1km`), so that buildings near the city
  boundary can reach facilities just outside it.
- **Schools and supermarkets** were downloaded again for Berlin plus 3 km (`study_area_3km`), because the 1 km
  buffer was not enough for some edge buildings.
- **Facilities outside Berlin count** like those inside.

### 1.3. Apartment buildings

Apartment buildings are OSM features tagged `building=apartments`. They were returned by an OSMnx query on the
Berlin boundary polygon.

- **Polygons only.** Only Polygon and MultiPolygon features are kept. The raw download held 85,447 features; 3
  points and 2 lines were left out, giving **85,442 buildings** (84,052 ways and 1,390 relations). The raw counts
  come from the original console output of the download and inspection, not from a committed run log (see
  [section 5 of results_and_validation.md](results_and_validation.md#5-limitations)).
- **Inside the boundary.** All 85,442 buildings lie fully within the Berlin administrative boundary; none crosses
  it. The apartment data validation checked this in EPSG:25833 when the dataset was created, and again when the
  final version was saved. Either script stops without saving if any building lies outside.
- **Other residential tags are not included,** for example `building=residential` or `building=yes`. Their
  frequency was examined with `scripts/livability_berlin/inspection/step3c_tag_counts.py`.
- **Small footprints** under 20 m² (230 buildings) are flagged in `small_footprint` but kept.
- **Attributes kept:** OSM id and element type, name, address, `building:levels`, `building:use`, footprint area
  (`area_m2`) and retrieval date.

### 1.4. Building point and coordinate system

- **Building point.** Each building is represented by one point from `representative_point()`. This point is
  guaranteed to lie inside the building footprint, whereas a centroid can fall outside irregular or courtyard
  shapes.
- **Coordinate system.** All points, buffers and distances are calculated in ETRS89 / UTM zone 33N (EPSG:25833),
  in metres. The output GeoPackages keep the original geometry in EPSG:4326.
- **Straight-line distances.** All distances are straight lines, not walking routes.

## 2. Indicators

Five raw indicators are stored for every building, one attribute each. This section covers only how each raw
indicator is built. Combining them into a composite score is a separate calculation ([section 3](#3-composite-livability-score)).

**About the selection rationale.** Each indicator below has a "livability aspect" line. It states the project's
own analytical reason for including that indicator.

**About the 800 m radius.** The two count indicators use an 800 m radius. This is the analysis parameter selected
for this project. It is applied as a straight-line buffer, not as a walking distance or walking time.

**Rules common to all indicators:**

- **Amenity classification.** Every downloaded feature is kept in `berlin_amenities_v2.gpkg`. A `keep`
  flag and an `exclude_reason` record any exclusion; nothing is deleted.
- **Duplicate flags.** Possible duplicates are flagged but **not removed**:
  - **strong candidate:** a named node inside a polygon with the same category and normalised name;
  - **possible:** same-name nodes within 25 m, or a named polygon inside a same-name polygon of the same category;
  - **unnamed features** are never matched.

  The main calculation uses all eligible features. The effect of the flagged duplicates is measured in a
  sensitivity test.
- **Ties (distance indicators).** When two facilities are equally near, the one with the lowest
  `(osm_element, osm_id)` is recorded as nearest. Ties affect only which facility is named, not the distance.

| Field | Indicator | Type | Better |
|---|---|---|---|
| `parks_800m` | Parks within 800 m | Count | Higher |
| `restaurants_cafes_800m` | Restaurants and cafes within 800 m | Count | Higher |
| `public_transport_dist_m` | Distance to nearest public transport | Metres | Lower |
| `school_dist_m` | Distance to nearest school | Metres | Lower |
| `supermarket_dist_m` | Distance to nearest supermarket | Metres | Lower |

### 2.1. Parks within 800 m (`parks_800m`)

- **Livability aspect:** access to public green space for recreation and leisure.
- **OSM data:** `leisure=park`, Berlin + 1 km, retrieved 24 Dec 2026 (overpass-api.de).
- **Included:** park polygons (Polygon/MultiPolygon) with `keep = True`: 2,776 of the 2,816 downloaded parks.
- **Excluded:**
  - **33 private parks:** parks with `access=private` or `access=no`.
  - **Park nodes are not counted** (7 retained nodes). Of these, 4 are parts or labels of existing park polygons,
    1 is a mis-tagged waterway sign and 1 is the entrance of a non-public club. Counting nodes would mostly
    double-count parks already reached.
- **Parameter:** 800 m radius (selected analysis parameter).
- **Definition:** the number of distinct park polygons that intersect an 800 m buffer around the building point.
  - **The buffer:** a 256-sided polygon (`quad_segs = 64`) in EPSG:25833.
  - **Each park is counted once per building.** A park counts if any part of it lies within the buffer; park
    centroids are not used.
- **Nested parks:** 29 parks lying inside another park are counted separately. Excluding them would change the
  count for 9,062 buildings.
- **Duplicates:** 3 parks are flagged as possible duplicates. They form 2 pairs (`relation/3100000` and
  `way/26040203`; `way/386923425` and `way/572780302`), and all 4 parks are counted.
- **Result:** median 12, mean 12.41, maximum 43; 194 buildings have no park within 800 m.
- **Limitations:**
  - **Size is ignored:** a small pocket park counts the same as a large park.
  - **Edges, not entrances:** the count uses park edges, so access points and fences are ignored.
  - **Straight line:** distance is not measured along walking routes.
  - **Nested parks** can raise counts.
  - **The 256-sided buffer** lies very slightly inside a true circle, by at most about 0.06 m. The review of the
    excluded park nodes found one building 799.97 m from a park node, inside the true circle but outside the
    buffer. Park nodes are not counted, so this case does not affect `parks_800m`.
  - **One unnamed park node** that may be independent is not counted. Counting it would add 1 for 237 buildings.
  - **Small polygons count individually.** Each retained park polygon counts once regardless of its size, so an
    area with many small park polygons can reach a high count (see finding 3 in [section 3 of results_and_validation.md](results_and_validation.md#3-findings)).

### 2.2. Restaurants and cafes within 800 m (`restaurants_cafes_800m`)

- **Livability aspect:** everyday local amenities and neighbourhood activity.
- **OSM data:** `amenity=restaurant` and `amenity=cafe`, Berlin + 1 km, retrieved 24 Dec 2026 (overpass-api.de).
- **Included:** all 7,554 features (`keep = True`, food type restaurant or cafe). None were excluded.
- **Parameter:** 800 m radius (selected analysis parameter, as for parks).
- **Facility point:** nodes are used as they are; polygons are represented by their `representative_point()`.
- **Definition:** the number of facility points inside an 800 m buffer around the building point. The buffer is the
  same 256-sided polygon as for parks, and each OSM feature is counted once.
- **Duplicates:** 3 strong candidates and 11 possible duplicates are flagged and all counted.
  - **Excluding the 3 strong candidates** changes 1,919 buildings by at most 1.
  - **Excluding all 14 flagged features** changes 9,202 buildings by at most 2.
  - **Counting polygons by intersection** instead of by their point changes 2,154 buildings, by +0.03 on average.
- **Result:** median 24, mean 57.43, maximum 347; 584 buildings have none within 800 m.
- **Limitations:**
  - **No distinction** by quality, price, cuisine or opening hours.
  - **Equal value:** restaurants and cafes count the same.
  - **Concentration:** counts are heavily concentrated in central districts, so the distribution is very skewed.
  - **Uneven mapping:** OSM completeness for gastronomy varies across the city.

### 2.3. Distance to nearest public transport (`public_transport_dist_m`)

- **Livability aspect:** access to mobility without a car.
- **OSM data,** Berlin + 1 km, retrieved 25 Dec 2026 (overpass.private.coffee):
  - `highway=bus_stop|platform`
  - `railway=station|halt|tram_stop|platform|subway_entrance|train_station_entrance`
  - `public_transport=platform|station`

  The download held 16,710 features.
- **Classification:**
  - **Role:** each feature gets a role of station, platform, stop or entrance.
  - **Modes:** bus, tram, U-Bahn and S-Bahn, taken from the tags.
  - **Exclusions (58 features):** 45 with lifecycle tags (for example `disused:*`, `construction`), 8 with
    `station=miniature` and 5 with `usage=tourism`. A rule for `railway:preserved=yes` was also applied, but it
    matched no features.
- **Eligible (`use_for_distance = True`): 15,630 features.** These are retained stations, platforms and stops with
  at least one of the modes bus, tram, U-Bahn or S-Bahn.
  - **Entrances are never used.**
  - **Features with no identified mode** are not used.
- **Definition:** the straight-line distance from the building point to the nearest eligible geometry:
  - a node itself;
  - the nearest point on a platform line;
  - a polygon's edge, or 0 if the point lies inside the polygon.
- **Coverage check:** for every building, the nearest facility must be no farther away than the edge of the 1 km
  study area. All 85,442 buildings passed.
- **Result:**
  - median 136.53 m, mean 152.83 m, maximum 1,540.62 m;
  - for 77 buildings the nearest facility lies outside Berlin;
  - 1 building has distance 0.
- **Sensitivity:**
  - **Excluding flagged duplicates** changes 881 buildings, by at most +14.66 m.
  - **Using facility representative points** instead of geometries raises distances by 5.19 m on average.
  - **Adding 702 U-Bahn entrances** changes 4,173 buildings, by at most -134.91 m.
- **Limitations:**
  - **Service quality is ignored:** frequency, mode and line are not considered, so a bus stop counts the same as
    an S-Bahn station.
  - **Platforms, not entrances:** distance is measured to platforms and stops, not to the entrances people walk to.
  - **Straight line:** distance is not measured along walking routes.

### 2.4. Distance to nearest school (`school_dist_m`)

- **Livability aspect:** access to education for households with children.
- **OSM data:** `amenity=school`, retrieved 25 Dec 2026 (overpass-api.de). The download covered Berlin + 1 km
  (1,126 features), extended to Berlin + 3 km (107 more).
- **Included:** all 1,233 schools (`keep = True`).
  - **School types are not separated,** because `school:de` and `isced:level` are too sparsely tagged.
- **Definition:** the straight-line distance from the building point to the nearest school geometry. That is the
  edge of the school grounds, or 0 if the point lies inside them; for schools mapped as points, the node itself.
- **Coverage check:** for every building, the nearest school must be no farther away than the edge of the 3 km
  study area. All 85,442 buildings passed.
- **Result:**
  - median 216.91 m, mean 259.23 m, maximum 2,247.0 m;
  - 42 buildings lie inside school grounds (distance 0);
  - for 249 buildings the nearest school lies outside Berlin.
- **Sensitivity:**
  - **Excluding the 13 flagged duplicates** changes no building.
  - **Using school representative points** instead of grounds raises distances by 64.35 m on average.
  - **Excluding 13 features whose names suggest non-school education** changes 614 buildings, by at most
    +865.83 m. The name patterns are `Volkshochschule`, `Yoga`, `Kosmetik`, `Akademie` and `Jugendkunstschule`.
- **Limitations:**
  - **All school types count equally:** primary, secondary, private and special schools are treated the same, and
    some features tagged `amenity=school` may not be general schools.
  - **Capacity and catchment areas are ignored.**
  - **Distance is measured to the school grounds edge,** not to an entrance.

### 2.5. Distance to nearest supermarket (`supermarket_dist_m`)

- **Livability aspect:** access to everyday grocery shopping.
- **OSM data:** `shop=supermarket`, retrieved 25 Dec 2026 (overpass-api.de). The download covered Berlin + 1 km
  (1,454 features), extended to Berlin + 3 km (101 more).
- **Included:** 1,551 supermarkets with `keep = True`.
- **Excluded:** 4 features with `disused:` lifecycle tags.
- **Definition:** the straight-line distance from the building point to the nearest supermarket geometry. That is
  the store outline, or 0 if the point lies inside it; for supermarkets mapped as points, the node itself.
- **Coverage check:** for every building, the nearest supermarket must be no farther away than the edge of the
  3 km study area. All 85,442 buildings passed.
- **Result:**
  - median 233.23 m, mean 275.36 m, maximum 2,222.31 m;
  - 4 buildings have distance 0. One of them, `way/153709348`, is itself tagged as a supermarket;
  - for 354 buildings the nearest supermarket lies outside Berlin.
- **Sensitivity:**
  - **Excluding the 3 flagged duplicates** changes 8 buildings, by at most +12.77 m.
  - **Using representative points** changes 31,882 buildings, by +9.25 m on average.
  - **Including the 4 disused supermarkets** changes 241 buildings, by at most -785.35 m.
- **Brand:** the `brand` tag is recorded but not used.
- **Limitations:**
  - **Other food shops are not included:** only `shop=supermarket` counts, so convenience stores and markets are
    left out.
  - **Store size, price level and opening hours are ignored.**

## 3. Composite livability score

The livability score calculation combines the five raw indicators from [section 2](#2-indicators) into one score per building, from 0
to 100. No indicator is recalculated or changed.

- **Script:** `scripts/livability_berlin/livability_score.py`
- **Output:** `outputs/livability_berlin/berlin_apartments_livability_score.gpkg`
- **Run log:** `outputs/livability_berlin/livability_score_run_log.txt`
- **Run:** 26 Dec 2026

The analytical method ([section 3.2](#32-percentile-clipping) to [section 3.4](#34-weighting-and-final-score)) defines the stored score. The sensitivity scenarios ([section 2 of results_and_validation.md](results_and_validation.md#2-sensitivity-scenarios-reported-only)) are
alternative calculations reported for comparison only; they do not change the stored score.

### 3.1. What the score is, and what it is not

- **A project-specific analytical index.** The score summarises five selected, OSM-derived accessibility
  indicators under the choices documented here: indicators, 800 m radius, straight-line distances, percentile
  clipping and equal weights.
- **Relative to this dataset.** The clipping bounds come from Berlin's 85,442 apartment buildings. A score of 100
  would mean that a building reaches the better percentile bound (P5 or P95) on every indicator. It is a relative
  position within this dataset, not an absolute standard.
- **Not an official or universal measure.** It is not an official measure of residential quality and does not
  capture housing quality, rents, safety, noise, air quality or other aspects of livability. Scores from other
  cities or data snapshots are not comparable without recalculation.

### 3.2. Percentile clipping

Each raw indicator `x` is clipped at its own 5th and 95th percentiles: `x_c = min(max(x, P5), P95)`.

- **Percentiles:** `numpy.percentile(..., method="linear")` (Hyndman-Fan type 7), calculated over all 85,442
  buildings, separately for each indicator.
- **Why:** the indicators are skewed, with long tails. Without clipping, a few extreme buildings would set the
  scale and compress most buildings into a narrow range.
- **Raw values are not changed;** clipping is applied only when calculating the normalised values.

| Indicator | P5 | P95 | Buildings at or below P5 | Buildings at or above P95 |
|---|---|---|---|---|
| `parks_800m` | 4 | 24 | 6,255 (7.32 %) | 4,557 (5.33 %) |
| `restaurants_cafes_800m` | 3 | 231 | 6,383 (7.47 %) | 4,309 (5.04 %) |
| `public_transport_dist_m` | 29.26 m | 331.68 m | 4,273 (5.00 %) | 4,273 (5.00 %) |
| `school_dist_m` | 36.34 m | 627.44 m | 4,273 (5.00 %) | 4,273 (5.00 %) |
| `supermarket_dist_m` | 61.54 m | 636.88 m | 4,273 (5.00 %) | 4,273 (5.00 %) |

For the two counts more than 5 % of buildings sit at a bound, because many buildings share the same integer
value. The exact thresholds are stored in the `normalisation_parameters` layer.

### 3.3. Normalisation to 0-1

The clipped values are scaled to 0-1 so that **1 always means better**:

| Indicator | Direction | Normalised field | Formula |
|---|---|---|---|
| Parks, restaurants and cafes | Higher is better | `s_parks`, `s_restaurants_cafes` | `(x_c - P5) / (P95 - P5)` |
| Public transport, school, supermarket | Lower is better | `s_public_transport`, `s_school`, `s_supermarket` | `(P95 - x_c) / (P95 - P5)` |

- **Bounds:** 0 means at or beyond the worse percentile bound on that indicator, and 1 means at or beyond the
  better bound.
- **Zeros are real values,** not missing data: a count of 0 scores 0, a distance of 0 scores 1.
- **Ties:** equal raw values always give equal normalised values; clipping creates ties at 0 and 1.

| Normalised field | Mean | Median |
|---|---|---|
| `s_parks` | 0.415 | 0.400 |
| `s_restaurants_cafes` | 0.229 | 0.092 |
| `s_public_transport` | 0.603 | 0.645 |
| `s_school` | 0.638 | 0.695 |
| `s_supermarket` | 0.645 | 0.702 |

### 3.4. Weighting and final score

`livability_score = 100 * (0.2 * s_parks + 0.2 * s_restaurants_cafes + 0.2 * s_public_transport + 0.2 * s_school + 0.2 * s_supermarket)`

- **Equal weights (0.2 each), provisional.** Equal weighting is itself a value judgement, not a neutral default.
- **No separate weighting by type.** Each indicator weighs 20 %. Two of the five are counts and three are distances; a
  scenario that balances the two types is reported in [section 2 of results_and_validation.md](results_and_validation.md#2-sensitivity-scenarios-reported-only).
- **Reading a score:** the score is the average of the five normalised values, multiplied by 100. A score of 60 means
  that a building lies, on average, 60 % of the way from the worse to the better percentile bound. It does not mean
  that the building is better than 60 % of all buildings.
- **Compensatory:** a high value on one indicator can offset a low value on another.
- **Missing values:** none were present. Null, infinite or negative values would stop the run; nothing is imputed.
- **Stored fields:** the five `s_*` fields and `livability_score`, all float64 and unrounded, are added to the 17
  existing attributes. Geometries and all existing attributes are unchanged.
