# Results, sensitivity and validation

Part of the [Berlin Livability Score](../README.md) documentation. All statistics refer to the
85,442 apartment buildings and the accepted run of 26 Dec 2026.

## 1. Results

**Score distribution** (85,442 buildings):

| Min | P5 | Median | Mean | P95 | Max |
|---|---|---|---|---|---|
| 0.00 | 22.33 | 51.31 | 50.58 | 76.63 | 98.01 |

| Score band | 0-<10 | 10-<20 | 20-<30 | 30-<40 | 40-<50 | 50-<60 | 60-<70 | 70-<80 | 80-<90 | 90-100 |
|---|---|---|---|---|---|---|---|---|---|---|
| Buildings | 1,153 | 2,164 | 5,634 | 12,138 | 18,928 | 21,076 | 14,387 | 7,651 | 2,094 | 217 |

- **Highest score:** 98.01 (one building, `way/62182565`). No building reaches 100.
- **Lowest score:** 0.00 (157 buildings; see finding 2 in [section 3](#3-findings)).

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

**Spot checks.** For six buildings, the script recalculated each step (raw value, clipped value, normalised value,
score) separately from the stored thresholds. All six agree with the calculated score:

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

## 2. Sensitivity scenarios (reported only)

The sensitivity scenarios test how much the ranking depends on the method choices. They are **not** part of the
analytical method: the stored score always uses equal weights and the 800 m counts.

- **Leave one out (5 scenarios):** one indicator is dropped and the other four are weighted 0.25 each.
- **Counts and distances balanced:** parks and restaurants/cafes 0.25 each, the three distances 1/6 each, so that
  counts and distances each weigh 50 %.
- **500 m instead of 800 m:** both counts are recalculated in memory with a 500 m radius, using exactly the
  counting rules of the two count indicators ([section 2.1 of methodology.md](methodology.md#21-parks-within-800-m-parks_800m) and [section 2.2 of methodology.md](methodology.md#22-restaurants-and-cafes-within-800-m-restaurants_cafes_800m)). Each gets its own P5/P95 (parks 1 / 12,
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

## 3. Findings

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

## 4. Validation procedures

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
- **Spot checks.** The script recalculates each indicator separately for representative buildings (central, outer, inner
  west and near the boundary). These checks use brute force over all facilities, without a spatial index, and each comes
  with a Folium map (`*_spotcheck_map.html`).
- **Duplicates.** The effect of flagged duplicate facilities is measured and reported.

**Scoring script only** (details in [section 1](#1-results)):

- **Independent recalculation.** The normalised values and the score are each recalculated by a second method.
- **Spot checks.** The script recalculates the score of six buildings separately from the stored thresholds, without the
  brute-force facility search used for the indicators.
- **Additional records.** The score GeoPackage also stores the normalisation thresholds
  (`normalisation_parameters`), the sensitivity results (`score_sensitivity`) and the score spot checks
  (`spotchecks_score`).

## 5. Limitations

- **OpenStreetMap coverage.** Completeness and tagging vary across the city. Missing or wrongly tagged buildings
  and amenities directly affect the results.
- **Fixed snapshot.** The data reflects OpenStreetMap on 24-25 Dec 2026. Running the download scripts again
  retrieves the current OpenStreetMap data, which will differ.
- **Distance method.** Distances are straight lines, not walking routes. Barriers such as rivers, railways and
  motorways are ignored.
- **Amenity quality ignored.** Counts and distances say nothing about park size, opening hours, service frequency
  or school type. See the indicator-specific limitations in [section 2 of methodology.md](methodology.md#2-indicators).
- **Apartment selection.** Only buildings tagged `building=apartments` are included. Residential buildings tagged
  otherwise are left out.
- **Score construction.** The score is a project-specific index ([section 3.1 of methodology.md](methodology.md#31-what-the-score-is-and-what-it-is-not)).
  - **Relative bounds:** the bounds are relative to Berlin's apartment buildings.
  - **Lost detail:** clipping removes differences beyond the 5th and 95th percentiles.
  - **Weights:** the equal weights are provisional, and the score is compensatory.
  - **Ranking sensitivity:** individual quintile assignments depend on the indicator set and the radius
    ([section 3](#3-findings)).
- **Missing logs.**
  - The data acquisition scripts were run from a temporary working folder and have been recovered (see
    [acquisition/README.md](../scripts/livability_berlin/acquisition/README.md)).
  - The boundary and apartment-building scripts printed to the console only, so no run logs exist for them.
  - The parks indicator has no saved run log and no `validation_checks` layer. Its spot checks and parameters are
    stored in its GeoPackage (`spotchecks_parks_800m`, `park_node_review`, `processing_metadata`).
  - The restaurants and cafes indicator has a run log but no `validation_checks` layer.
- **Absolute paths.** The scripts contain absolute Windows paths and must be adapted before running on another
  machine.
