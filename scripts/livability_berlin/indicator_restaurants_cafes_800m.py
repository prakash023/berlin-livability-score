"""Step 5.2 - restaurants_cafes_800m: number of restaurants and cafes (one point per OSM feature) within an 800 m
buffer around a point inside each Berlin apartment building (straight-line distance, EPSG:25833, metres).
No other indicators are calculated.

Inputs (read-only, checksum-verified):
  outputs/livability_berlin/berlin_apartments_parks_800m.gpkg (layer apartments, accepted Step 5.1)
  data/livability_berlin/berlin_amenities_v2.gpkg (layer restaurants_cafes)
Outputs (new): outputs/livability_berlin/berlin_apartments_parks_restaurants_800m.gpkg and
  restaurants_cafes_800m_spotcheck_map.html. Written to temporary files first; released only after all checks pass.
Run with: conda run -n agentic_gis python scripts/livability_berlin/indicator_restaurants_cafes_800m.py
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

import pandas as pd
import geopandas as gpd
import shapely
import pyproj
import pyogrio
import folium
import xyzservices.providers as xyz

# ---------------- parameters ----------------
PROJECT = r"I:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
OUT_DIR = os.path.join(PROJECT, "outputs", "livability_berlin")
APTS_IN = os.path.join(OUT_DIR, "berlin_apartments_parks_800m.gpkg")
AMEN = os.path.join(PROJECT, "data", "livability_berlin", "berlin_amenities_v2.gpkg")
EXPECTED_MD5 = {APTS_IN: "a6d8502d7a7eebca5cf7bc7687cca507", AMEN: "3c17478ecff734d55564dd4752dea95f"}

OUT_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_800m.gpkg")
OUT_MAP = os.path.join(OUT_DIR, "restaurants_cafes_800m_spotcheck_map.html")
TMP_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_restaurants_800m__tmp.gpkg")
TMP_MAP = os.path.join(OUT_DIR, "restaurants_cafes_800m_spotcheck_map__tmp.html")

INDICATOR = "restaurants_cafes_800m"
CRS = 25833          # ETRS89 / UTM zone 33N, metres
BUFFER_M = 800
RESOLUTION = 64      # segments per quarter circle (256-sided buffer polygon), as in Step 5.1
EXPECTED_APTS, EXPECTED_FACILITIES = 85442, 7554
EXPECTED_STRONG, EXPECTED_POSSIBLE = 3, 11

# Same spot-check buildings as Step 5.1 (plus highest-count and zero/lowest-count buildings chosen at run time)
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
    check("apartments: parks_800m present, integer, no nulls", "parks_800m" in apts.columns
          and pd.api.types.is_integer_dtype(apts["parks_800m"]) and apts["parks_800m"].notna().all())
    check(f"apartments: {INDICATOR} not yet present", INDICATOR not in apts.columns)

    fac_all = gpd.read_file(AMEN, layer="restaurants_cafes")
    check(f"restaurants_cafes: {EXPECTED_FACILITIES:,} features", len(fac_all) == EXPECTED_FACILITIES)
    check("restaurants_cafes: CRS EPSG:4326", fac_all.crs.to_epsg() == 4326)
    check("restaurants_cafes: no empty geometries", not fac_all.is_empty.any())
    check("restaurants_cafes: all geometries valid", fac_all.is_valid.all())
    check("restaurants_cafes: unique OSM ids", not fac_all.duplicated(["osm_element", "osm_id"]).any())
    check("restaurants_cafes: food_type only restaurant/cafe", fac_all["food_type"].isin(["restaurant", "cafe"]).all())
    check("restaurants_cafes: all keep=True", fac_all["keep"].all())

    fac = fac_all[fac_all["keep"] & fac_all["food_type"].isin(["restaurant", "cafe"])].copy()
    fac["fac_key"] = fac["osm_element"] + "/" + fac["osm_id"].astype(str)
    check(f"facilities used: {EXPECTED_FACILITIES:,}", len(fac) == EXPECTED_FACILITIES)

    # Partner keys are built only for flagged candidates; unflagged rows have empty partner fields
    is_flagged = fac["dup_status"].isin(["strong_candidate", "possible"])
    check("unflagged facilities have no partner fields", fac.loc[~is_flagged, ["dup_of_element", "dup_of_id"]].isna().all().all())
    flagged = fac[is_flagged].copy()
    check("flagged candidates have partner element and id",
          flagged["dup_of_element"].notna().all() and flagged["dup_of_id"].notna().all())
    check("partner ids are whole numbers", (flagged["dup_of_id"] == flagged["dup_of_id"].round()).all())
    if failed():
        abort("input validation failed: " + ", ".join(failed()))
    flagged["partner_key"] = flagged["dup_of_element"] + "/" + flagged["dup_of_id"].astype("int64").astype(str)

    strong = flagged[flagged["dup_status"] == "strong_candidate"]
    possible = flagged[flagged["dup_status"] == "possible"]
    check(f"exactly {EXPECTED_STRONG} strong candidates", len(strong) == EXPECTED_STRONG)
    check(f"exactly {EXPECTED_POSSIBLE} possible duplicates", len(possible) == EXPECTED_POSSIBLE)
    all_keys, flagged_keys = set(fac["fac_key"]), set(flagged["fac_key"])
    check("every flagged candidate's partner exists (element + id)", flagged["partner_key"].isin(all_keys).all())
    check("no partner is itself a flagged candidate", not flagged["partner_key"].isin(flagged_keys).any())

    if failed():
        abort("input validation failed: " + ", ".join(failed()))

    # ---------------- 2. transform to EPSG:25833, then derive points and buffers ----------------
    print("2. CRS transformation, points and buffers (EPSG:25833, metres)")
    apts33 = apts.to_crs(CRS)
    fac33 = fac.to_crs(CRS)
    pts = gpd.GeoDataFrame({"bidx": range(N)}, geometry=apts33.representative_point().values, crs=CRS)
    is_node = (fac33.geom_type == "Point").values
    fgeom = fac33.geometry.where(fac33.geom_type == "Point", fac33.representative_point())
    fpts = gpd.GeoDataFrame({"fac_key": fac33["fac_key"].values, "food_type": fac33["food_type"].values,
                             "dup_status": fac33["dup_status"].values}, geometry=fgeom.values, crs=CRS)
    check("building points: CRS EPSG:25833", pts.crs.to_epsg() == CRS)
    check("facility points: CRS EPSG:25833", fpts.crs.to_epsg() == CRS)
    check("representative point lies inside its building", shapely.within(pts.geometry.values, apts33.geometry.values).all())
    check(f"facility points: {EXPECTED_FACILITIES:,}, one per feature, all Point",
          len(fpts) == EXPECTED_FACILITIES and fpts["fac_key"].is_unique and (fpts.geom_type == "Point").all())
    check("facility point inside its polygon (polygon features)",
          shapely.within(fpts.geometry.values[~is_node], fac33.geometry.values[~is_node]).all())
    check("facility point equals the node (node features)",
          shapely.equals_exact(fpts.geometry.values[is_node], fac33.geometry.values[is_node], tolerance=0).all())
    print(f"  facility points from nodes: {int(is_node.sum()):,} | from polygons: {int((~is_node).sum()):,}")
    buffers = gpd.GeoDataFrame({"bidx": pts["bidx"]}, geometry=pts.buffer(BUFFER_M, resolution=RESOLUTION), crs=CRS)
    check("buffers: CRS EPSG:25833", buffers.crs.to_epsg() == CRS)


    def count_pairs(p):
        """Count facilities per building. Row labels are left unnamed (avoids the Step 5.1 'bidx' name clash)."""
        return p.groupby("bidx").size().reindex(range(N), fill_value=0).astype("int64").rename_axis(None)


    # ---------------- 3. count facility points inside each buffer ----------------
    print("3. Counting")
    pairs = gpd.sjoin(buffers, fpts[["fac_key", "geometry"]], predicate="intersects")[["bidx", "fac_key"]]
    n_pairs = len(pairs)
    pairs = pairs.drop_duplicates()
    check("each facility counted at most once per building", len(pairs) == n_pairs)
    counts = count_pairs(pairs)

    # ---------------- 4. cross-checks ----------------
    print("4. Cross-checks")
    exact = gpd.sjoin(pts, fpts[["fac_key", "geometry"]], predicate="dwithin", distance=BUFFER_M)
    exact_counts = count_pairs(exact[["bidx", "fac_key"]])
    diff = counts - exact_counts
    check("buffer count never exceeds exact 800 m distance count", (diff <= 0).all())
    print(f"  buildings where buffer and exact counts differ: {int((diff != 0).sum())} (facilities within 0.06 m of the 800 m line)")
    rest_keys = set(fpts.loc[fpts["food_type"] == "restaurant", "fac_key"])
    c_rest = count_pairs(pairs[pairs["fac_key"].isin(rest_keys)])
    c_cafe = count_pairs(pairs[~pairs["fac_key"].isin(rest_keys)])
    check("restaurant count + cafe count = combined count (every building)", (c_rest + c_cafe == counts).all())
    print(f"  mean per building - restaurants {c_rest.mean():.2f} | cafes {c_cafe.mean():.2f} | combined {counts.mean():.2f}")

    # ---------------- 5. result validation and distribution ----------------
    print("5. Result validation")
    check("one value per building", len(counts) == N)
    check("no missing values", counts.notna().all())
    check("integer dtype", pd.api.types.is_integer_dtype(counts))
    check("non-negative", (counts >= 0).all())
    summary = {"buildings": N, "zero": int((counts == 0).sum()), "min": int(counts.min()), "median": float(counts.median()),
               "mean": round(float(counts.mean()), 2), "max": int(counts.max())}
    print("  summary:", summary)
    labels = ["0", "1-5", "6-10", "11-25", "26-50", "51-100", "101-200", "201-400", "401-800", ">800"]
    bins = pd.cut(counts, [-1, 0, 5, 10, 25, 50, 100, 200, 400, 800, 10**6], labels=labels)
    distribution = bins.value_counts().sort_index().to_dict()
    print("  distribution:", distribution)

    pts_ll = pts.to_crs(4326)
    print("  highest counts:")
    for i in counts.nlargest(5).index:
        print(f"    {apts.at[i, 'osm_element']}/{apts.at[i, 'osm_id']} at ({pts_ll.geometry[i].x:.5f}, {pts_ll.geometry[i].y:.5f}):"
              f" {counts[i]} (restaurants {c_rest[i]}, cafes {c_cafe[i]}; restaurant share {c_rest[i] / counts[i]:.0%})")
    zero = counts[counts == 0].index
    if len(zero):
        near = gpd.sjoin_nearest(pts.loc[zero], fpts[["fac_key", "geometry"]], distance_col="d")
        near = near[~near.index.duplicated()]
        print(f"  zero-count buildings: {len(zero):,} ({len(zero) / N:.2%}) | nearest facility: min {near['d'].min():.0f} m,"
              f" median {near['d'].median():.0f} m, max {near['d'].max():.0f} m")
        check("zero-count buildings have no facility within exact 800 m distance", (exact_counts.loc[counts == 0] == 0).all())
        print("  zero-count examples:", [(int(apts.at[i, "osm_id"]), round(pts_ll.geometry[i].x, 5), round(pts_ll.geometry[i].y, 5))
                                         for i in list(zero[:5])])
    else:
        print("  zero-count buildings: 0")

    # ---------------- 6. sensitivity (reported only, not saved as indicator values) ----------------
    print("6. Sensitivity")
    scenarios = {"a_exclude_strong_candidates": set(strong["fac_key"]),
                 "b_exclude_strong_and_possible": set(strong["fac_key"]) | set(possible["fac_key"])}
    check("scenario (a) excludes exactly 3 features", len(scenarios["a_exclude_strong_candidates"]) == EXPECTED_STRONG)
    check("scenario (b) excludes exactly 14 features",
          len(scenarios["b_exclude_strong_and_possible"]) == EXPECTED_STRONG + EXPECTED_POSSIBLE)
    check("no partner feature is excluded in any scenario",
          not any(flagged["partner_key"].isin(excl).any() for excl in scenarios.values()))
    sensitivity = {}
    for name, excl in scenarios.items():
        c2 = count_pairs(pairs[~pairs["fac_key"].isin(excl)])
        ch = c2 - counts
        sensitivity[name] = {"features_excluded": len(excl), "excluded_ids": sorted(excl),
                             "buildings_changed": int((ch != 0).sum()), "mean_change": round(float(ch.mean()), 4),
                             "largest_decrease": int(-ch.min()), "min": int(c2.min()), "median": float(c2.median()),
                             "mean": round(float(c2.mean()), 2), "max": int(c2.max())}
        print(f"  {name}: {sensitivity[name]}")
    poly_geom = gpd.GeoDataFrame({"fac_key": fac33["fac_key"].values}, geometry=fac33.geometry.values, crs=CRS)
    c3 = count_pairs(gpd.sjoin(buffers, poly_geom, predicate="intersects")[["bidx", "fac_key"]].drop_duplicates())
    ch3 = c3 - counts
    check("polygon-intersection count >= point count (method check)", (ch3 >= 0).all())
    sensitivity["c_polygon_intersection"] = {"features_excluded": 0, "buildings_changed": int((ch3 != 0).sum()),
                                             "mean_change": round(float(ch3.mean()), 4), "largest_increase": int(ch3.max()),
                                             "min": int(c3.min()), "median": float(c3.median()), "mean": round(float(c3.mean()), 2),
                                             "max": int(c3.max())}
    print(f"  c_polygon_intersection: {sensitivity['c_polygon_intersection']}")

    # duplicate candidate review table
    fp = fpts.set_index("fac_key").geometry
    bld_of = pairs.groupby("fac_key")["bidx"].apply(set).to_dict()
    names = fac.set_index("fac_key")["name"]
    dup_rows = []
    for _, r in flagged.iterrows():
        a, b = r["fac_key"], r["partner_key"]
        ba, bb = bld_of.get(a, set()), bld_of.get(b, set())
        dup_rows.append({"feature": a, "feature_name": r["name"], "food_type": r["food_type"], "dup_status": r["dup_status"],
                         "dup_rule": r["dup_rule"], "partner": b, "partner_name": names.get(b),
                         "point_distance_m": round(float(fp[a].distance(fp[b])), 1),
                         "buildings_counting_feature": len(ba), "buildings_counting_both": len(ba & bb)})
    dup_review = pd.DataFrame(dup_rows)
    print(dup_review[["feature", "feature_name", "dup_status", "partner", "point_distance_m", "buildings_counting_both"]].to_string(index=False))

    # ---------------- 7. manual spot checks ----------------
    print("7. Manual spot checks (brute force, no spatial index)")
    picks = {}
    for label, (el, oid) in SPOT_IDS.items():
        idx = apts.index[(apts["osm_element"] == el) & (apts["osm_id"] == oid)]
        check(f"spot-check building {el}/{oid} found exactly once", len(idx) == 1)
        if len(idx) == 1:
            picks[label] = int(idx[0])
    picks["highest count"] = int(counts.idxmax())
    picks["zero count" if len(zero) else "lowest count"] = int(zero[0]) if len(zero) else int(counts.idxmin())

    spot_rows, spot_geoms = [], {}
    fac_list = list(zip(fpts["fac_key"], fpts.geometry, fpts["food_type"], fpts["dup_status"]))
    for label, i in picks.items():
        rp = apts33.geometry.iloc[i].representative_point()        # recomputed independently (EPSG:25833)
        buf = rp.buffer(BUFFER_M, quad_segs=RESOLUTION)             # shapely Point.buffer uses quad_segs
        hits = [(k, g.distance(rp), t, d) for k, g, t, d in fac_list if g.intersects(buf)]
        manual = {h[0] for h in hits}
        calculated = set(pairs.loc[pairs["bidx"] == i, "fac_key"])
        ok = len(manual) == int(counts[i]) and manual == calculated
        check(f"spot check '{label}': manual {len(manual)} = calculated {int(counts[i])}, same facilities", ok)
        spot_geoms[label] = (i, rp, buf, sorted(manual))
        spot_rows.append({"check": label, "osm_element": apts.at[i, "osm_element"], "osm_id": int(apts.at[i, "osm_id"]),
                          "lon": round(pts_ll.geometry[i].x, 6), "lat": round(pts_ll.geometry[i].y, 6),
                          INDICATOR: int(counts[i]), "manual_count": len(manual), "match": ok,
                          "restaurants": sum(h[2] == "restaurant" for h in hits), "cafes": sum(h[2] == "cafe" for h in hits),
                          "dup_candidates_counted": sum(h[3] != "none" for h in hits),
                          "facilities": "; ".join(f"{k} ({dd:.0f} m)" for k, dd, *_ in sorted(hits, key=lambda h: h[1]))})
    spot = pd.DataFrame(spot_rows)
    print(spot.drop(columns="facilities").to_string(index=False))

    if failed():
        abort("calculation or spot-check validation failed: " + ", ".join(failed()))

    # ---------------- 8. write TEMPORARY outputs ----------------
    print("8. Writing temporary outputs")
    out = apts.copy()
    out[INDICATOR] = counts.values
    meta = {
        "step": "5.2 restaurants_cafes_800m", "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/livability_berlin/indicator_restaurants_cafes_800m.py",
        "input_apartments": "outputs/livability_berlin/berlin_apartments_parks_800m.gpkg (layer apartments, accepted Step 5.1)",
        "input_apartments_md5": EXPECTED_MD5[APTS_IN],
        "input_facilities": "data/livability_berlin/berlin_amenities_v2.gpkg (layer restaurants_cafes)",
        "input_facilities_md5": EXPECTED_MD5[AMEN],
        "facilities_osm_timestamp": ";".join(sorted(fac["osm_timestamp"].unique())),
        "facilities_retrieved": ";".join(sorted(fac["retrieved"].unique())),
        "facilities_overpass_server": ";".join(sorted(fac["overpass_server"].unique())),
        "analysis_crs": "EPSG:25833 (ETRS89 / UTM zone 33N); apartments and facilities transformed before points, buffers "
                        "and counting; all distances in metres",
        "output_crs": "EPSG:4326 (geometry unchanged from Step 5.1 file)",
        "building_point": "shapely representative_point (inside polygon), derived in EPSG:25833",
        "facility_point": "node as-is; polygon -> representative_point (inside polygon), derived in EPSG:25833",
        "buffer_m": BUFFER_M, "buffer_resolution": RESOLUTION,
        "facilities_counted": f"keep=True and food_type in (restaurant, cafe): {len(fac)}",
        "counting_rule": "facility point intersects 800 m buffer; each OSM feature once per building",
        "duplicate_policy": f"{len(strong)} strong candidates and {len(possible)} possible duplicates counted; "
                            "sensitivity excludes only the flagged features, never their partners",
        "sensitivity": str(sensitivity), "summary": str(summary), "distribution": str(distribution),
        "python": platform.python_version(), "geopandas": gpd.__version__, "pandas": pd.__version__,
        "shapely": shapely.__version__, "pyproj": pyproj.__version__, "proj": pyproj.proj_version_str,
        "pyogrio": pyogrio.__version__, "gdal": pyogrio.__gdal_version_string__, "folium": folium.__version__,
    }
    meta_df = pd.DataFrame({"key": list(meta), "value": [str(v) for v in meta.values()]})

    created_tmp.append(TMP_GPKG)
    out.to_file(TMP_GPKG, layer="apartments", driver="GPKG")
    pyogrio.write_dataframe(spot, TMP_GPKG, layer="spotchecks_restaurants_cafes_800m", driver="GPKG")
    pyogrio.write_dataframe(dup_review, TMP_GPKG, layer="duplicate_candidates_review", driver="GPKG")
    pyogrio.write_dataframe(meta_df, TMP_GPKG, layer="processing_metadata", driver="GPKG")

    tiles = xyz.OpenStreetMap.Mapnik
    m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution, prefer_canvas=True)
    for label, (i, rp, buf, keys) in spot_geoms.items():
        fg = folium.FeatureGroup(name=f"{label}: {int(counts[i])} restaurants/cafes")
        folium.GeoJson(gpd.GeoSeries([buf], crs=CRS).to_crs(4326),
                       style_function=lambda f: {"color": "#1f77b4", "weight": 2, "fillOpacity": 0.05}).add_to(fg)
        sel = fpts[fpts["fac_key"].isin(keys)].to_crs(4326)
        for k, t, g in zip(sel["fac_key"], sel["food_type"], sel.geometry):
            folium.CircleMarker([g.y, g.x], radius=3, weight=0, fill=True, fill_opacity=0.8,
                                fill_color="#ff7f0e" if t == "restaurant" else "#8c564b", tooltip=f"{k} ({t})").add_to(fg)
        folium.GeoJson(apts.iloc[[i]][["osm_id", "geometry"]],
                       style_function=lambda f: {"color": "#d62728", "weight": 2}).add_to(fg)
        p = gpd.GeoSeries([rp], crs=CRS).to_crs(4326).iloc[0]
        folium.CircleMarker([p.y, p.x], radius=5, color="#d62728", fill=True,
                            tooltip=f"{label} - representative point").add_to(fg)
        fg.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    minx, miny, maxx, maxy = gpd.GeoSeries([v[2] for v in spot_geoms.values()], crs=CRS).to_crs(4326).total_bounds
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    created_tmp.append(TMP_MAP)
    m.save(TMP_MAP)

    # ---------------- 9. validate the temporary outputs ----------------
    print("9. Validating temporary outputs")
    check("output layers present", {l[0] for l in pyogrio.list_layers(TMP_GPKG)} ==
          {"apartments", "spotchecks_restaurants_cafes_800m", "duplicate_candidates_review", "processing_metadata"})
    back = gpd.read_file(TMP_GPKG, layer="apartments")
    check("output: feature count", len(back) == N)
    check("output: CRS EPSG:4326", back.crs.to_epsg() == 4326)
    check("output: geometries identical to Step 5.1 input", back.geometry.geom_equals_exact(apts.geometry, tolerance=0).all())
    orig_cols = [c for c in apts.columns if c != "geometry"]
    check("output: all Step 5.1 attributes identical (incl. parks_800m)",
          back[orig_cols].astype(str).equals(apts[orig_cols].astype(str)))
    check(f"output: {INDICATOR} identical to calculated, integer, no nulls",
          (back[INDICATOR].values == counts.values).all() and pd.api.types.is_integer_dtype(back[INDICATOR])
          and back[INDICATOR].notna().all())
    check("output: spot-check table re-read",
          len(pyogrio.read_dataframe(TMP_GPKG, layer="spotchecks_restaurants_cafes_800m")) == len(spot))
    check("output: duplicate review re-read (14 rows)",
          len(pyogrio.read_dataframe(TMP_GPKG, layer="duplicate_candidates_review")) == EXPECTED_STRONG + EXPECTED_POSSIBLE)
    check("output: metadata re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="processing_metadata")) == len(meta_df))
    html = open(TMP_MAP, encoding="utf-8").read()
    check("map: written with Mapnik tiles and all spot-check layers",
          "tile.openstreetmap.org" in html and all(lbl in html for lbl in spot_geoms))
    for path, expected in EXPECTED_MD5.items():
        check(f"input unchanged after run: {os.path.basename(path)}", md5(path) == expected)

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
    print("RESULT: ALL CHECKS PASSED")

except SystemExit:
    raise
except Exception as exc:          # any unexpected error: remove this run's temporary files
    abort(f"unexpected error {type(exc).__name__}: {exc}")
