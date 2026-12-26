"""Step 5.4 - school_dist_m: straight-line distance (metres, EPSG:25833) from a point inside each Berlin apartment
building to the nearest school geometry (all amenity=school features, keep = True). No other indicators are calculated.

Inputs (read-only, checksum-verified):
  outputs/livability_berlin/berlin_apartments_parks_restaurants_pt.gpkg (layer apartments, accepted Step 5.3)
  data/livability_berlin/berlin_amenities_v2.gpkg (layers schools, study_area_3km)
Outputs (new): outputs/livability_berlin/berlin_apartments_parks_restaurants_pt_school.gpkg and
  school_dist_spotcheck_map.html. Written to temporary files first; released only after all checks pass.
Run with: conda run -n agentic_gis python scripts/livability_berlin/indicator_school_dist.py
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
APTS_IN = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_pt.gpkg")
AMEN = os.path.join(PROJECT, "data", "livability_berlin", "berlin_amenities_v2.gpkg")
EXPECTED_MD5 = {APTS_IN: "8a1b660da4ff1fc92bf6a7b598af0bbe", AMEN: "3c17478ecff734d55564dd4752dea95f"}

OUT_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_pt_school.gpkg")
OUT_MAP = os.path.join(OUT_DIR, "school_dist_spotcheck_map.html")
TMP_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_pt_school__tmp.gpkg")
TMP_MAP = os.path.join(OUT_DIR, "school_dist_spotcheck_map__tmp.html")

INDICATOR = "school_dist_m"
CRS = 25833                 # ETRS89 / UTM zone 33N, metres
TOL = 0.001                 # 1 mm, independent STRtree check of the minimum
EXACT = 1e-6                # metres, agreement between methods for the same pair
EXPECTED_APTS, EXPECTED_SCHOOLS = 85442, 1233
EXPECTED_SRC_1KM, EXPECTED_SRC_3KM = 1126, 107
EXPECTED_STRONG, EXPECTED_POSSIBLE = 3, 10
EXPECTED_IS_PARTNER, EXPECTED_INELIGIBLE_PARTNER = 0, 0
EXPECTED_DUP_EXCLUDED = 13
EXPECTED_NA_TEXT = 107      # literal '<NA>' text in exclude_reason (3 km extension rows); documented, not changed
NAME_PATTERN = r"Volkshochschule|Yoga|Kosmetik|Akademie|AKADEMIE|Jugendkunstschule"   # case-sensitive, fixed
EXPECTED_NAME_MATCH = 13
EARLIER_INDICATORS = {"parks_800m": "int", "restaurants_cafes_800m": "int", "public_transport_dist_m": "float"}

# Same spot-check buildings as Steps 5.1-5.3 (plus three chosen at run time)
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
    for col, kind in EARLIER_INDICATORS.items():
        type_ok = (pd.api.types.is_integer_dtype if kind == "int" else pd.api.types.is_float_dtype)(apts[col]) \
            if col in apts.columns else False
        check(f"apartments: {col} present, {kind}, no nulls", type_ok and apts[col].notna().all())
    check(f"apartments: {INDICATOR} not yet present", INDICATOR not in apts.columns)

    sch = gpd.read_file(AMEN, layer="schools")
    check(f"schools: {EXPECTED_SCHOOLS:,} features", len(sch) == EXPECTED_SCHOOLS)
    check("schools: CRS EPSG:4326", sch.crs.to_epsg() == 4326)
    check("schools: no empty geometries", not sch.is_empty.any())
    check("schools: all geometries valid", sch.is_valid.all())
    check("schools: unique OSM ids", not sch.duplicated(["osm_element", "osm_id"]).any())
    check("schools: all amenity = school", (sch["amenity"] == "school").all())
    check("schools: all keep = True", sch["keep"].all())
    check("schools: all in_3km_download = True", sch["in_3km_download"].all())
    check(f"schools: source 1km = {EXPECTED_SRC_1KM}, 3km_extension = {EXPECTED_SRC_3KM}",
          (sch["source_download"] == "1km").sum() == EXPECTED_SRC_1KM
          and (sch["source_download"] == "3km_extension").sum() == EXPECTED_SRC_3KM)
    # documented data quirk (not changed): literal '<NA>' text in exclude_reason for the 3 km extension rows
    na_text = sch["exclude_reason"] == "<NA>"
    check(f"schools: literal '<NA>' in exclude_reason only in the {EXPECTED_NA_TEXT} 3 km extension rows (no effect: keep = True)",
          na_text.sum() == EXPECTED_NA_TEXT and (sch.loc[na_text, "source_download"] == "3km_extension").all()
          and sch.loc[~na_text, "exclude_reason"].isna().all())
    sch["fac_key"] = sch["osm_element"] + "/" + sch["osm_id"].astype(str)
    elig = sch[sch["keep"]].copy()                     # main facility set: all 1,233 schools
    elig_keys = set(elig["fac_key"])

    # duplicate candidates: partner keys built for flagged rows only
    is_flagged = elig["dup_status"].isin(["strong_candidate", "possible"])
    check("unflagged schools have no partner fields",
          elig.loc[~is_flagged, ["dup_of_element", "dup_of_id"]].isna().all().all())
    flagged = elig[is_flagged].copy()
    check(f"flagged candidates: {EXPECTED_STRONG} strong, {EXPECTED_POSSIBLE} possible",
          (flagged["dup_status"] == "strong_candidate").sum() == EXPECTED_STRONG
          and (flagged["dup_status"] == "possible").sum() == EXPECTED_POSSIBLE)
    check("flagged candidates have partner element and id",
          flagged["dup_of_element"].notna().all() and flagged["dup_of_id"].notna().all())
    check("partner ids are whole numbers", (flagged["dup_of_id"] == flagged["dup_of_id"].round()).all())
    if failed():
        abort("input validation failed: " + ", ".join(failed()))
    flagged["partner_key"] = flagged["dup_of_element"] + "/" + flagged["dup_of_id"].astype("int64").astype(str)
    check("every partner exists in the layer (element + id)", flagged["partner_key"].isin(set(sch["fac_key"])).all())

    # duplicate sensitivity rule (as Step 5.3): exclude a flagged feature only if (i) no flagged candidate names it
    # as partner and (ii) its own partner is eligible (and therefore stays)
    partners = set(flagged["partner_key"])
    flagged["is_partner"] = flagged["fac_key"].isin(partners)
    flagged["partner_eligible"] = flagged["partner_key"].isin(elig_keys)
    check(f"flagged features that are another candidate's partner: {EXPECTED_IS_PARTNER}",
          flagged["is_partner"].sum() == EXPECTED_IS_PARTNER)
    check(f"candidates whose partner is not eligible: {EXPECTED_INELIGIBLE_PARTNER}",
          (~flagged["partner_eligible"]).sum() == EXPECTED_INELIGIBLE_PARTNER)
    dup_excl = flagged[~flagged["is_partner"] & flagged["partner_eligible"]]
    dup_excl_keys = set(dup_excl["fac_key"])
    check(f"duplicate sensitivity excludes exactly {EXPECTED_DUP_EXCLUDED} features", len(dup_excl) == EXPECTED_DUP_EXCLUDED)
    check("no excluded feature is any candidate's partner", not dup_excl["fac_key"].isin(partners).any())
    check("every excluded feature's partner is eligible and kept",
          dup_excl["partner_key"].isin(elig_keys - dup_excl_keys).all())

    # name-pattern set for sensitivity (c): reported only, never excluded from the main calculation
    name_match = elig[elig["name"].fillna("").str.contains(NAME_PATTERN, regex=True)]
    name_keys = set(name_match["fac_key"])
    check(f"name-pattern set (sensitivity c): exactly {EXPECTED_NAME_MATCH} features", len(name_keys) == EXPECTED_NAME_MATCH)

    study = gpd.read_file(AMEN, layer="study_area_3km")
    check("study_area_3km: one polygon, EPSG:4326", len(study) == 1 and study.crs.to_epsg() == 4326
          and study.geom_type.isin(["Polygon", "MultiPolygon"]).all())

    if failed():
        abort("input validation failed: " + ", ".join(failed()))

    # ---------------- 2. transform to EPSG:25833, then derive points ----------------
    print("2. CRS transformation and points (EPSG:25833, metres)")
    apts33 = apts.to_crs(CRS)
    pts = gpd.GeoDataFrame({"bidx": range(N)}, geometry=apts33.representative_point().values, crs=CRS)
    # schools in a fixed order (osm_element, osm_id) so ties are resolved the same way on every run
    elig = elig.sort_values(["osm_element", "osm_id"]).reset_index(drop=True)
    elig33 = elig.to_crs(CRS)
    facg = gpd.GeoDataFrame({"fidx": range(len(elig33)), "fac_key": elig33["fac_key"].values},
                            geometry=elig33.geometry.values, crs=CRS)
    study33 = study.to_crs(CRS).geometry.iloc[0]
    check("building points: CRS EPSG:25833", pts.crs.to_epsg() == CRS)
    check("schools: CRS EPSG:25833", facg.crs.to_epsg() == CRS)
    check("study area: transformed to EPSG:25833", study.to_crs(CRS).crs.to_epsg() == CRS)
    check("representative point lies inside its building", shapely.within(pts.geometry.values, apts33.geometry.values).all())
    check("all building points inside study_area_3km", shapely.within(pts.geometry.values, study33).all())


    def nearest(points, fac):
        """Nearest school geometry per building: distance, chosen school (lowest fidx among ties), tie count."""
        near = gpd.sjoin_nearest(points, fac[["fidx", "geometry"]], distance_col="dist")
        near = near.sort_values(["bidx", "fidx"])
        ties = near.groupby("bidx").size().reindex(range(N)).rename_axis(None)
        first = near.drop_duplicates("bidx").set_index("bidx").reindex(range(N))
        return first["dist"].rename_axis(None), first["fidx"].rename_axis(None), ties


    # ---------------- 3. nearest school (main calculation, all 1,233 schools) ----------------
    print("3. Nearest school")
    dist, nfidx, ties = nearest(pts, facg)
    check("every building has a nearest school", nfidx.notna().all() and ties.notna().all())
    nfidx = nfidx.astype("int64")
    print(f"  buildings with tied nearest schools (same distance): {int((ties > 1).sum()):,}")

    # ---------------- 4. independent checks ----------------
    print("4. Independent checks")
    tree = shapely.STRtree(facg.geometry.values)
    d = dist.values
    pos = d >= TOL
    closer = tree.query(pts.geometry.values[pos], predicate="dwithin", distance=d[pos] - TOL)
    check("STRtree: no school closer than distance - 1 mm (every building)", closer.shape[1] == 0)
    within = tree.query(pts.geometry.values, predicate="dwithin", distance=d + TOL)
    check("STRtree: every building has a school within distance + 1 mm", len(np.unique(within[0])) == N)
    direct = shapely.distance(pts.geometry.values, facg.geometry.values[nfidx.values])
    check("direct distance to recorded school = stored distance (< 1e-6 m)", np.abs(direct - d).max() < EXACT)
    edge = shapely.distance(pts.geometry.values, study33.boundary)
    reliable = d <= edge
    check("coverage: nearest distance <= distance to study_area_3km edge (all buildings)", reliable.all())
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
    labels = ["0-<250", "250-<500", "500-<750", "750-<1000", "1000-<1500", "1500-<2000", ">=2000"]
    bins = pd.cut(dist, [0, 250, 500, 750, 1000, 1500, 2000, np.inf], right=False, labels=labels)
    distribution = {str(k): int(v) for k, v in bins.value_counts().sort_index().items()}
    print("  distribution:", distribution)

    nf = elig.iloc[nfidx.values].reset_index(drop=True)      # nearest school attributes, one row per building
    nf_geom = elig33.geom_type.iloc[nfidx.values].reset_index(drop=True)
    pts_ll = pts.to_crs(4326)
    print("  nearest school geometry:", nf_geom.value_counts().to_dict())
    n_outside = int((~nf["inside_berlin"]).sum())
    n_ext = int((nf["source_download"] == "3km_extension").sum())
    print(f"  buildings whose nearest school is outside Berlin: {n_outside:,} (from the 3 km extension: {n_ext:,})")
    n_zero = int((d == 0).sum())
    print(f"  distance exactly 0 (point inside school grounds): {n_zero:,}")
    for i in np.flatnonzero(d == 0)[:10]:
        print(f"    {apts.at[i, 'osm_element']}/{apts.at[i, 'osm_id']} inside {nf.at[i, 'fac_key']} ({nf.at[i, 'name']}, {nf_geom[i]})")
    print("  largest distances:")
    for i in dist.nlargest(5).index:
        print(f"    {apts.at[i, 'osm_element']}/{apts.at[i, 'osm_id']} at ({pts_ll.geometry[i].x:.5f}, {pts_ll.geometry[i].y:.5f}):"
              f" {d[i]:.1f} m to {nf.at[i, 'fac_key']} ({nf.at[i, 'name']})")

    # ---------------- 6. sensitivity (reported only, not saved as indicator values) ----------------
    print("6. Sensitivity (separate school sets; the stored indicator uses all 1,233 schools)")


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
    # (a) duplicates: exclude the 13 flagged candidates selected by the rule; partners always stay
    fac_a = facg[~facg["fac_key"].isin(dup_excl_keys)]
    check(f"sensitivity (a) school set = {EXPECTED_SCHOOLS} - {EXPECTED_DUP_EXCLUDED}",
          len(fac_a) == EXPECTED_SCHOOLS - EXPECTED_DUP_EXCLUDED)
    sensitivity["a_duplicates_excluded"] = compare("a_duplicates_excluded", nearest(pts, fac_a)[0], "longer",
                                                   {"features_excluded": len(dup_excl_keys)})
    # (b) method check: school representative point instead of nearest geometry
    fac_b = facg.copy()
    fac_b["geometry"] = facg.geometry.where(facg.geom_type == "Point", facg.representative_point())
    d_b = nearest(pts, fac_b)[0]
    sensitivity["b_school_representative_point"] = compare("b_school_representative_point", d_b, "longer")
    # (c) exclude the 13 name-pattern features (probably not general schools)
    fac_c = facg[~facg["fac_key"].isin(name_keys)]
    check(f"sensitivity (c) school set = {EXPECTED_SCHOOLS} - {EXPECTED_NAME_MATCH}",
          len(fac_c) == EXPECTED_SCHOOLS - EXPECTED_NAME_MATCH)
    sensitivity["c_name_pattern_excluded"] = compare("c_name_pattern_excluded", nearest(pts, fac_c)[0], "longer",
                                                     {"features_excluded": len(name_keys),
                                                      "nearest_is_name_match": int(nf["fac_key"].isin(name_keys).sum())})

    # ---------------- 7. manual spot checks ----------------
    print("7. Manual spot checks (brute force: distance to all 1,233 school geometries, no spatial index)")
    picks = {}
    for label, (el, oid) in SPOT_IDS.items():
        idx = apts.index[(apts["osm_element"] == el) & (apts["osm_id"] == oid)]
        check(f"spot-check building {el}/{oid} found exactly once", len(idx) == 1)
        if len(idx) == 1:
            picks[label] = int(idx[0])
    picks["largest distance"] = int(dist.idxmax())
    ext = np.flatnonzero((nf["source_download"] == "3km_extension").values)
    outside = np.flatnonzero(~nf["inside_berlin"].values)
    if len(ext):
        picks["nearest school from 3 km extension"] = int(ext[np.argmin(edge[ext])])
    elif len(outside):
        print("  no building has a nearest school from the 3 km extension - using one whose nearest school is outside Berlin")
        picks["nearest school outside Berlin"] = int(outside[np.argmin(edge[outside])])
    else:
        print("  no building has a nearest school outside Berlin - using the building closest to the 3 km edge")
        picks["closest to study-area edge"] = int(np.argmin(edge))
    point_near = np.flatnonzero((nf_geom == "Point").values)
    print(f"  buildings whose nearest school is a point: {len(point_near):,}")
    if len(point_near):
        picks["nearest school is a point"] = int(point_near[np.argmin(d[point_near])])
    elif n_zero:
        print("  no building has a point as its nearest school - using a building inside school grounds instead")
        picks["inside school grounds (0 m)"] = int(np.flatnonzero(d == 0)[0])
    else:
        print("  no point-nearest or zero-distance building - using the building closest to a school instead")
        picks["closest to a school"] = int(np.argmin(d))

    fac_geoms = facg.geometry.values
    spot_rows, spot_geoms = [], {}
    for label, i in picks.items():
        rp = apts33.geometry.iloc[i].representative_point()       # recomputed independently (EPSG:25833)
        all_d = shapely.distance(fac_geoms, rp)                     # every school geometry
        mn = float(all_d.min())
        tied = set(facg["fac_key"].values[all_d <= mn + EXACT])
        rec = nf.at[i, "fac_key"]
        ok = abs(mn - d[i]) < EXACT and rec in tied
        check(f"spot check '{label}': manual {mn:.3f} m = calculated {d[i]:.3f} m, nearest {rec}", ok)
        spot_geoms[label] = (i, rp, int(nfidx[i]))
        spot_rows.append({"check": label, "osm_element": apts.at[i, "osm_element"], "osm_id": int(apts.at[i, "osm_id"]),
                          "lon": round(pts_ll.geometry[i].x, 6), "lat": round(pts_ll.geometry[i].y, 6),
                          INDICATOR: round(float(d[i]), 3), "manual_dist_m": round(mn, 3), "match": ok,
                          "nearest_school": rec, "nearest_name": nf.at[i, "name"], "nearest_geom_type": nf_geom[i],
                          "nearest_inside_berlin": bool(nf.at[i, "inside_berlin"]),
                          "nearest_source_download": nf.at[i, "source_download"], "n_tied": len(tied),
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
        "nearest_geom_type": nf_geom.values, "nearest_inside_berlin": nf["inside_berlin"].values,
        "nearest_source_download": nf["source_download"].values, "n_tied": ties.values.astype("int64"),
        "dist_to_study_area_edge_m": edge, "reliable": reliable})
    meta = {
        "step": "5.4 school_dist_m", "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/livability_berlin/indicator_school_dist.py",
        "input_apartments": "outputs/livability_berlin/berlin_apartments_parks_restaurants_pt.gpkg (layer apartments, accepted Step 5.3)",
        "input_apartments_md5": EXPECTED_MD5[APTS_IN],
        "input_facilities": "data/livability_berlin/berlin_amenities_v2.gpkg (layers schools, study_area_3km)",
        "input_facilities_md5": EXPECTED_MD5[AMEN],
        "facilities_osm_timestamp": ";".join(sorted(sch["osm_timestamp"].unique())),
        "facilities_retrieved": ";".join(sorted(sch["retrieved"].unique())),
        "facilities_overpass_server": ";".join(sorted(sch["overpass_server"].unique())),
        "facilities_source_download": f"1km: {EXPECTED_SRC_1KM}; 3km_extension: {EXPECTED_SRC_3KM}",
        "analysis_crs": "EPSG:25833 (ETRS89 / UTM zone 33N); apartments, schools and study area transformed before "
                        "points and distances; all distances in metres",
        "output_crs": "EPSG:4326 (geometry unchanged from Step 5.3 file)",
        "building_point": "shapely representative_point (inside polygon), derived in EPSG:25833",
        "facilities_used": f"all amenity=school with keep = True: {len(facg)}; school types not separated "
                           "(school_de and isced_level too sparse)",
        "distance_rule": "straight-line distance to the nearest school geometry (school grounds edge, 0 if inside; "
                         "node for points); ties resolved by lowest (osm_element, osm_id)",
        "coverage_rule": "reliable if nearest distance <= distance to study_area_3km edge",
        "coverage_result": f"reliable {int(reliable.sum())} of {N}; min distance to edge {edge.min():.1f} m",
        "duplicate_policy": "all schools used; sensitivity (a) excludes flagged features that are no candidate's "
                            "partner and whose partner is eligible: " + str(len(dup_excl_keys)),
        "name_pattern_sensitivity": f"sensitivity (c) excludes {len(name_keys)} features whose name matches "
                                    f"'{NAME_PATTERN}': " + ", ".join(sorted(name_keys)),
        "data_note_exclude_reason": f"exclude_reason holds the literal text '<NA>' in the {EXPECTED_NA_TEXT} 3 km "
                                    "extension rows (empty in the 1 km rows); no effect because keep = True for all "
                                    "schools; source dataset not changed",
        "sensitivity": str(sensitivity), "summary": str(summary), "distribution": str(distribution),
        "nearest_outside_berlin": n_outside, "nearest_from_3km_extension": n_ext, "distance_zero": n_zero,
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
    pyogrio.write_dataframe(spot, TMP_GPKG, layer="spotchecks_school", driver="GPKG")
    pyogrio.write_dataframe(nearest_tbl, TMP_GPKG, layer="school_nearest", driver="GPKG")
    pyogrio.write_dataframe(meta_df, TMP_GPKG, layer="processing_metadata", driver="GPKG")

    tiles = xyz.OpenStreetMap.Mapnik
    m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution, prefer_canvas=True)
    for label, (i, rp, fi) in spot_geoms.items():
        di = float(d[i])
        fg = folium.FeatureGroup(name=f"{label}: {di:.1f} m")
        circle = rp.buffer(max(di, 0.5), quad_segs=64)              # no school lies inside this circle
        folium.GeoJson(gpd.GeoSeries([circle], crs=CRS).to_crs(4326),
                       style_function=lambda f: {"color": "#1f77b4", "weight": 2, "fillOpacity": 0.05}).add_to(fg)
        ctx = facg[facg.distance(rp) <= di + 300].copy()           # context: schools nearby
        ctx["name"] = elig["name"].fillna("").values[ctx["fidx"].values]
        folium.GeoJson(ctx[["fac_key", "name", "geometry"]].to_crs(4326),
                       marker=folium.CircleMarker(radius=3, weight=0, fill=True, fill_color="#7f7f7f", fill_opacity=0.8),
                       style_function=lambda f: {"color": "#7f7f7f", "weight": 2, "fillOpacity": 0.1},
                       tooltip=folium.GeoJsonTooltip(fields=["fac_key", "name"])).add_to(fg)
        fgeom = facg.geometry.iloc[fi]
        near_pt = nearest_points(rp, fgeom)[1]
        nearest_gdf = gpd.GeoDataFrame({"fac_key": [facg["fac_key"].iloc[fi]], "name": [str(elig["name"].iloc[fi])]},
                                       geometry=[fgeom], crs=CRS).to_crs(4326)
        folium.GeoJson(nearest_gdf, marker=folium.CircleMarker(radius=6, weight=0, fill=True, fill_color="#ff7f0e", fill_opacity=1),
                       style_function=lambda f: {"color": "#ff7f0e", "weight": 4, "fillOpacity": 0.3},
                       tooltip=folium.GeoJsonTooltip(fields=["fac_key", "name"])).add_to(fg)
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
    check("output: geometries identical to Step 5.3 input", back.geometry.geom_equals_exact(apts.geometry, tolerance=0).all())
    orig_cols = [c for c in apts.columns if c != "geometry"]
    check("output: all Step 5.3 attributes identical (incl. parks_800m, restaurants_cafes_800m, public_transport_dist_m)",
          back[orig_cols].astype(str).equals(apts[orig_cols].astype(str)))
    check(f"output: {INDICATOR} identical to calculated, float, no nulls",
          np.array_equal(back[INDICATOR].values, d) and pd.api.types.is_float_dtype(back[INDICATOR])
          and back[INDICATOR].notna().all())
    nt = pyogrio.read_dataframe(TMP_GPKG, layer="school_nearest")
    check("output: school_nearest re-read (one row per building, same ids and distances)",
          len(nt) == N and (nt["osm_id"].values == apts["osm_id"].values).all() and np.array_equal(nt[INDICATOR].values, d))
    check("output: spot-check table re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="spotchecks_school")) == len(spot))
    check("output: metadata re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="processing_metadata")) == len(meta_df))
    html = open(TMP_MAP, encoding="utf-8").read()
    check("map: written with Mapnik tiles and all spot-check layers",
          "tile.openstreetmap.org" in html and all(f"{lbl}: {float(d[v[0]]):.1f} m" in html for lbl, v in spot_geoms.items()))
    for path, expected in EXPECTED_MD5.items():
        check(f"input unchanged after run: {os.path.basename(path)}", md5(path) == expected)
    check("output layers present (before validation_checks is written)", {l[0] for l in pyogrio.list_layers(TMP_GPKG)} ==
          {"apartments", "spotchecks_school", "school_nearest", "processing_metadata"})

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
