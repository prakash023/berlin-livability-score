"""Step 5.3 - public_transport_dist_m: straight-line distance (metres, EPSG:25833) from a point inside each Berlin
apartment building to the nearest eligible public transport geometry (use_for_distance = True, Step 4 classification).
No other indicators are calculated.

Inputs (read-only, checksum-verified):
  outputs/livability_berlin/berlin_apartments_parks_restaurants_800m.gpkg (layer apartments, accepted Step 5.2)
  data/livability_berlin/berlin_amenities_v2.gpkg (layers public_transport, study_area_1km)
Outputs (new): outputs/livability_berlin/berlin_apartments_parks_restaurants_pt.gpkg and
  public_transport_dist_spotcheck_map.html. Written to temporary files first; released only after all checks pass.
Run with: conda run -n agentic_gis python scripts/livability_berlin/indicator_public_transport_dist.py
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
from shapely.ops import nearest_points
import pyproj
import pyogrio
import folium
import xyzservices.providers as xyz

# ---------------- parameters ----------------
PROJECT = r"I:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
OUT_DIR = os.path.join(PROJECT, "outputs", "livability_berlin")
APTS_IN = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_800m.gpkg")
AMEN = os.path.join(PROJECT, "data", "livability_berlin", "berlin_amenities_v2.gpkg")
EXPECTED_MD5 = {APTS_IN: "acec19fd25e03c0233919673cf8f7854", AMEN: "3c17478ecff734d55564dd4752dea95f"}

OUT_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_pt.gpkg")
OUT_MAP = os.path.join(OUT_DIR, "public_transport_dist_spotcheck_map.html")
TMP_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_pt__tmp.gpkg")
TMP_MAP = os.path.join(OUT_DIR, "public_transport_dist_spotcheck_map__tmp.html")

INDICATOR = "public_transport_dist_m"
CRS = 25833                 # ETRS89 / UTM zone 33N, metres
TOL = 0.001                 # 1 mm, independent STRtree check of the minimum
EXACT = 1e-6                # metres, agreement between methods for the same pair
EXPECTED_APTS, EXPECTED_PT, EXPECTED_ELIGIBLE = 85442, 16710, 15630
EXPECTED_UBAHN_ENTR, EXPECTED_UBAHN_ENTR_EXCLUDED = 702, 3
EXPECTED_FLAGGED, EXPECTED_IS_PARTNER = 1737, 149
EXPECTED_INELIGIBLE_PARTNER, EXPECTED_INELIGIBLE_ONLY = 10, 8
EXPECTED_DUP_EXCLUDED = 1580
MODE_COLS = ["mode_bus", "mode_tram", "mode_ubahn", "mode_sbahn"]

# Same spot-check buildings as Steps 5.1/5.2 (plus three chosen at run time)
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
    check(f"apartments: {EXPECTED_APTS:,} features", N == EXPECTED_APTS)
    check("apartments: CRS EPSG:4326", apts.crs.to_epsg() == 4326)
    check("apartments: all Polygon/MultiPolygon", apts.geom_type.isin(["Polygon", "MultiPolygon"]).all())
    check("apartments: no empty geometries", not apts.is_empty.any())
    check("apartments: all geometries valid", apts.is_valid.all())
    check("apartments: unique OSM ids", not apts.duplicated(["osm_element", "osm_id"]).any())
    for col in ("parks_800m", "restaurants_cafes_800m"):
        check(f"apartments: {col} present, integer, no nulls", col in apts.columns
              and pd.api.types.is_integer_dtype(apts[col]) and apts[col].notna().all())
    check(f"apartments: {INDICATOR} not yet present", INDICATOR not in apts.columns)

    pt = gpd.read_file(AMEN, layer="public_transport")
    check(f"public_transport: {EXPECTED_PT:,} features", len(pt) == EXPECTED_PT)
    check("public_transport: CRS EPSG:4326", pt.crs.to_epsg() == 4326)
    check("public_transport: no empty geometries", not pt.is_empty.any())
    check("public_transport: all geometries valid", pt.is_valid.all())
    check("public_transport: unique OSM ids", not pt.duplicated(["osm_element", "osm_id"]).any())
    pt["fac_key"] = pt["osm_element"] + "/" + pt["osm_id"].astype(str)

    # main facility set: Step 4 classification, unchanged
    elig = pt[pt["use_for_distance"]].copy()
    check(f"eligible facilities (use_for_distance = True): {EXPECTED_ELIGIBLE:,}", len(elig) == EXPECTED_ELIGIBLE)
    check("eligible: all keep = True", elig["keep"].all())
    check("eligible: pt_role only platform/stop/station (no entrances)", elig["pt_role"].isin(["platform", "stop", "station"]).all())
    check("eligible: at least one explicit mode (bus/tram/U-Bahn/S-Bahn)", elig[MODE_COLS].any(axis=1).all())
    elig_keys = set(elig["fac_key"])

    # U-Bahn entrances: separate sensitivity only, never in the main calculation
    ubahn_entr_all = pt[(pt["pt_role"] == "entrance") & (pt["entrance_type"] == "ubahn_entrance")]
    ubahn_entr = ubahn_entr_all[ubahn_entr_all["keep"]].copy()
    check(f"U-Bahn entrances with keep = True: {EXPECTED_UBAHN_ENTR}", len(ubahn_entr) == EXPECTED_UBAHN_ENTR)
    check(f"U-Bahn entrances with keep = False (under construction, not used): {EXPECTED_UBAHN_ENTR_EXCLUDED}",
          (~ubahn_entr_all["keep"]).sum() == EXPECTED_UBAHN_ENTR_EXCLUDED)
    check("U-Bahn entrances are not among the eligible facilities", not ubahn_entr["fac_key"].isin(elig_keys).any())

    # duplicate candidates among eligible features: partner keys built for flagged rows only
    is_flagged = elig["dup_status"].isin(["strong_candidate", "possible"])
    check("eligible unflagged features have no partner fields",
          elig.loc[~is_flagged, ["dup_of_element", "dup_of_id"]].isna().all().all())
    flagged = elig[is_flagged].copy()
    check(f"eligible flagged candidates: {EXPECTED_FLAGGED:,}", len(flagged) == EXPECTED_FLAGGED)
    check("flagged candidates have partner element and id",
          flagged["dup_of_element"].notna().all() and flagged["dup_of_id"].notna().all())
    check("partner ids are whole numbers", (flagged["dup_of_id"] == flagged["dup_of_id"].round()).all())
    if failed():
        abort("input validation failed: " + ", ".join(failed()))
    flagged["partner_key"] = flagged["dup_of_element"] + "/" + flagged["dup_of_id"].astype("int64").astype(str)
    check("every partner exists in the layer (element + id)", flagged["partner_key"].isin(set(pt["fac_key"])).all())

    # duplicate sensitivity rule: exclude a flagged feature only if (i) no flagged candidate names it as partner
    # and (ii) its own partner is eligible (and therefore stays)
    partners = set(flagged["partner_key"])
    flagged["is_partner"] = flagged["fac_key"].isin(partners)
    flagged["partner_eligible"] = flagged["partner_key"].isin(elig_keys)
    check(f"flagged features that are another candidate's partner (kept): {EXPECTED_IS_PARTNER}",
          flagged["is_partner"].sum() == EXPECTED_IS_PARTNER)
    check(f"candidates whose partner is not eligible (kept): {EXPECTED_INELIGIBLE_PARTNER}",
          (~flagged["partner_eligible"]).sum() == EXPECTED_INELIGIBLE_PARTNER)
    check(f"of these, not already kept as a partner: {EXPECTED_INELIGIBLE_ONLY}",
          (~flagged["partner_eligible"] & ~flagged["is_partner"]).sum() == EXPECTED_INELIGIBLE_ONLY)
    dup_excl = flagged[~flagged["is_partner"] & flagged["partner_eligible"]]
    dup_excl_keys = set(dup_excl["fac_key"])
    check(f"duplicate sensitivity excludes exactly {EXPECTED_DUP_EXCLUDED:,} features", len(dup_excl) == EXPECTED_DUP_EXCLUDED)
    check("no excluded feature is any candidate's partner", not dup_excl["fac_key"].isin(partners).any())
    check("every excluded feature's partner is eligible and kept",
          dup_excl["partner_key"].isin(elig_keys - dup_excl_keys).all())

    study = gpd.read_file(AMEN, layer="study_area_1km")
    check("study_area_1km: one polygon, EPSG:4326", len(study) == 1 and study.crs.to_epsg() == 4326
          and study.geom_type.isin(["Polygon", "MultiPolygon"]).all())

    if failed():
        abort("input validation failed: " + ", ".join(failed()))

    # ---------------- 2. transform to EPSG:25833, then derive points ----------------
    print("2. CRS transformation and points (EPSG:25833, metres)")
    apts33 = apts.to_crs(CRS)
    pts = gpd.GeoDataFrame({"bidx": range(N)}, geometry=apts33.representative_point().values, crs=CRS)
    # facilities in a fixed order (osm_element, osm_id) so ties are resolved the same way on every run
    elig = elig.sort_values(["osm_element", "osm_id"]).reset_index(drop=True)
    elig33 = elig.to_crs(CRS)
    facg = gpd.GeoDataFrame({"fidx": range(len(elig33)), "fac_key": elig33["fac_key"].values},
                            geometry=elig33.geometry.values, crs=CRS)
    entr33 = ubahn_entr.to_crs(CRS)
    study33 = study.to_crs(CRS).geometry.iloc[0]
    check("building points: CRS EPSG:25833", pts.crs.to_epsg() == CRS)
    check("facilities: CRS EPSG:25833", facg.crs.to_epsg() == CRS)
    check("study area: transformed to EPSG:25833", study.to_crs(CRS).crs.to_epsg() == CRS)
    check("representative point lies inside its building", shapely.within(pts.geometry.values, apts33.geometry.values).all())
    check("all building points inside study_area_1km", shapely.within(pts.geometry.values, study33).all())


    def nearest(points, fac):
        """Nearest facility geometry per building: distance, chosen facility (lowest fidx among ties), tie count."""
        near = gpd.sjoin_nearest(points, fac[["fidx", "geometry"]], distance_col="dist")
        near = near.sort_values(["bidx", "fidx"])
        ties = near.groupby("bidx").size().reindex(range(N)).rename_axis(None)
        first = near.drop_duplicates("bidx").set_index("bidx").reindex(range(N))
        return first["dist"].rename_axis(None), first["fidx"].rename_axis(None), ties


    # ---------------- 3. nearest eligible facility (main calculation, all 15,630 eligible) ----------------
    print("3. Nearest eligible facility")
    dist, nfidx, ties = nearest(pts, facg)
    check("every building has a nearest facility", nfidx.notna().all() and ties.notna().all())
    nfidx = nfidx.astype("int64")
    print(f"  buildings with tied nearest facilities (same distance): {int((ties > 1).sum()):,}")

    # ---------------- 4. independent checks ----------------
    print("4. Independent checks")
    tree = shapely.STRtree(facg.geometry.values)
    d = dist.values
    pos = d >= TOL
    closer = tree.query(pts.geometry.values[pos], predicate="dwithin", distance=d[pos] - TOL)
    check("STRtree: no eligible facility closer than distance - 1 mm (every building)", closer.shape[1] == 0)
    within = tree.query(pts.geometry.values, predicate="dwithin", distance=d + TOL)
    check("STRtree: every building has a facility within distance + 1 mm", len(np.unique(within[0])) == N)
    direct = shapely.distance(pts.geometry.values, facg.geometry.values[nfidx.values])
    check("direct distance to recorded facility = stored distance (< 1e-6 m)", np.abs(direct - d).max() < EXACT)
    edge = shapely.distance(pts.geometry.values, study33.boundary)
    reliable = d <= edge
    check("coverage: nearest distance <= distance to study-area edge (all buildings)", reliable.all())
    print(f"  distance to study-area edge: min {edge.min():.0f} m | nearest distance: max {d.max():.1f} m")

    # ---------------- 5. result validation and distribution ----------------
    print("5. Result validation")
    check("one value per building", len(dist) == N)
    check("no missing values", dist.notna().all())
    check("float dtype", pd.api.types.is_float_dtype(dist))
    check("finite", np.isfinite(d).all())
    check("non-negative", (d >= 0).all())
    summary = {"buildings": N, "min": round(float(d.min()), 2), "median": round(float(np.median(d)), 2),
               "mean": round(float(d.mean()), 2), "max": round(float(d.max()), 2)}
    print("  summary (m):", summary)
    labels = ["0-<100", "100-<200", "200-<300", "300-<500", "500-<800", "800-<1000", ">=1000"]
    bins = pd.cut(dist, [0, 100, 200, 300, 500, 800, 1000, np.inf], right=False, labels=labels)
    distribution = {str(k): int(v) for k, v in bins.value_counts().sort_index().items()}
    print("  distribution:", distribution)

    nf = elig.iloc[nfidx.values].reset_index(drop=True)      # nearest facility attributes, one row per building
    nf_geom = elig33.geom_type.iloc[nfidx.values].reset_index(drop=True)
    pts_ll = pts.to_crs(4326)
    print("  nearest facility pt_class:", nf["pt_class"].value_counts().to_dict())
    print("  nearest facility pt_role:", nf["pt_role"].value_counts().to_dict())
    print("  nearest facility geometry:", nf_geom.value_counts().to_dict())
    n_outside = int((~nf["inside_berlin"]).sum())
    print(f"  buildings whose nearest facility is outside Berlin: {n_outside:,}")
    n_zero, n_lt1 = int((d == 0).sum()), int((d < 1).sum())
    print(f"  distance exactly 0: {n_zero:,} | under 1 m: {n_lt1:,}")
    for i in np.flatnonzero(d < 1)[:10]:
        print(f"    {apts.at[i, 'osm_element']}/{apts.at[i, 'osm_id']}: {d[i]:.3f} m to {nf.at[i, 'fac_key']}"
              f" ({nf.at[i, 'name']}, {nf.at[i, 'pt_class']}, {nf.at[i, 'pt_role']}, {nf_geom[i]})")
    print("  largest distances:")
    for i in dist.nlargest(5).index:
        print(f"    {apts.at[i, 'osm_element']}/{apts.at[i, 'osm_id']} at ({pts_ll.geometry[i].x:.5f}, {pts_ll.geometry[i].y:.5f}):"
              f" {d[i]:.1f} m to {nf.at[i, 'fac_key']} ({nf.at[i, 'name']}, {nf.at[i, 'pt_class']})")

    # ---------------- 6. sensitivity (reported only, not saved as indicator values) ----------------
    print("6. Sensitivity (separate facility sets; the stored indicator uses all 15,630 eligible)")


    def compare(name, d2, direction, extra=None):
        ch = d2.values - d
        ok = (ch >= -EXACT).all() if direction == "longer" else (ch <= EXACT).all()
        check(f"sensitivity {name}: distances only {direction} or unchanged", ok)
        r = {"buildings_changed": int((np.abs(ch) > EXACT).sum()), "mean_change_m": round(float(ch.mean()), 3),
             ("largest_increase_m" if direction == "longer" else "largest_decrease_m"):
                 round(float(ch.max() if direction == "longer" else -ch.min()), 2),
             "min": round(float(d2.min()), 2), "median": round(float(d2.median()), 2),
             "mean": round(float(d2.mean()), 2), "max": round(float(d2.max()), 2)}
        r.update(extra or {})
        print(f"  {name}: {r}")
        return r


    sensitivity = {}
    # (a) duplicates: exclude the 1,580 features selected by the rule; partners always stay
    fac_a = facg[~facg["fac_key"].isin(dup_excl_keys)]
    check("sensitivity (a) facility set = eligible - 1,580", len(fac_a) == EXPECTED_ELIGIBLE - EXPECTED_DUP_EXCLUDED)
    sensitivity["a_duplicates_excluded"] = compare("a_duplicates_excluded", nearest(pts, fac_a)[0], "longer",
                                                   {"features_excluded": len(dup_excl_keys)})
    # (b) method check: facility representative point instead of nearest geometry
    fac_b = facg.copy()
    fac_b["geometry"] = facg.geometry.where(facg.geom_type == "Point", facg.representative_point())
    d_b = nearest(pts, fac_b)[0]
    sensitivity["b_facility_representative_point"] = compare("b_facility_representative_point", d_b, "longer")
    # (c) eligible + 702 U-Bahn entrances (keep = True); the 3 under construction are not used
    fac_c = gpd.GeoDataFrame({"fidx": range(len(facg) + len(entr33)),
                              "fac_key": list(facg["fac_key"]) + list(entr33["fac_key"])},
                             geometry=list(facg.geometry) + list(entr33.geometry), crs=CRS)
    check("sensitivity (c) facility set = eligible + 702 U-Bahn entrances",
          len(fac_c) == EXPECTED_ELIGIBLE + EXPECTED_UBAHN_ENTR and fac_c["fac_key"].is_unique)
    d_c, f_c, _ = nearest(pts, fac_c)
    sensitivity["c_with_ubahn_entrances"] = compare("c_with_ubahn_entrances", d_c, "shorter",
                                                    {"features_added": len(entr33),
                                                     "nearest_is_entrance": int((f_c >= len(facg)).sum())})

    # ---------------- 7. manual spot checks ----------------
    print("7. Manual spot checks (brute force: distance to all 15,630 eligible geometries, no spatial index)")
    picks = {}
    for label, (el, oid) in SPOT_IDS.items():
        idx = apts.index[(apts["osm_element"] == el) & (apts["osm_id"] == oid)]
        check(f"spot-check building {el}/{oid} found exactly once", len(idx) == 1)
        if len(idx) == 1:
            picks[label] = int(idx[0])
    picks["largest distance"] = int(dist.idxmax())
    outside = np.flatnonzero(~nf["inside_berlin"].values)
    if len(outside):
        picks["nearest facility outside Berlin"] = int(outside[np.argmin(edge[outside])])
    else:
        picks["closest to study-area edge"] = int(np.argmin(edge))
    non_point = np.flatnonzero((nf_geom != "Point").values)
    print(f"  buildings whose nearest facility is a line/polygon: {len(non_point):,}")
    if len(non_point):
        picks["nearest facility is a line/polygon"] = int(non_point[np.argmax((d_b.values - d)[non_point])])
    else:
        # fallback: no building has a line/polygon as nearest; check the building closest to any line/polygon facility
        print("  no building has a line/polygon as its nearest facility - using the building closest to one instead")
        d_np = nearest(pts, facg[facg.geom_type != "Point"])[0]
        picks["closest to a line/polygon facility"] = int(d_np.idxmin())

    fac_geoms = facg.geometry.values
    spot_rows, spot_geoms = [], {}
    for label, i in picks.items():
        rp = apts33.geometry.iloc[i].representative_point()       # recomputed independently (EPSG:25833)
        all_d = shapely.distance(fac_geoms, rp)                     # every eligible geometry
        mn = float(all_d.min())
        tied = set(facg["fac_key"].values[all_d <= mn + EXACT])
        rec = nf.at[i, "fac_key"]
        ok = abs(mn - d[i]) < EXACT and rec in tied
        check(f"spot check '{label}': manual {mn:.3f} m = calculated {d[i]:.3f} m, nearest {rec}", ok)
        spot_geoms[label] = (i, rp, int(nfidx[i]))
        spot_rows.append({"check": label, "osm_element": apts.at[i, "osm_element"], "osm_id": int(apts.at[i, "osm_id"]),
                          "lon": round(pts_ll.geometry[i].x, 6), "lat": round(pts_ll.geometry[i].y, 6),
                          INDICATOR: round(float(d[i]), 3), "manual_dist_m": round(mn, 3), "match": ok,
                          "nearest_facility": rec, "nearest_name": nf.at[i, "name"], "nearest_pt_class": nf.at[i, "pt_class"],
                          "nearest_pt_role": nf.at[i, "pt_role"], "nearest_geom_type": nf_geom[i],
                          "nearest_inside_berlin": bool(nf.at[i, "inside_berlin"]), "n_tied": len(tied),
                          "dist_to_study_area_edge_m": round(float(edge[i]), 1), "reliable": bool(reliable[i])})
    spot = pd.DataFrame(spot_rows)
    print(spot.to_string(index=False))

    if failed():
        abort("calculation or spot-check validation failed: " + ", ".join(failed()))

    # ---------------- 8. write TEMPORARY outputs ----------------
    print("8. Writing temporary outputs")
    out = apts.copy()
    out[INDICATOR] = d
    nearest_tbl = pd.DataFrame({
        "osm_element": apts["osm_element"].values, "osm_id": apts["osm_id"].values, INDICATOR: d,
        "nearest_element": nf["osm_element"].values, "nearest_id": nf["osm_id"].values, "nearest_name": nf["name"].values,
        "nearest_pt_class": nf["pt_class"].values, "nearest_pt_role": nf["pt_role"].values,
        "nearest_geom_type": nf_geom.values, "nearest_inside_berlin": nf["inside_berlin"].values,
        "n_tied": ties.values.astype("int64"), "dist_to_study_area_edge_m": edge, "reliable": reliable})
    meta = {
        "step": "5.3 public_transport_dist_m", "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/livability_berlin/indicator_public_transport_dist.py",
        "input_apartments": "outputs/livability_berlin/berlin_apartments_parks_restaurants_800m.gpkg (layer apartments, accepted Step 5.2)",
        "input_apartments_md5": EXPECTED_MD5[APTS_IN],
        "input_facilities": "data/livability_berlin/berlin_amenities_v2.gpkg (layers public_transport, study_area_1km)",
        "input_facilities_md5": EXPECTED_MD5[AMEN],
        "facilities_osm_timestamp": ";".join(sorted(pt["osm_timestamp"].unique())),
        "facilities_retrieved": ";".join(sorted(pt["retrieved"].unique())),
        "facilities_overpass_server": ";".join(sorted(pt["overpass_server"].unique())),
        "analysis_crs": "EPSG:25833 (ETRS89 / UTM zone 33N); apartments, facilities and study area transformed before "
                        "points and distances; all distances in metres",
        "output_crs": "EPSG:4326 (geometry unchanged from Step 5.2 file)",
        "building_point": "shapely representative_point (inside polygon), derived in EPSG:25833",
        "facilities_used": f"use_for_distance = True (Step 4 classification, unchanged): {len(facg)}; no entrances, "
                           "no unclassified features",
        "distance_rule": "straight-line distance to the nearest eligible geometry (node; nearest point on platform line; "
                         "polygon edge, 0 if inside); ties resolved by lowest (osm_element, osm_id)",
        "coverage_rule": "reliable if nearest distance <= distance to study_area_1km edge",
        "coverage_result": f"reliable {int(reliable.sum())} of {N}; min distance to edge {edge.min():.1f} m",
        "duplicate_policy": "all eligible features used; sensitivity (a) excludes flagged features that are no "
                            "candidate's partner and whose partner is eligible: " + str(len(dup_excl_keys)),
        "entrance_policy": f"not in main calculation; sensitivity (c) adds {len(entr33)} U-Bahn entrances (keep = True); "
                           f"{EXPECTED_UBAHN_ENTR_EXCLUDED} under construction not used; 90 generic rail entrances not used",
        "sensitivity": str(sensitivity), "summary": str(summary), "distribution": str(distribution),
        "nearest_outside_berlin": n_outside, "distance_zero": n_zero, "distance_under_1m": n_lt1,
        "validation_checks_note": "layer validation_checks holds every check up to and including output validation "
                                  "(the output layer check is made before validation_checks is written); only the final "
                                  "check (validation_checks re-read) is in the run log",
        "python": platform.python_version(), "numpy": np.__version__, "geopandas": gpd.__version__, "pandas": pd.__version__,
        "shapely": shapely.__version__, "pyproj": pyproj.__version__, "proj": pyproj.proj_version_str,
        "pyogrio": pyogrio.__version__, "gdal": pyogrio.__gdal_version_string__, "folium": folium.__version__,
    }
    meta_df = pd.DataFrame({"key": list(meta), "value": [str(v) for v in meta.values()]})

    created_tmp.append(TMP_GPKG)
    out.to_file(TMP_GPKG, layer="apartments", driver="GPKG")
    pyogrio.write_dataframe(spot, TMP_GPKG, layer="spotchecks_public_transport", driver="GPKG")
    pyogrio.write_dataframe(nearest_tbl, TMP_GPKG, layer="public_transport_nearest", driver="GPKG")
    pyogrio.write_dataframe(meta_df, TMP_GPKG, layer="processing_metadata", driver="GPKG")

    tiles = xyz.OpenStreetMap.Mapnik
    m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution, prefer_canvas=True)
    for label, (i, rp, fi) in spot_geoms.items():
        di = float(d[i])
        fg = folium.FeatureGroup(name=f"{label}: {di:.1f} m")
        circle = rp.buffer(max(di, 0.5), quad_segs=64)              # nothing eligible lies inside this circle
        folium.GeoJson(gpd.GeoSeries([circle], crs=CRS).to_crs(4326),
                       style_function=lambda f: {"color": "#1f77b4", "weight": 2, "fillOpacity": 0.05}).add_to(fg)
        ctx = facg[facg.distance(rp) <= di + 200].copy()           # context: eligible facilities nearby
        ctx["pt_class"] = elig["pt_class"].values[ctx["fidx"].values]
        folium.GeoJson(ctx[["fac_key", "pt_class", "geometry"]].to_crs(4326),
                       marker=folium.CircleMarker(radius=3, weight=0, fill=True, fill_color="#7f7f7f", fill_opacity=0.8),
                       style_function=lambda f: {"color": "#7f7f7f", "weight": 2},
                       tooltip=folium.GeoJsonTooltip(fields=["fac_key", "pt_class"])).add_to(fg)
        fgeom = facg.geometry.iloc[fi]
        near_pt = nearest_points(rp, fgeom)[1]
        nearest_gdf = gpd.GeoDataFrame({"fac_key": [facg["fac_key"].iloc[fi]], "pt_class": [elig["pt_class"].iloc[fi]]},
                                       geometry=[fgeom], crs=CRS).to_crs(4326)
        folium.GeoJson(nearest_gdf, marker=folium.CircleMarker(radius=6, weight=0, fill=True, fill_color="#ff7f0e", fill_opacity=1),
                       style_function=lambda f: {"color": "#ff7f0e", "weight": 5, "fillOpacity": 0.4},
                       tooltip=folium.GeoJsonTooltip(fields=["fac_key", "pt_class"])).add_to(fg)
        line = gpd.GeoSeries([shapely.LineString([rp.coords[0], near_pt.coords[0]])], crs=CRS).to_crs(4326).iloc[0]
        folium.PolyLine([(y, x) for x, y in line.coords], color="#ff7f0e", weight=2, dash_array="5",
                        tooltip=f"{di:.1f} m").add_to(fg)
        folium.GeoJson(apts.iloc[[i]][["osm_id", "geometry"]],
                       style_function=lambda f: {"color": "#d62728", "weight": 2}).add_to(fg)
        p = pts_ll.geometry[i]
        folium.CircleMarker([p.y, p.x], radius=5, color="#d62728", fill=True,
                            tooltip=f"{label} - representative point").add_to(fg)
        fg.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    minx, miny, maxx, maxy = gpd.GeoSeries([v[1].buffer(max(float(d[v[0]]), 50)) for v in spot_geoms.values()],
                                           crs=CRS).to_crs(4326).total_bounds
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    created_tmp.append(TMP_MAP)
    m.save(TMP_MAP)

    # ---------------- 9. validate the temporary outputs ----------------
    print("9. Validating temporary outputs")
    back = gpd.read_file(TMP_GPKG, layer="apartments")
    check("output: feature count", len(back) == N)
    check("output: CRS EPSG:4326", back.crs.to_epsg() == 4326)
    check("output: geometries identical to Step 5.2 input", back.geometry.geom_equals_exact(apts.geometry, tolerance=0).all())
    orig_cols = [c for c in apts.columns if c != "geometry"]
    check("output: all Step 5.2 attributes identical (incl. parks_800m, restaurants_cafes_800m)",
          back[orig_cols].astype(str).equals(apts[orig_cols].astype(str)))
    check(f"output: {INDICATOR} identical to calculated, float, no nulls",
          np.array_equal(back[INDICATOR].values, d) and pd.api.types.is_float_dtype(back[INDICATOR])
          and back[INDICATOR].notna().all())
    nt = pyogrio.read_dataframe(TMP_GPKG, layer="public_transport_nearest")
    check("output: public_transport_nearest re-read (one row per building, same ids and distances)",
          len(nt) == N and (nt["osm_id"].values == apts["osm_id"].values).all() and np.array_equal(nt[INDICATOR].values, d))
    check("output: spot-check table re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="spotchecks_public_transport")) == len(spot))
    check("output: metadata re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="processing_metadata")) == len(meta_df))
    html = open(TMP_MAP, encoding="utf-8").read()
    check("map: written with Mapnik tiles and all spot-check layers",
          "tile.openstreetmap.org" in html and all(f"{lbl}: {float(d[v[0]]):.1f} m" in html for lbl, v in spot_geoms.items()))
    for path, expected in EXPECTED_MD5.items():
        check(f"input unchanged after run: {os.path.basename(path)}", md5(path) == expected)
    check("output layers present (before validation_checks is written)", {l[0] for l in pyogrio.list_layers(TMP_GPKG)} ==
          {"apartments", "spotchecks_public_transport", "public_transport_nearest", "processing_metadata"})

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
