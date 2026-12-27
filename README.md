# Berlin Livability Score

A building-level livability score for apartment buildings in Berlin, calculated from OpenStreetMap data.

**At a glance**

- **Coverage:** 85,442 apartment buildings, each with five spatial accessibility indicators and one composite score.
- **Score:** 0 to 100, median 51.31, mean 50.58. Higher means better access to the five selected amenities.
- **Pattern:** scores are highest in the centre and fall towards the outskirts (section 4.5).
- **Web map:** an interactive Leaflet map shows all five indicators and the score (section 7).

**Status:** data acquisition, the five indicators, the score and the web map are complete and validated. A separate
two-page methodology and validation report has been completed and reviewed, but is not yet in the repository. The
datasets are not yet available for download (section 12).

The livability score is a project-specific analytical index. It is not an official measure of residential quality
and is not intended to apply to other cities, other data or other purposes without re-evaluation (see section 4.1).

**Contents**

1. [Project overview and objectives](#1-project-overview-and-objectives)
2. [Study area, apartment buildings and spatial reference](#2-study-area-apartment-buildings-and-spatial-reference)
3. [Indicator selection and methodology](#3-indicator-selection-and-methodology)
4. [Composite livability score](#4-composite-livability-score)
5. [Validation procedures](#5-validation-procedures)
6. [Limitations](#6-limitations)
7. [Interactive web map](#7-interactive-web-map)
8. [Licence and attribution](#8-licence-and-attribution)
9. [AI-Assisted Development](#9-ai-assisted-development)
10. [Project milestones](#10-project-milestones)
11. [Repository structure](#11-repository-structure)
12. [Data availability](#12-data-availability)
13. [Installation and reproduction](#13-installation-and-reproduction)

## 1. Project overview and objectives

The project measures how well each apartment building in Berlin is served by five everyday amenities and combines
these measurements into one comparable livability score.

Objectives:

- Identify all apartment buildings in Berlin from OpenStreetMap.
- Calculate one indicator per amenity for every building, using transparent and reproducible rules.
- Normalise the indicators and combine them into a livability score from 0 to 100.
- Validate every step (checksums, independent recalculation, manual spot checks, sensitivity analysis).
- Deliver a GeoPackage with one attribute per indicator plus the score, an interactive web map, and a methodology and
  validation report.

## 2. Study area, apartment buildings and spatial reference

### 2.1 Data sources

| Data | Source | Retrieved |
|---|---|---|
| Berlin administrative boundary | OpenStreetMap relation 62422, via OSMnx geocoding (Nominatim) | 24 Dec 2026 |
| Apartment buildings | OpenStreetMap, via OSMnx and the Overpass API | 24 Dec 2026 |
| Parks, restaurants and cafes, public transport, schools, supermarkets | OpenStreetMap, via OSMnx and the Overpass API | 24-25 Dec 2026 |
| Official Berlin addresses (shown in the web map only, section 7.4) | "Adressen Berlin", Geoportal Berlin (WFS) | 27 Dec 2026 |

The amenity categories were downloaded separately, so they are not one simultaneous snapshot. The tags, server and
OpenStreetMap timestamp of each download are stored in the `download_metadata` layer of `berlin_amenities_v2.gpkg`.

### 2.2 Study area

The study area is the administrative boundary of Berlin (OSM relation 62422).

- **Apartment buildings** are selected within this boundary.
- **Amenities** were downloaded for Berlin plus a 1 km buffer (`study_area_1km`), so that buildings near the city
  boundary can reach facilities just outside it.
- **Schools and supermarkets** were downloaded again for Berlin plus 3 km (`study_area_3km`), because the 1 km
  buffer was not enough for some edge buildings.
- **Facilities outside Berlin count** like those inside.

### 2.3 Apartment buildings

Apartment buildings are OSM features tagged `building=apartments`. They were returned by an OSMnx query on the
Berlin boundary polygon.

- **Polygons only.** Only Polygon and MultiPolygon features are kept. The raw download held 85,447 features; 3
  points and 2 lines were left out, giving **85,442 buildings** (84,052 ways and 1,390 relations). The raw counts
  come from the original console output of the download and inspection, not from a committed run log (see
  section 6).
- **Inside the boundary.** All 85,442 buildings lie fully within the Berlin administrative boundary; none crosses
  it. The apartment data validation checked this in EPSG:25833 when the dataset was created, and again when the
  final version was saved. Either script stops without saving if any building lies outside.
- **Other residential tags are not included,** for example `building=residential` or `building=yes`. Their
  frequency was examined with `scripts/livability_berlin/inspection/step3c_tag_counts.py`.
- **Small footprints** under 20 m² (230 buildings) are flagged in `small_footprint` but kept.
- **Attributes kept:** OSM id and element type, name, address, `building:levels`, `building:use`, footprint area
  (`area_m2`) and retrieval date.

### 2.4 Building point and coordinate system

- **Building point.** Each building is represented by one point from `representative_point()`. This point is
  guaranteed to lie inside the building footprint, whereas a centroid can fall outside irregular or courtyard
  shapes.
- **Coordinate system.** All points, buffers and distances are calculated in ETRS89 / UTM zone 33N (EPSG:25833),
  in metres. The output GeoPackages keep the original geometry in EPSG:4326.
- **Straight-line distances.** All distances are straight lines, not walking routes.

## 3. Indicator selection and methodology

Five raw indicators are stored for every building, one attribute each. This section covers only how each raw
indicator is built. Combining them into a composite score is a separate calculation (section 4).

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

### 3.1 Parks within 800 m (`parks_800m`)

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
    area with many small park polygons can reach a high count (see finding 3 in section 4.7).

### 3.2 Restaurants and cafes within 800 m (`restaurants_cafes_800m`)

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

### 3.3 Distance to nearest public transport (`public_transport_dist_m`)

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

### 3.4 Distance to nearest school (`school_dist_m`)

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

### 3.5 Distance to nearest supermarket (`supermarket_dist_m`)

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

## 4. Composite livability score

The livability score calculation combines the five raw indicators from section 3 into one score per building, from 0
to 100. No indicator is recalculated or changed.

- **Script:** `scripts/livability_berlin/livability_score.py`
- **Output:** `outputs/livability_berlin/berlin_apartments_livability_score.gpkg`
- **Run log:** `outputs/livability_berlin/livability_score_run_log.txt`
- **Run:** 26 Dec 2026

The analytical method (sections 4.2 to 4.4) defines the stored score. The sensitivity scenarios (section 4.6) are
alternative calculations reported for comparison only; they do not change the stored score.

### 4.1 What the score is, and what it is not

- **A project-specific analytical index.** The score summarises five selected, OSM-derived accessibility
  indicators under the choices documented here: indicators, 800 m radius, straight-line distances, percentile
  clipping and equal weights.
- **Relative to this dataset.** The clipping bounds come from Berlin's 85,442 apartment buildings. A score of 100
  would mean that a building reaches the better percentile bound (P5 or P95) on every indicator. It is a relative
  position within this dataset, not an absolute standard.
- **Not an official or universal measure.** It is not an official measure of residential quality and does not
  capture housing quality, rents, safety, noise, air quality or other aspects of livability. Scores from other
  cities or data snapshots are not comparable without recalculation.

### 4.2 Percentile clipping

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

### 4.3 Normalisation to 0-1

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

### 4.4 Weighting and final score

`livability_score = 100 * (0.2 * s_parks + 0.2 * s_restaurants_cafes + 0.2 * s_public_transport + 0.2 * s_school + 0.2 * s_supermarket)`

- **Equal weights (0.2 each), provisional.** Equal weighting is itself a value judgement, not a neutral default.
- **Distances weigh 60 %, counts 40 %,** because three of the five indicators are distances.
- **Reading a score:** the score is the average of the five normalised values, multiplied by 100. A score of 60 means
  that a building lies, on average, 60 % of the way from the worse to the better percentile bound. It does not mean
  that the building is better than 60 % of all buildings.
- **Compensatory:** a high value on one indicator can offset a low value on another.
- **Missing values:** none were present. Null, infinite or negative values would stop the run; nothing is imputed.
- **Stored fields:** the five `s_*` fields and `livability_score`, all float64 and unrounded, are added to the 17
  existing attributes. Geometries and all existing attributes are unchanged.

### 4.5 Results

**Score distribution** (85,442 buildings):

| Min | P5 | Median | Mean | P95 | Max |
|---|---|---|---|---|---|
| 0.00 | 22.33 | 51.31 | 50.58 | 76.63 | 98.01 |

| Score band | 0-<10 | 10-<20 | 20-<30 | 30-<40 | 40-<50 | 50-<60 | 60-<70 | 70-<80 | 80-<90 | 90-100 |
|---|---|---|---|---|---|---|---|---|---|---|
| Buildings | 1,153 | 2,164 | 5,634 | 12,138 | 18,928 | 21,076 | 14,387 | 7,651 | 2,094 | 217 |

- **Highest score:** 98.01 (one building, `way/62182565`). No building reaches 100.
- **Lowest score:** 0.00 (157 buildings; see finding 2 in section 4.7).

**Groups (tie-aware).** Quintiles are formed from the score thresholds P20, P40, P60 and P80, so buildings with
identical scores are always in the same group. The top and bottom 10 % contain every building at or beyond the
score of the 8,544th building, including all buildings tied at that cutoff.

- **Quintile sizes:** 17,089 / 17,088 / 17,088 / 17,088 / 17,089
- **Top 10 %:** 8,544 buildings, cutoff score 71.3156, 1 building tied at the cutoff
- **Bottom 10 %:** 8,544 buildings, cutoff score 29.5075, 1 building tied at the cutoff

**Spatial plausibility** (reported for review, not a pass/fail check). Scores fall with distance from
Alexanderplatz (Spearman rho = -0.564):

| Distance from Alexanderplatz | 0-<3 km | 3-<6 km | 6-<10 km | 10-<15 km | 15 km or more |
|---|---|---|---|---|---|
| Buildings | 8,062 | 23,467 | 27,460 | 20,427 | 6,026 |
| Mean score | 69.04 | 57.98 | 48.75 | 41.98 | 34.52 |

The five normalised indicators are only weakly to moderately correlated with each other (Spearman rho from -0.006
for public transport and school to 0.401 for restaurants/cafes and supermarkets).

**Manual spot checks.** For six buildings, each step (raw value, clipped value, normalised value, score) was
recalculated by hand from the stored thresholds. All six agree with the calculated score:

| Spot check | Building | Score |
|---|---|---|
| Central (Alexanderplatz) | `way/23748038` | 84.65 |
| Inner west (Charlottenburg) | `way/674298153` | 76.05 |
| Outer (Marzahn-Hellersdorf) | `way/698917550` | 60.02 |
| Boundary area | `way/279533042` | 21.38 |
| Highest score | `way/62182565` | 98.01 |
| Lowest score (smallest OSM id of the 157 tied at 0) | `relation/11010830` | 0.00 |

The buildings and their scores are shown in `livability_score_spotcheck_map.html`.

**Validation.** The run passed all 113 checks. 112 are recorded in the `validation_checks` layer; the last one
confirms that this layer was written and read back correctly. The checks include:

- unchanged input checksums;
- 85,442 buildings with valid geometries, none missing or empty;
- valid indicator values;
- thresholds agreeing between NumPy and pandas;
- normalised values within 0-1, in the right direction, and equal to an independent `numpy.interp` calculation;
- the score equal to an independent row-by-row sum;
- tie-aware group checks;
- a read-back of every output layer.

### 4.6 Sensitivity scenarios (reported only)

The sensitivity scenarios test how much the ranking depends on the method choices. They are **not** part of the
analytical method: the stored score always uses equal weights and the 800 m counts.

- **Leave one out (5 scenarios):** one indicator is dropped and the other four are weighted 0.25 each.
- **Counts and distances balanced:** parks and restaurants/cafes 0.25 each, the three distances 1/6 each, so that
  counts and distances each weigh 50 %.
- **500 m instead of 800 m:** both counts are recalculated in memory with a 500 m radius, using exactly the
  counting rules of the two count indicators (sections 3.1 and 3.2). Each gets its own P5/P95 (parks 1 / 12,
  restaurants and cafes 0 / 103). Before the
  500 m counts are used, the same code recalculates the 800 m counts and checks that they reproduce the stored
  indicators exactly. The 500 m counts are not stored as indicators.

Each scenario is compared with the main score:

- **Spearman rho:** rank correlation, with average ranks for ties.
- **Mean / max change:** absolute change in score points.
- **Quintile changed:** share of buildings whose quintile changes.
- **Top / bottom 10 % kept:** share of the main score's top or bottom 10 % that remains in that group under the
  scenario.

All groups have 8,544 buildings, with one building tied at each cutoff.

| Scenario | Spearman rho | Mean change | Max change | Quintile changed | Top 10 % kept | Bottom 10 % kept |
|---|---|---|---|---|---|---|
| Leave out parks | 0.931 | 5.17 | 19.04 | 35.8 % | 75.7 % | 82.5 % |
| Leave out restaurants and cafes | 0.939 | 8.00 | 19.39 | 30.5 % | 56.5 % | 95.7 % |
| Leave out public transport | 0.936 | 5.53 | 20.00 | 36.4 % | 77.5 % | 72.7 % |
| Leave out school | 0.943 | 5.31 | 20.00 | 33.2 % | 82.6 % | 72.3 % |
| Leave out supermarket | 0.946 | 5.18 | 19.28 | 31.7 % | 85.3 % | 75.0 % |
| Counts and distances balanced | 0.990 | 3.26 | 9.89 | 14.4 % | 90.9 % | 92.3 % |
| 500 m instead of 800 m | 0.967 | 2.95 | 17.76 | 25.1 % | 79.6 % | 88.6 % |

The cutoff scores and tie counts for every scenario are stored in the `score_sensitivity` layer.

### 4.7 Findings

1. **The top 10 % is most sensitive to the restaurant and cafe indicator.** When restaurants and cafes are left
   out, 56.5 % of the main top 10 % (4,830 of 8,544 buildings) stays in the top 10 %. With any other single
   indicator left out, 75.7 % to 85.3 % stays.

   This describes the sensitivity of the top 10 % ranking to this indicator. It does not mean that restaurants
   and cafes alone determine the top ranking; the other four indicators also contribute. The normalised
   restaurant and cafe values remain skewed after clipping (median 0.092, mean 0.229).
2. **157 buildings score exactly 0.** For each of them, all five indicators reach their respective worst
   normalised value (0) after percentile clipping: no more than 4 parks and no more than 3 restaurants or cafes
   within 800 m, and at least 331.68 m to public transport, 627.44 m to a school and 636.88 m to a supermarket.

   A score of 0 therefore means "at or beyond the worse percentile bound on every indicator", not missing data or
   an error.
3. **Small park polygons count individually.** `parks_800m` counts every retained park polygon once, whatever its
   size. An area with many small park polygons can therefore reach the maximum park score.
4. **The overall ranking is stable, but quintile membership changes.** These are two different measures.
   - **Overall ranking:** Spearman rho is 0.931 to 0.946 for the leave-one-out scenarios, 0.990 for counts and
     distances balanced, and 0.967 for 500 m.
   - **Quintile membership:** 30.5 % to 36.4 % of buildings change quintile when one indicator is left out,
     14.4 % with counts and distances balanced, and 25.1 % with 500 m.

   A stable overall ranking does not mean that individual buildings keep their quintile. Quintile assignments of
   individual buildings should be read with this in mind.
5. **The spatial pattern is plausible.** Scores fall from a mean of 69.04 within 3 km of Alexanderplatz to 34.52
   at 15 km or more (Spearman rho = -0.564).

   This is reported as a plausibility check, not as a pass/fail criterion. It does not show that central areas are
   better places to live in general, only that they score higher on the five selected indicators.

## 5. Validation procedures

Some safeguards are shared by the indicator scripts and the scoring script; others apply to only one of them.

**Shared by the five indicator scripts and the scoring script:**

- **Checksums.** Each script checks the MD5 checksums of its inputs before it starts, and again after it finishes
  to show the inputs were not changed.
- **No partial results.** Outputs go to temporary files first. They get their final names only if every check
  passes, and existing files are never overwritten.
- **Checks.** Feature counts, CRS, geometry validity, unique OSM ids, value ranges, missing values, and confirmation
  that all earlier attributes and geometries are unchanged.
- **Read-back.** The output GeoPackage is read back and compared with the calculated values before it is released.
- **Records.**
  - Every indicator GeoPackage and the score GeoPackage have a `processing_metadata` layer and a spot-check layer.
  - The three distance indicators and the score also store their checks in a `validation_checks` layer.
  - All indicators except parks, and the score, have a copy of the console output (`*_run_log.txt`).

**Indicator scripts only:**

- **Independent recalculation.** Each indicator is cross-checked by a second, independent method. For distances
  this is an independent nearest-neighbour check, to within 1 mm.
- **Coverage (distance indicators only).** The script confirms that the nearest facility lies inside the
  downloaded area, so a closer facility cannot be missing.
- **Spot checks.** Each indicator is checked by hand on representative buildings (central, outer, inner west and
  near the boundary). These checks use brute force over all facilities, without a spatial index, and each comes
  with a Folium map (`*_spotcheck_map.html`).
- **Duplicates.** The effect of flagged duplicate facilities is measured and reported.

**Scoring script only** (details in section 4.5):

- **Independent recalculation.** The normalised values and the score are each recalculated by a second method.
- **Spot checks.** The score of six buildings is recalculated by hand from the stored thresholds, without the
  brute-force facility search used for the indicators.
- **Additional records.** The score GeoPackage also stores the normalisation thresholds
  (`normalisation_parameters`), the sensitivity results (`score_sensitivity`) and the score spot checks
  (`spotchecks_score`).

## 6. Limitations

- **OpenStreetMap coverage.** Completeness and tagging vary across the city. Missing or wrongly tagged buildings
  and amenities directly affect the results.
- **Fixed snapshot.** The data reflects OpenStreetMap on 24-25 Dec 2026. Running the download scripts again
  retrieves the current OpenStreetMap data, which will differ.
- **Distance method.** Distances are straight lines, not walking routes. Barriers such as rivers, railways and
  motorways are ignored.
- **Amenity quality ignored.** Counts and distances say nothing about park size, opening hours, service frequency
  or school type. See the indicator-specific limitations in section 3.
- **Apartment selection.** Only buildings tagged `building=apartments` are included. Residential buildings tagged
  otherwise are left out.
- **Score construction.** The score is a project-specific index (section 4.1).
  - **Relative bounds:** the bounds are relative to Berlin's apartment buildings.
  - **Lost detail:** clipping removes differences beyond the 5th and 95th percentiles.
  - **Weights:** the equal weights are provisional, and the score is compensatory.
  - **Ranking sensitivity:** individual quintile assignments depend on the indicator set and the radius
    (section 4.7).
- **Missing logs.**
  - The data acquisition scripts were run from a temporary working folder and have been recovered (see
    `scripts/livability_berlin/acquisition/README.md`).
  - The boundary and apartment-building scripts printed to the console only, so no run logs exist for them.
  - The parks indicator has no saved run log and no `validation_checks` layer. Its spot checks and parameters are
    stored in its GeoPackage (`spotchecks_parks_800m`, `park_node_review`, `processing_metadata`).
  - The restaurants and cafes indicator has a run log but no `validation_checks` layer.
- **Absolute paths.** The scripts contain absolute Windows paths and must be adapted before running on another
  machine.

## 7. Interactive web map

The web map is a static Leaflet application in `outputs/livability_berlin/web/`. It needs no build step, but it must be
opened through a local web server. It displays the validated results; it does not calculate anything.

### 7.1 Map layers

One layer is shown at a time. Parks within 800 m is the default. The five raw indicators and the composite score are
kept apart in the layer list and in the building details.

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
  values and the score. Section 7.4 explains where the addresses come from.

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

The score is relative to Berlin's apartment buildings and uses provisional equal weights. Sections 4.1 to 4.4 explain
the method and what the score does and does not measure.

### 7.2 Map data

`export_web_data.py` copies the values, without rounding, from the final score GeoPackage
(`berlin_apartments_livability_score.gpkg`) to `web/data/apartments.geojson`. It also exports the Berlin boundary and
writes the source, checksums and value ranges to `web/data/data_info.json`.

- **Validation:** the export passed all 46 checks (`web_export_run_log.txt`). All indicator values and scores in the
  GeoJSON are identical to those in the GeoPackage.
- **Coordinates** are written with 7 decimal places (about 1 cm).
- **Configuration:** layer names, class breaks and colours are set in `web/config/indicators.json`.

### 7.3 Running the web map

1. Make sure `web/data/apartments.geojson` (68 MiB) exists. It is not in the repository and not yet available for
   download (section 12). To create it, run `export_web_data.py`, which needs the final score GeoPackage.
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
- **Background map:** in testing, CARTO delivered no tiles at zoom levels 19 and 20. The buildings remain visible.
- **Internet access** is needed for the Leaflet library and the background map.

### 7.4 Building addresses

Clicking a building shows its address. Many apartment buildings have no address tag of their own in OpenStreetMap, so
the web map uses three separate sources. Addresses are for display only and are not used in any indicator or in the
score.

Only one source is shown per building, in this order. The sources are never mixed, and each has its own label:

| Order | Source | Label in the map | Buildings |
|---|---|---|---:|
| 1 | Address tag of the OSM building | from the OSM building itself | 19,824 |
| 2 | OSM address points of the building | from an OSM address point | 14,941 |
| 3 | Official Berlin addresses | official Berlin address, Quality A | 45,948 |
| | **With an address** | | **80,713 (94.47 %)** |
| | Without an address | no address tag on the OSM building itself | 4,729 |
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

## 8. Licence and attribution

**Code.** The original source code (Python, JavaScript, HTML, CSS) is released under the MIT licence; see `LICENSE`.

**OpenStreetMap-derived data.** The MIT licence does not cover data. Except for the official addresses described below,
all geodata in this project is derived from OpenStreetMap: © OpenStreetMap contributors
(https://www.openstreetmap.org/copyright). This data is available under the Open Data Commons Open Database License
(ODbL) 1.0 (https://opendatacommons.org/licenses/odbl/1-0/).

- **Which files this covers.**
  - `outputs/livability_berlin/web/data/*.geojson` and `recovered_addresses.json` in the same folder
  - the data embedded in the HTML maps
  - the GeoPackages, if they are published (section 12)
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
  - The key is not included in this repository. Each user provides their own (see section 7.3).
  - Leaflet loads tiles from the browser, so the key is visible in browser network requests. Restrict it to your
    own domain or localhost.

## 9. AI-Assisted Development

This project was developed with the assistance of generative AI tools, primarily Claude (Anthropic) and ChatGPT (OpenAI).

AI assistance was used throughout the development process, including workflow planning, Python script development, geospatial data processing, debugging, validation design, methodological discussions and technical documentation.

The AI tools served as development and analytical assistants, not as project authors. All methodological decisions, critical reviews, validation approvals and responsibility for the final results remain with the human project author.

## 10. Project milestones

The dates below are when each piece of work was completed. Git commits carry the dates they were actually made: the
repository was created after the earlier milestones were complete, and no commit is backdated.

| Milestone | Completed | Status |
|---|---|---|
| Berlin boundary and apartment-building acquisition | 24 Dec 2026 | Complete |
| OSM amenity acquisition and processing | 25 Dec 2026 | Complete |
| Spatial accessibility indicators (all five) | 25-26 Dec 2026 | Complete |
| Interactive web map, first version (four indicators) | 26 Dec 2026 | Complete |
| Repository setup | 26 Dec 2026 | Complete |
| Livability score methodology and calculation | 26 Dec 2026 | Complete |
| Validation and sensitivity analysis of the score | 26 Dec 2026 | Complete |
| Web map extended with the supermarket indicator and the livability score | 27 Dec 2026 | Complete |
| Building addresses in the web map: OSM address points and official Berlin addresses | 27 Dec 2026 | Complete |
| Methodology and validation report | 27 Dec 2026 | Complete; not yet in the repository |
| Publication of the datasets for download | - | Planned |

## 11. Repository structure

```
README.md, LICENSE, environment.yml, .gitignore, .gitattributes
scripts/livability_berlin/
  acquisition/                         data acquisition: boundary, apartments, amenities (recovered as run)
  inspection/                          boundary and apartment diagnostics and inspection (not part of the pipeline)
  indicator_*.py                       spatial accessibility indicators: one script per indicator
  livability_score.py                  normalisation, score and sensitivity analysis
  export_web_data.py                   final score GeoPackage -> GeoJSON for the web map
  recover_addresses.py                 OSM address points -> address lookup file for the web map
  add_official_addresses.py            official Berlin addresses -> second address lookup file for the web map
  official_address_exclusions.csv      reviewed buildings that get no official address
outputs/livability_berlin/
  *_run_log.txt                        console output of the indicators (except parks), the score and the web export
                                       (web_export_run_log.txt)
  *_spotcheck_map.html                 manual spot-check maps (Folium, OpenStreetMap tiles)
  berlin_boundary_map.html             boundary inspection map
  acquisition_logs/                    run logs of the amenity acquisition scripts
  web/                                 interactive web map (Leaflet)
    index.html, css/, js/              page, styles and map code
    config/                            layer settings and an example file for the CARTO key
    data/                              Berlin boundary, export metadata, recovered and official addresses
                                       (apartments.geojson is not in Git)
```

The numbers in the acquisition and inspection script names give their order in the workflow. The completed methodology
and validation report is not yet in the repository; its planned location is
`docs/livability_methodology_validation.pdf`.

## 12. Data availability

The repository contains the code, run logs, spot-check maps and small web files, but not the large datasets.
**They are not yet available for download.** Publication as GitHub Release assets is planned.

**Not in the repository:**

- the three input GeoPackages listed below
- the five indicator GeoPackages (36 to 45 MiB each)
- the final score GeoPackage `berlin_apartments_livability_score.gpkg` (43.5 MiB, MD5
  `fb25ea16efdc23d4a1b856d5485869f4`)
- `web/data/apartments.geojson` (68 MiB)
- the full apartment and amenity maps (47 MiB and 11 MiB)
- raw OSM downloads, including the original apartment response used by `recover_addresses.py` and
  `add_official_addresses.py` (section 7.4)
- the original download of the official Berlin addresses (223 MiB, section 7.4)

**Accepted input snapshot.** The accepted analysis starts from three GeoPackages in `data/livability_berlin/`. They
are needed to reproduce the accepted results, because a new download would return different OpenStreetMap data. Until
they are published, the scripts can only be run on newly downloaded data, and the results will differ.

| File | Size | MD5 |
|---|---|---|
| `berlin_boundary.gpkg` | 0.2 MiB | `62f43e6cd6ed59e2b8b69a67f02f27c6` |
| `berlin_apartments_v2.gpkg` | 36.1 MiB | `290435c7aef802186b1933186ce35084` |
| `berlin_amenities_v2.gpkg` | 10.3 MiB | `3c17478ecff734d55564dd4752dea95f` |

**Licence:** the datasets listed in this table are derived from OpenStreetMap and are subject to the ODbL (section 8).

## 13. Installation and reproduction

The scripts were developed and run on Windows with Conda. Read "Input checksums" and "Existing outputs" below before
running any script. To view the web map, see section 7.3.

1. **Get the code and create the environment.**

   ```
   git clone https://github.com/prakash023/berlin-livability-score.git
   cd berlin-livability-score
   conda env create -f environment.yml
   conda activate agentic_gis
   ```

   Keep the environment active when running the scripts. `livability_score.py` can crash if Python is started without it.

2. **Adapt the paths.** Each script below has two absolute paths near the top. Set them to your own folders:
   - **`ENV`** (all scripts): the folder of the Conda environment. The scripts use it to set the PROJ and GDAL data
     paths for their own process only.
   - **`PROJECT`**: the project folder, in `step2_boundary_save.py`, `step3a_download.py`, `step3d_save_map.py`,
     `step4c_coverage_map.py`, all `indicator_*.py` scripts, `livability_score.py` and `export_web_data.py`.
   - **`DATA`**: the `data/livability_berlin` folder, in `step3f_save_v2.py`, `step4a_download.py`,
     `step4a_download_parks_run.py`, `step4b_process.py`, `step4d_download_3km.py` and `step4e_build_v2.py`.

   `recover_addresses.py` and `add_official_addresses.py` also use `ENV` and `PROJECT`, and have a third path,
   `RESPONSE`, for the original OSM response. `add_official_addresses.py` has a fourth path, `OFFICIAL`, for the
   original download of the official addresses.

   Other path constants, such as `OUT_DIR`, are derived from these. The working folder (`WORK` or `SCRATCH`) is
   passed as an argument, as shown in the next step.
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
5. **Calculate the score.** Run `livability_score.py`.
6. **Export the web data.** Run `export_web_data.py`. It reads the final score GeoPackage written by
   `livability_score.py` and the Berlin boundary, and exports all five indicators and the score for the web map.
7. **Optional: regenerate the address lookups.** Run `recover_addresses.py`, then `add_official_addresses.py`. They need
   the original downloads, which are not in the repository (section 7.4). The finished lookup files are included, so
   this step is not needed for the web map.

**Input checksums.** The indicator scripts, `livability_score.py`, `export_web_data.py`, `recover_addresses.py` and
`add_official_addresses.py` check the MD5 checksums of their input datasets against the accepted versions and stop if
one differs. The acquisition scripts do not check input checksums, and `indicator_parks_800m.py` does not check the
boundary file, which it uses only to choose a spot-check building.

This prevents silent changes to validated results, but it also limits what a rerun can do:

- **Reproducing the accepted results from the input snapshot.** Place the three files listed in section 12 in
  `data/livability_berlin/`, skip the acquisition scripts (item 3 above) and start with item 4. These files are the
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
  therefore stops at first. Before running it, compare the new GeoPackage with the results in this README (or with the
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
3. **Move the existing files to a backup folder; do not delete them.** For example, in PowerShell from the root of the
   separate clone:

   ```
   $backup = "..\berlin-livability-backup"
   New-Item -ItemType Directory $backup -ErrorAction Stop
   Move-Item outputs\livability_berlin\berlin_boundary_map.html $backup
   Move-Item outputs\livability_berlin\*_spotcheck_map.html $backup
   Move-Item outputs\livability_berlin\web\data\berlin_boundary.geojson $backup
   Move-Item outputs\livability_berlin\web\data\data_info.json $backup
   Move-Item outputs\livability_berlin\web\data\recovered_addresses.json $backup
   Move-Item outputs\livability_berlin\web\data\official_addresses.json $backup
   ```

   Move only the files for the scripts you want to rerun. GeoPackages and other large files are not in the
   repository; if you have added them to the clone, move the outputs of those scripts as well, but keep their inputs.
4. **Compare the new results** with the files in the backup folder and the results in this README.
5. **To return to the committed versions,** restore only the files you moved. First copy any new results you want to
   keep to another folder, because restoring a file replaces the new version at that path. Run only the lines for
   files you moved:

   ```
   git restore -- outputs/livability_berlin/berlin_boundary_map.html
   git restore -- outputs/livability_berlin/parks_800m_spotcheck_map.html
   git restore -- outputs/livability_berlin/restaurants_cafes_800m_spotcheck_map.html
   git restore -- outputs/livability_berlin/public_transport_dist_spotcheck_map.html
   git restore -- outputs/livability_berlin/school_dist_spotcheck_map.html
   git restore -- outputs/livability_berlin/supermarket_dist_spotcheck_map.html
   git restore -- outputs/livability_berlin/livability_score_spotcheck_map.html
   git restore -- outputs/livability_berlin/web/data/berlin_boundary.geojson
   git restore -- outputs/livability_berlin/web/data/data_info.json
   git restore -- outputs/livability_berlin/web/data/recovered_addresses.json
   git restore -- outputs/livability_berlin/web/data/official_addresses.json
   ```

   Do not restore the whole `outputs/livability_berlin` folder: that would also discard any other uncommitted changes
   to tracked files in it.
