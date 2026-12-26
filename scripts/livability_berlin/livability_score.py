"""Step 6 - normalisation and final livability score for Berlin apartment buildings.

Method (approved Step 6 plan):
  1. Clip each indicator at its 5th and 95th percentiles (numpy "linear", Hyndman-Fan type 7, all 85,442 buildings).
  2. Scale to 0-1 (min-max after clipping). Counts: (x_c - P5) / (P95 - P5). Distances: (P95 - x_c) / (P95 - P5).
     1 always means better.
  3. livability_score = 100 * sum(w_i * s_i) with equal weights 0.2 (provisional).
Sensitivity (reported only): 5 leave-one-out weight scenarios, counts/distances balanced, and 500 m instead of 800 m
for the two count indicators (recounted in memory with the accepted Step 5.1 / 5.2 rules; not stored as indicators).
No indicator is recalculated or changed. Missing or invalid values stop the run (no imputation).

Inputs (read-only, checksum-verified):
  outputs/livability_berlin/berlin_apartments_parks_restaurants_pt_school_supermarket.gpkg (layer apartments, Step 5.5)
  data/livability_berlin/berlin_amenities_v2.gpkg (layers parks, restaurants_cafes; 500 m sensitivity only)
Outputs (new): outputs/livability_berlin/berlin_apartments_livability_score.gpkg and livability_score_spotcheck_map.html.
  Written to temporary files first; released only after all checks pass.
Run with: conda run -n agentic_gis python scripts/livability_berlin/livability_score.py
"""
import os
import sys
import hashlib
import platform
from datetime import datetime, timezone

# Use this environment's own PROJ/GDAL data (process only; system variables are not changed)
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj")
os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from shapely.geometry import Point
import pyproj
import pyogrio
import scipy
from scipy.stats import spearmanr
import folium
import xyzservices.providers as xyz

# ---------------- parameters ----------------
PROJECT = r"I:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
OUT_DIR = os.path.join(PROJECT, "outputs", "livability_berlin")
APTS_IN = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_pt_school_supermarket.gpkg")
AMEN = os.path.join(PROJECT, "data", "livability_berlin", "berlin_amenities_v2.gpkg")
EXPECTED_MD5 = {APTS_IN: "86b3dd59b1caea75e3e517956922ca72", AMEN: "3c17478ecff734d55564dd4752dea95f"}

OUT_GPKG = os.path.join(OUT_DIR, "berlin_apartments_livability_score.gpkg")
OUT_MAP = os.path.join(OUT_DIR, "livability_score_spotcheck_map.html")
TMP_GPKG = os.path.join(OUT_DIR, "berlin_apartments_livability_score__tmp.gpkg")
TMP_MAP = os.path.join(OUT_DIR, "livability_score_spotcheck_map__tmp.html")

CRS = 25833                       # ETRS89 / UTM zone 33N, metres (500 m sensitivity counting only)
EXPECTED_APTS = 85442
PERCENTILES = (5, 95)
PCT_METHOD = "linear"             # numpy / pandas default, Hyndman-Fan type 7
SCORE = "livability_score"

# raw indicator -> normalised field, direction ("higher" or "lower" is better), expected dtype
INDICATORS = [
    {"raw": "parks_800m", "s": "s_parks", "better": "higher", "kind": "int"},
    {"raw": "restaurants_cafes_800m", "s": "s_restaurants_cafes", "better": "higher", "kind": "int"},
    {"raw": "public_transport_dist_m", "s": "s_public_transport", "better": "lower", "kind": "float"},
    {"raw": "school_dist_m", "s": "s_school", "better": "lower", "kind": "float"},
    {"raw": "supermarket_dist_m", "s": "s_supermarket", "better": "lower", "kind": "float"},
]
S_FIELDS = [i["s"] for i in INDICATORS]
WEIGHTS = {"s_parks": 0.2, "s_restaurants_cafes": 0.2, "s_public_transport": 0.2, "s_school": 0.2, "s_supermarket": 0.2}

# buildings at or beyond each bound (read-only preview in the approved plan): (<= P5, >= P95)
EXPECTED_AT_BOUNDS = {"parks_800m": (6255, 4557), "restaurants_cafes_800m": (6383, 4309),
                      "public_transport_dist_m": (4273, 4273), "school_dist_m": (4273, 4273),
                      "supermarket_dist_m": (4273, 4273)}

# sensitivity weight scenarios (reported only)
WEIGHT_SCENARIOS = {f"leave_out_{f[2:]}": {g: (0.0 if g == f else 0.25) for g in S_FIELDS} for f in S_FIELDS}
WEIGHT_SCENARIOS["counts_distances_balanced"] = {"s_parks": 0.25, "s_restaurants_cafes": 0.25,
                                                 "s_public_transport": 1 / 6, "s_school": 1 / 6, "s_supermarket": 1 / 6}

# 500 m sensitivity: accepted Step 5.1 / 5.2 counting rules, only the radius changes
RADIUS_MAIN, RADIUS_ALT = 800, 500
QUAD_SEGS = 64                    # 256-sided buffer polygon, as in Steps 5.1 and 5.2
EXPECTED_PARKS_COUNTED = 2776     # retained park polygons (Step 5.1)
EXPECTED_FOOD = 7554              # restaurants and cafes (Step 5.2)

# plausibility: distance bands from Alexanderplatz (reported only)
CENTRE_LONLAT = (13.4132, 52.5219)
CENTRE_BANDS_KM = [0, 3, 6, 10, 15, np.inf]

SPOT_IDS = {"central (Alexanderplatz)": ("way", 23748038), "outer (Marzahn-Hellersdorf)": ("way", 698917550),
            "inner west (Charlottenburg)": ("way", 674298153), "boundary area (closest to city boundary)": ("way", 279533042)}

checks = {}
created_tmp = []     # temporary files created by this run (removed if the run does not complete)


def check(name, ok):
    checks[name] = bool(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}")


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def abort(msg):
    for f in created_tmp:
        if os.path.exists(f):
            os.remove(f)
            print(f"  removed temporary file {f}")
    sys.exit(f"STOP: {msg} - no final output written")


def failed():
    return [k for k, v in checks.items() if not v]


def thresholds(x):
    """5th and 95th percentile of x (numpy linear)."""
    p5, p95 = np.percentile(x, PERCENTILES, method=PCT_METHOD)
    return float(p5), float(p95)


def normalise(x, p5, p95, better):
    """Clip x to [P5, P95], then scale to 0-1 so that 1 is better."""
    xc = np.clip(x, p5, p95)
    return (xc - p5) / (p95 - p5) if better == "higher" else (p95 - xc) / (p95 - p5)


def weighted_score(svals, weights):
    """100 * sum(w_i * s_i); svals is a dict field -> array."""
    return 100.0 * sum(weights[f] * svals[f] for f in S_FIELDS)


def quintile_groups(score):
    """Quintile 1-5 from score thresholds (P20, P40, P60, P80, numpy linear). Identical scores always share a group;
    group sizes may differ slightly from 20 %."""
    cuts = np.percentile(score, [20, 40, 60, 80], method=PCT_METHOD)
    return np.searchsorted(cuts, score, side="right") + 1


def tail_group(score, share, top):
    """All buildings at or beyond the score of the k-th building (k = round(share * N)), including every building
    tied at the cutoff. Returns a boolean mask and the cutoff score."""
    k = int(round(share * len(score)))
    cutoff = np.sort(score)[::-1][k - 1] if top else np.sort(score)[k - 1]
    return (score >= cutoff if top else score <= cutoff), float(cutoff)


def group_checks(score):
    """Tie-handling checks for one score, plus the actual group sizes."""
    q = quintile_groups(score)
    sizes = {f"q{g}": int((q == g).sum()) for g in range(1, 6)}
    same = pd.DataFrame({"score": score, "q": q}).groupby("score")["q"].nunique().max() == 1
    covered = bool(np.isin(q, [1, 2, 3, 4, 5]).all()) and sum(sizes.values()) == len(score)
    ties_kept = True
    for tail, top in (("top10", True), ("bottom10", False)):
        g, c = tail_group(score, 0.10, top)
        ties_kept = ties_kept and bool(g[score == c].all()) and int(g.sum()) >= int(round(0.10 * len(score)))
        sizes.update({f"{tail}_n": int(g.sum()), f"{tail}_cutoff": round(c, 4),
                      f"{tail}_n_tied_at_cutoff": int((score == c).sum())})
    return {"same_score_same_quintile": bool(same), "all_covered": covered, "cutoff_ties_kept": ties_kept}, sizes


def compare(main, alt):
    """Ranking stability of an alternative score against the main score, with ties kept together."""
    rho = float(spearmanr(main, alt).statistic)          # average ranks for ties
    change = np.abs(alt - main)
    q_main, q_alt = quintile_groups(main), quintile_groups(alt)
    r = {"spearman_rho": round(rho, 4), "mean_abs_change": round(float(change.mean()), 3),
         "max_abs_change": round(float(change.max()), 3),
         "quintile_changed_share": round(float((q_main != q_alt).mean()), 4)}
    for tail, top in (("top10", True), ("bottom10", False)):
        g_main, c_main = tail_group(main, 0.10, top)
        g_alt, c_alt = tail_group(alt, 0.10, top)
        both = int((g_main & g_alt).sum())
        r.update({f"{tail}_n_main": int(g_main.sum()), f"{tail}_n_alt": int(g_alt.sum()), f"{tail}_n_both": both,
                  f"{tail}_main_retention_share": round(both / int(g_main.sum()), 4),
                  f"{tail}_cutoff_main": round(c_main, 4), f"{tail}_cutoff_alt": round(c_alt, 4),
                  f"{tail}_n_tied_at_cutoff_main": int((main == c_main).sum()),
                  f"{tail}_n_tied_at_cutoff_alt": int((alt == c_alt).sum())})
    return r


def count_within(buffers, fac, key, n):
    """Number of distinct facilities intersecting each building's buffer (Steps 5.1 / 5.2 rule)."""
    pairs = gpd.sjoin(buffers, fac[[key, "geometry"]], predicate="intersects")[["bidx", key]].drop_duplicates()
    return pairs.groupby("bidx").size().reindex(range(n), fill_value=0).astype("int64").rename_axis(None).values


# ---------------- 0. pre-flight: checksums and output names (before any file is created) ----------------
print("0. Pre-flight")
for f in (OUT_GPKG, OUT_MAP, TMP_GPKG, TMP_MAP):
    if os.path.exists(f):
        sys.exit(f"STOP: {f} already exists - not overwriting or deleting it")
for path, expected in EXPECTED_MD5.items():
    check(f"input checksum {os.path.basename(path)} = {expected}", md5(path) == expected)
if failed():
    sys.exit("STOP: input checksum differs from the accepted version - nothing created")

try:
    # ---------------- 1. input validation ----------------
    print("1. Input validation")
    apts = gpd.read_file(APTS_IN, layer="apartments")
    N = len(apts)
    orig_cols = [c for c in apts.columns if c != "geometry"]
    check(f"apartments: {EXPECTED_APTS:,} features", N == EXPECTED_APTS)
    check("apartments: CRS EPSG:4326", apts.crs.to_epsg() == 4326)
    check("apartments: all geometries valid", apts.is_valid.all())
    check("apartments: no missing or empty geometries (validation only; nothing repaired)",
          apts.geometry.notna().all() and not apts.geometry.is_empty.any())
    check("apartments: unique OSM ids", not apts.duplicated(["osm_element", "osm_id"]).any())
    check("apartments: 17 attributes (12 original + 5 indicators)", len(orig_cols) == 17)
    for ind in INDICATORS:
        c = ind["raw"]
        present = c in apts.columns
        type_ok = present and (pd.api.types.is_integer_dtype(apts[c]) if ind["kind"] == "int"
                               else pd.api.types.is_float_dtype(apts[c]))
        x = apts[c].to_numpy(dtype=float) if present else np.array([np.nan])
        check(f"{c}: present, {ind['kind']}, no nulls, finite, non-negative (invalid values stop the run; no imputation)",
              type_ok and apts[c].notna().all() and np.isfinite(x).all() and (x >= 0).all())
    check("new fields not yet present", not any(f in apts.columns for f in S_FIELDS + [SCORE]))
    check("weights: 5 keys matching the 5 normalised fields", list(WEIGHTS) == S_FIELDS)
    check("weights sum to 1 (within 1e-12)", abs(sum(WEIGHTS.values()) - 1) < 1e-12)
    check("weights: all equal (provisional equal weighting)", len(set(WEIGHTS.values())) == 1)
    check("sensitivity weight scenarios: 6, each summing to 1",
          len(WEIGHT_SCENARIOS) == 6 and all(abs(sum(w.values()) - 1) < 1e-12 for w in WEIGHT_SCENARIOS.values()))
    if failed():
        abort("input validation failed: " + ", ".join(failed()))

    # ---------------- 2. percentile thresholds ----------------
    print(f"2. Percentile thresholds (P{PERCENTILES[0]} / P{PERCENTILES[1]}, numpy method '{PCT_METHOD}')")
    params = {}
    for ind in INDICATORS:
        c = ind["raw"]
        x = apts[c].to_numpy(dtype=float)
        p5, p95 = thresholds(x)
        q5, q95 = apts[c].astype(float).quantile([PERCENTILES[0] / 100, PERCENTILES[1] / 100], interpolation="linear")
        check(f"{c}: P5 < P95", p5 < p95)
        check(f"{c}: numpy and pandas thresholds agree (< 1e-9)", abs(p5 - q5) < 1e-9 and abs(p95 - q95) < 1e-9)
        n_low, n_high = int((x <= p5).sum()), int((x >= p95).sum())
        check(f"{c}: buildings <= P5 / >= P95 = {EXPECTED_AT_BOUNDS[c]} (as previewed in the plan)",
              (n_low, n_high) == EXPECTED_AT_BOUNDS[c])
        params[c] = {"p5": p5, "p95": p95, "n_le_p5": n_low, "n_ge_p95": n_high}
        print(f"    {c}: P5 = {p5!r}, P95 = {p95!r} | <= P5: {n_low:,} ({n_low / N:.2%}) | >= P95: {n_high:,} ({n_high / N:.2%})")
    if failed():
        abort("threshold validation failed: " + ", ".join(failed()))

    # ---------------- 3. normalisation ----------------
    print("3. Normalisation (clip, then 0-1; 1 = better)")
    S = {}
    for ind in INDICATORS:
        c, f, better = ind["raw"], ind["s"], ind["better"]
        x = apts[c].to_numpy(dtype=float)
        p5, p95 = params[c]["p5"], params[c]["p95"]
        s = normalise(x, p5, p95, better)
        S[f] = s
        worse, best = (x <= p5, x >= p95) if better == "higher" else (x >= p95, x <= p5)
        middle = ~(worse | best)
        check(f"{f}: float64, no nulls, finite, within [0, 1]",
              s.dtype == np.float64 and np.isfinite(s).all() and (s >= 0).all() and (s <= 1).all())
        check(f"{f}: exactly 0 at/beyond the worse bound, exactly 1 at/beyond the better bound, strictly between otherwise",
              (s[worse] == 0).all() and (s[best] == 1).all() and ((s[middle] > 0) & (s[middle] < 1)).all())
        order = np.argsort(x, kind="stable")
        steps = np.diff(s[order])
        check(f"{f}: direction - {'rises' if better == 'higher' else 'falls'} with the raw value",
              (steps >= 0).all() if better == "higher" else (steps <= 0).all())
        check(f"{f}: equal raw values have equal normalised values",
              pd.DataFrame({"x": x, "s": s}).groupby("x")["s"].nunique().max() == 1)
        rho = float(spearmanr(x, s).statistic)
        check(f"{f}: Spearman(raw, s) {'> 0' if better == 'higher' else '< 0'} (rho = {rho:.4f})",
              rho > 0 if better == "higher" else rho < 0)
        alt = np.interp(x, [p5, p95], [0.0, 1.0] if better == "higher" else [1.0, 0.0])
        check(f"{f}: equals independent numpy.interp calculation (< 1e-12)", np.abs(alt - s).max() < 1e-12)
        params[c].update({"n_s_zero": int((s == 0).sum()), "n_s_one": int((s == 1).sum())})
        print(f"    {f}: mean {s.mean():.4f}, median {np.median(s):.4f} | s = 0: {params[c]['n_s_zero']:,} | "
              f"s = 1: {params[c]['n_s_one']:,}")
    if failed():
        abort("normalisation validation failed: " + ", ".join(failed()))

    # ---------------- 4. final score ----------------
    print("4. Final score: livability_score = 100 * sum(w_i * s_i), equal weights")
    score = weighted_score(S, WEIGHTS)
    check("score: float64, no nulls, finite, within [0, 100]",
          score.dtype == np.float64 and np.isfinite(score).all() and (score >= 0).all() and (score <= 100).all())
    rowwise = np.array([sum(100.0 * WEIGHTS[f] * float(S[f][i]) for f in S_FIELDS) for i in range(N)])
    check("score equals independent row-by-row sum (< 1e-9)", np.abs(rowwise - score).max() < 1e-9)
    check("score equals 100 x mean of the five s values (equal weights, < 1e-9)",
          np.abs(100.0 * np.mean([S[f] for f in S_FIELDS], axis=0) - score).max() < 1e-9)
    summary = {"min": round(float(score.min()), 3), "p5": round(float(np.percentile(score, 5)), 3),
               "median": round(float(np.median(score)), 3), "mean": round(float(score.mean()), 3),
               "p95": round(float(np.percentile(score, 95)), 3), "max": round(float(score.max()), 3)}
    print("  summary:", summary)
    band = np.minimum(np.floor(score / 10), 9).astype(int)
    histogram = {f"{10 * b}-{'<' if b < 9 else ''}{10 * b + 10}": int((band == b).sum()) for b in range(10)}
    print("  histogram (10-point bands):", histogram)
    check("histogram covers all buildings", sum(histogram.values()) == N)
    gc_main, groups_main = group_checks(score)
    print("  tie-aware groups (main score):", groups_main)
    check("quintile groups: identical scores are never assigned to different quintiles", gc_main["same_score_same_quintile"])
    check("quintile groups: every building is in exactly one of the five groups", gc_main["all_covered"])
    check("top / bottom 10 %: every building tied at the cutoff is retained", gc_main["cutoff_ties_kept"])
    check("actual group sizes recorded (quintile sizes sum to all buildings)",
          sum(groups_main[f"q{g}"] for g in range(1, 6)) == N)
    check("top / bottom 10 %: group size, cutoff score and number tied at the cutoff recorded (at least 1 tied each)",
          all(groups_main[f"{t}_n_tied_at_cutoff"] >= 1 and groups_main[f"{t}_n"] >= groups_main[f"{t}_n_tied_at_cutoff"]
              for t in ("top10", "bottom10")))

    # ---------------- 5. plausibility (reported for review, not pass/fail) ----------------
    print("5. Plausibility (reported only)")
    corr = spearmanr(np.column_stack([S[f] for f in S_FIELDS])).statistic
    corr_df = pd.DataFrame(corr, index=S_FIELDS, columns=S_FIELDS).round(3)
    print("  Spearman correlation between normalised indicators:")
    print(corr_df.to_string())
    apts33 = apts.to_crs(CRS)
    pts = gpd.GeoDataFrame({"bidx": range(N)}, geometry=apts33.representative_point().values, crs=CRS)
    centre33 = gpd.GeoSeries([Point(CENTRE_LONLAT)], crs=4326).to_crs(CRS).iloc[0]
    dist_km = pts.distance(centre33).values / 1000
    rho_centre = float(spearmanr(score, dist_km).statistic)
    bands = pd.cut(dist_km, CENTRE_BANDS_KM, right=False,
                   labels=[f"{a}-<{b} km" if np.isfinite(b) else f">={a} km" for a, b in zip(CENTRE_BANDS_KM[:-1], CENTRE_BANDS_KM[1:])])
    by_band = pd.DataFrame({"band": bands, "score": score}).groupby("band", observed=False)["score"].agg(["count", "mean", "median"]).round(2)
    print(f"  Spearman(score, distance to Alexanderplatz) = {rho_centre:.4f} (expected negative)")
    print(by_band.to_string())

    # ---------------- 6. sensitivity (reported only; the stored score is unchanged) ----------------
    print("6. Sensitivity (reported only)")
    sens_rows = []
    for name, w in WEIGHT_SCENARIOS.items():
        alt_score = weighted_score(S, w)
        check(f"{name}: tie-aware groups valid (same score same quintile, all covered, cutoff ties kept)",
              all(group_checks(alt_score)[0].values()))
        r = compare(score, alt_score)
        sens_rows.append({"scenario": name, "weights": str({k: round(v, 4) for k, v in w.items()}), **r})
        print(f"  {name}: {r}")

    # 500 m: recount the two count indicators in memory with the accepted rules (radius changed only)
    parks_all = gpd.read_file(AMEN, layer="parks")
    parks = parks_all[parks_all["keep"] & parks_all.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    check(f"500 m sensitivity: {EXPECTED_PARKS_COUNTED:,} retained park polygons (Step 5.1 rule)", len(parks) == EXPECTED_PARKS_COUNTED)
    parks33 = parks.to_crs(CRS)
    parks33["key"] = parks33["osm_element"] + "/" + parks33["osm_id"].astype(str)
    food_all = gpd.read_file(AMEN, layer="restaurants_cafes")
    food = food_all[food_all["keep"] & food_all["food_type"].isin(["restaurant", "cafe"])].copy()
    check(f"500 m sensitivity: {EXPECTED_FOOD:,} restaurants and cafes (Step 5.2 rule)", len(food) == EXPECTED_FOOD)
    food33 = food.to_crs(CRS)
    food_pts = gpd.GeoDataFrame({"key": (food33["osm_element"] + "/" + food33["osm_id"].astype(str)).values},
                                geometry=food33.geometry.where(food33.geom_type == "Point", food33.representative_point()).values,
                                crs=CRS)
    counts = {}
    for radius in (RADIUS_MAIN, RADIUS_ALT):
        buffers = gpd.GeoDataFrame({"bidx": pts["bidx"]}, geometry=pts.buffer(radius, resolution=QUAD_SEGS), crs=CRS)
        counts[radius] = {"parks": count_within(buffers, parks33, "key", N), "food": count_within(buffers, food_pts, "key", N)}
    check("800 m recount reproduces the accepted parks_800m exactly (counting rule verified)",
          np.array_equal(counts[RADIUS_MAIN]["parks"], apts["parks_800m"].values))
    check("800 m recount reproduces the accepted restaurants_cafes_800m exactly (counting rule verified)",
          np.array_equal(counts[RADIUS_MAIN]["food"], apts["restaurants_cafes_800m"].values))
    check("500 m counts never exceed 800 m counts",
          (counts[RADIUS_ALT]["parks"] <= apts["parks_800m"].values).all()
          and (counts[RADIUS_ALT]["food"] <= apts["restaurants_cafes_800m"].values).all())
    S_500 = dict(S)
    params_500 = {}
    for name, field, arr in (("parks_500m", "s_parks", counts[RADIUS_ALT]["parks"]),
                             ("restaurants_cafes_500m", "s_restaurants_cafes", counts[RADIUS_ALT]["food"])):
        x = arr.astype(float)
        p5, p95 = thresholds(x)
        check(f"{name}: P5 < P95 (own thresholds)", p5 < p95)
        if p5 >= p95:
            abort(f"{name}: P5 = P95, cannot scale")
        S_500[field] = normalise(x, p5, p95, "higher")
        params_500[name] = {"p5": p5, "p95": p95, "min": int(arr.min()), "median": float(np.median(arr)),
                            "mean": round(float(arr.mean()), 3), "max": int(arr.max())}
        print(f"    {name}: {params_500[name]}")
    score_500 = weighted_score(S_500, WEIGHTS)
    check("counts_500m_instead_of_800m: tie-aware groups valid (same score same quintile, all covered, cutoff ties kept)",
          all(group_checks(score_500)[0].values()))
    r500 = compare(score, score_500)
    sens_rows.append({"scenario": "counts_500m_instead_of_800m", "weights": str(WEIGHTS), **r500})
    print(f"  counts_500m_instead_of_800m: {r500}")
    sens = pd.DataFrame(sens_rows)
    check("sensitivity: 7 scenarios, all measures finite",
          len(sens) == 7 and np.isfinite(sens.drop(columns=["scenario", "weights"]).to_numpy(dtype=float)).all())

    # ---------------- 7. manual spot checks ----------------
    print("7. Manual spot checks (raw -> clipped -> s -> score, by hand from the stored thresholds)")
    picks = {}
    for label, (el, oid) in SPOT_IDS.items():
        idx = apts.index[(apts["osm_element"] == el) & (apts["osm_id"] == oid)]
        check(f"spot-check building {el}/{oid} found exactly once", len(idx) == 1)
        if len(idx) == 1:
            picks[label] = int(idx[0])
    extreme_ties = {}
    for label, extreme in (("highest score", score.max()), ("lowest score", score.min())):
        tied = np.flatnonzero(score == extreme)          # every building sharing the extreme score
        picks[label] = int(min(tied, key=lambda i: (int(apts.at[i, "osm_id"]), apts.at[i, "osm_element"])))
        extreme_ties[label] = len(tied)
        print(f"  {label} {float(extreme):.4f}: {len(tied):,} building(s) tied; representative = smallest numeric OSM id")
    spot_rows = []
    for label, i in picks.items():
        row = {"check": label, "osm_element": apts.at[i, "osm_element"], "osm_id": int(apts.at[i, "osm_id"])}
        total = 0.0
        for ind in INDICATORS:
            c, f = ind["raw"], ind["s"]
            raw = float(apts.at[i, c])
            p5, p95 = params[c]["p5"], params[c]["p95"]
            clipped = min(max(raw, p5), p95)
            s_hand = (clipped - p5) / (p95 - p5) if ind["better"] == "higher" else (p95 - clipped) / (p95 - p5)
            total += 100.0 * WEIGHTS[f] * s_hand
            row.update({c: raw, f"{c}_clipped": clipped, f: s_hand})
        ok = all(abs(row[ind["s"]] - S[ind["s"]][i]) < 1e-12 for ind in INDICATORS) and abs(total - score[i]) < 1e-9
        row.update({SCORE: total, "match": ok, "n_tied_at_extreme": extreme_ties.get(label)})
        check(f"spot check '{label}' ({row['osm_element']}/{row['osm_id']}): by hand {total:.4f} = calculated {score[i]:.4f}", ok)
        spot_rows.append(row)
    spot = pd.DataFrame(spot_rows)
    print(spot[["check", "osm_element", "osm_id"] + [i["raw"] for i in INDICATORS] + S_FIELDS + [SCORE]].round(4).to_string(index=False))

    if failed():
        abort("calculation validation failed: " + ", ".join(failed()))

    # ---------------- 8. write TEMPORARY outputs ----------------
    print("8. Writing temporary outputs")
    out = apts.copy()
    for f in S_FIELDS:
        out[f] = S[f]
    out[SCORE] = score
    params_df = pd.DataFrame([{"raw_field": i["raw"], "normalised_field": i["s"], "better": i["better"],
                               "p5": params[i["raw"]]["p5"], "p95": params[i["raw"]]["p95"],
                               "percentile_method": f"numpy.percentile method='{PCT_METHOD}' (Hyndman-Fan type 7), all buildings",
                               "n_le_p5": params[i["raw"]]["n_le_p5"], "n_ge_p95": params[i["raw"]]["n_ge_p95"],
                               "n_s_zero": params[i["raw"]]["n_s_zero"], "n_s_one": params[i["raw"]]["n_s_one"],
                               "weight": WEIGHTS[i["s"]]} for i in INDICATORS])
    meta = {
        "step": "6 normalisation and livability score", "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/livability_berlin/livability_score.py",
        "input_apartments": "outputs/livability_berlin/berlin_apartments_parks_restaurants_pt_school_supermarket.gpkg (layer apartments, accepted Step 5.5)",
        "input_apartments_md5": EXPECTED_MD5[APTS_IN],
        "input_amenities": "data/livability_berlin/berlin_amenities_v2.gpkg (parks, restaurants_cafes; 500 m sensitivity only)",
        "input_amenities_md5": EXPECTED_MD5[AMEN],
        "clipping": f"x_c = min(max(x, P{PERCENTILES[0]}), P{PERCENTILES[1]}); percentiles over all {N} buildings, "
                    f"numpy method '{PCT_METHOD}' (Hyndman-Fan type 7)",
        "normalisation": "higher is better: (x_c - P5) / (P95 - P5); lower is better: (P95 - x_c) / (P95 - P5); 1 = better",
        "score_formula": "livability_score = 100 * sum(w_i * s_i), sum(w_i) = 1",
        "weights": str(WEIGHTS), "weights_note": "equal weights, provisional",
        "missing_values": "none present; null, infinite or negative values stop the run (no imputation)",
        "zeros_and_ties": "zero counts score 0, zero distances score 1; equal raw values give equal normalised values; "
                          "clipping creates ties at 0 and 1; no tie-breaking",
        "score_summary": str(summary), "score_histogram": str(histogram),
        "s_spearman_matrix": corr_df.to_json(),
        "plausibility_spearman_score_vs_centre_distance": round(rho_centre, 4),
        "plausibility_score_by_centre_band": by_band.to_json(),
        "sensitivity_note": "reported only; stored score uses equal weights and the 800 m counts",
        "sensitivity_tie_handling": "Spearman rho with average ranks; quintile groups from score thresholds P20/P40/P60/P80 "
                                    "(numpy linear), identical scores always in the same group, sizes may differ from 20 %; "
                                    "top / bottom 10 % = every building at or beyond the score of the 8,544th building, "
                                    "including all ties at the cutoff; n_tied_at_cutoff = buildings whose score equals the "
                                    "cutoff score; main_retention_share = buildings in both groups / "
                                    "main-score group size; no ordering by row position",
        "tie_aware_groups_main": str(groups_main),
        "extreme_score_ties": str(extreme_ties) + "; representative building = smallest numeric OSM id",
        "sensitivity_500m_thresholds": str(params_500),
        "sensitivity_500m_rule": "parks: retained polygons intersecting a 500 m buffer (Step 5.1 rule); restaurants/cafes: one point "
                                 "per feature inside a 500 m buffer (Step 5.2 rule); 256-sided buffer, EPSG:25833; 800 m recount "
                                 "verified identical to the accepted indicators; 500 m counts not stored",
        "validation_checks_note": "layer validation_checks holds every check up to and including output validation; only the final "
                                  "check (validation_checks re-read) is in the run log",
        "python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "geopandas": gpd.__version__,
        "shapely": shapely.__version__, "pyproj": pyproj.__version__, "pyogrio": pyogrio.__version__,
        "gdal": pyogrio.__gdal_version_string__, "scipy": scipy.__version__, "folium": folium.__version__,
    }
    meta_df = pd.DataFrame({"key": list(meta), "value": [str(v) for v in meta.values()]})

    created_tmp.append(TMP_GPKG)
    out.to_file(TMP_GPKG, layer="apartments", driver="GPKG")
    pyogrio.write_dataframe(params_df, TMP_GPKG, layer="normalisation_parameters", driver="GPKG")
    pyogrio.write_dataframe(sens, TMP_GPKG, layer="score_sensitivity", driver="GPKG")
    pyogrio.write_dataframe(spot, TMP_GPKG, layer="spotchecks_score", driver="GPKG")
    pyogrio.write_dataframe(meta_df, TMP_GPKG, layer="processing_metadata", driver="GPKG")

    tiles = xyz.OpenStreetMap.Mapnik
    m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution, prefer_canvas=True)
    pts_ll = pts.to_crs(4326)
    for row, (label, i) in zip(spot_rows, picks.items()):
        tip = (f"<b>{label}</b><br>{row['osm_element']}/{row['osm_id']}<br>" +
               "<br>".join(f"{ind['raw']}: {row[ind['raw']]:.1f} &rarr; {ind['s']}: {row[ind['s']]:.3f}" for ind in INDICATORS) +
               f"<br><b>{SCORE}: {row[SCORE]:.2f}</b>")
        fg = folium.FeatureGroup(name=f"{label}: {row[SCORE]:.1f}")
        folium.GeoJson(apts.iloc[[i]][["osm_id", "geometry"]], style_function=lambda f: {"color": "#d62728", "weight": 3},
                       tooltip=folium.Tooltip(tip)).add_to(fg)
        p = pts_ll.geometry[i]
        folium.CircleMarker([p.y, p.x], radius=6, color="#d62728", fill=True, tooltip=folium.Tooltip(tip)).add_to(fg)
        fg.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    minx, miny, maxx, maxy = pts_ll.geometry.iloc[list(picks.values())].total_bounds
    m.fit_bounds([[miny, minx], [maxy, maxx]], padding=(30, 30))
    created_tmp.append(TMP_MAP)
    m.save(TMP_MAP)

    # ---------------- 9. validate the temporary outputs ----------------
    print("9. Validating temporary outputs")
    back = gpd.read_file(TMP_GPKG, layer="apartments")
    check("output: feature count", len(back) == N)
    check("output: CRS EPSG:4326", back.crs.to_epsg() == 4326)
    check("output: geometries identical to Step 5.5 input", back.geometry.geom_equals_exact(apts.geometry, tolerance=0).all())
    check("output: all 17 existing attributes identical (incl. the 5 raw indicators)",
          back[orig_cols].astype(str).equals(apts[orig_cols].astype(str)))
    check("output: columns = 17 existing + 5 normalised + score", list(back.columns) == orig_cols + S_FIELDS + [SCORE, "geometry"])
    check("output: normalised fields and score identical to calculated, float64",
          all(np.array_equal(back[f].values, S[f]) and back[f].dtype == np.float64 for f in S_FIELDS)
          and np.array_equal(back[SCORE].values, score) and back[SCORE].dtype == np.float64)
    pb = pyogrio.read_dataframe(TMP_GPKG, layer="normalisation_parameters")
    check("output: thresholds recalculated from the written raw columns equal the stored parameters",
          len(pb) == 5 and all(thresholds(back[r.raw_field].to_numpy(dtype=float)) == (r.p5, r.p95) for r in pb.itertuples()))
    wb = dict(zip(pb["normalised_field"], pb["weight"]))
    check("output: score recalculated from the stored s fields and weights equals the stored score (< 1e-9)",
          np.abs(weighted_score({f: back[f].values for f in S_FIELDS}, wb) - back[SCORE].values).max() < 1e-9)
    check("output: score_sensitivity re-read (7 scenarios)", len(pyogrio.read_dataframe(TMP_GPKG, layer="score_sensitivity")) == 7)
    check("output: spotchecks_score re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="spotchecks_score")) == len(spot))
    check("output: metadata re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="processing_metadata")) == len(meta_df))
    html = open(TMP_MAP, encoding="utf-8").read()
    check("map: written with Mapnik tiles and all spot-check layers",
          "tile.openstreetmap.org" in html and all(f"{r['check']}: {r[SCORE]:.1f}" in html for r in spot_rows))
    for path, expected in EXPECTED_MD5.items():
        check(f"input unchanged after run: {os.path.basename(path)}", md5(path) == expected)
    check("output layers present (before validation_checks is written)", {l[0] for l in pyogrio.list_layers(TMP_GPKG)} ==
          {"apartments", "normalisation_parameters", "score_sensitivity", "spotchecks_score", "processing_metadata"})

    if failed():
        abort("output validation failed: " + ", ".join(failed()))

    # record every check so far (all PASS at this point), then verify the record itself (run log only)
    checks_df = pd.DataFrame({"check": list(checks), "result": ["PASS" if v else "FAIL" for v in checks.values()]})
    pyogrio.write_dataframe(checks_df, TMP_GPKG, layer="validation_checks", driver="GPKG")
    vc = pyogrio.read_dataframe(TMP_GPKG, layer="validation_checks")
    check(f"validation_checks re-read: {len(checks_df)} rows, all PASS",
          vc["check"].tolist() == checks_df["check"].tolist() and (vc["result"] == "PASS").all())

    if failed():
        abort("output validation failed: " + ", ".join(failed()))

    # ---------------- 10. release final outputs (all-or-nothing) ----------------
    for f in (OUT_GPKG, OUT_MAP):
        if os.path.exists(f):
            abort(f"{f} appeared during the run")        # never touch a file this run did not create
    released = []                                         # final files created by this run
    try:
        for tmp, final in ((TMP_GPKG, OUT_GPKG), (TMP_MAP, OUT_MAP)):
            os.replace(tmp, final)
            released.append(final)
    except Exception as exc:
        for f in released:                                # roll back: remove only finals created by this run
            if os.path.exists(f):
                os.remove(f)
                print(f"  rolled back {f}")
        abort(f"release failed ({type(exc).__name__}: {exc})")   # abort() also removes remaining temporary files
    created_tmp.clear()
    print("10. Final outputs:")
    print("  ", OUT_GPKG)
    print("  ", OUT_MAP)
    print(f"  checks: {len(checks)} ({len(checks_df)} recorded in validation_checks)")
    print("RESULT: ALL CHECKS PASSED")

except SystemExit:
    raise
except Exception as exc:          # any unexpected error: remove this run's temporary files
    abort(f"unexpected error {type(exc).__name__}: {exc}")
