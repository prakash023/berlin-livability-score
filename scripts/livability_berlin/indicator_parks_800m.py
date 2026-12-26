"""Step 5.1 - parks_800m: number of parks whose polygon intersects an 800 m buffer around a point
inside each Berlin apartment building (straight-line distance, EPSG:25833). No other indicators are calculated.

Inputs (read-only, checksum-verified): berlin_apartments_v2.gpkg (apartments), berlin_amenities_v2.gpkg (parks).
Outputs (new): outputs/livability_berlin/berlin_apartments_parks_800m.gpkg and parks_800m_spotcheck_map.html.
Outputs are written to temporary files first and renamed to their final names only after all checks pass.
Run with: conda run -n agentic_gis python scripts/livability_berlin/indicator_parks_800m.py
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
DATA = os.path.join(PROJECT, "data", "livability_berlin")
APTS = os.path.join(DATA, "berlin_apartments_v2.gpkg")
AMEN = os.path.join(DATA, "berlin_amenities_v2.gpkg")
BOUNDARY = os.path.join(DATA, "berlin_boundary.gpkg")
EXPECTED_MD5 = {APTS: "290435c7aef802186b1933186ce35084", AMEN: "3c17478ecff734d55564dd4752dea95f"}

OUT_DIR = os.path.join(PROJECT, "outputs", "livability_berlin")
OUT_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_800m.gpkg")
OUT_MAP = os.path.join(OUT_DIR, "parks_800m_spotcheck_map.html")
TMP_GPKG = os.path.join(OUT_DIR, "berlin_apartments_parks_800m__tmp.gpkg")
TMP_MAP = os.path.join(OUT_DIR, "parks_800m_spotcheck_map__tmp.html")

CRS = 25833          # ETRS89 / UTM zone 33N, metres
BUFFER_M = 800
QUAD_SEGS = 64       # 256-sided buffer polygon (at most ~0.06 m inside the true circle)
EXPECTED_APTS, EXPECTED_PARK_FEATURES, EXPECTED_PARKS_COUNTED = 85442, 2816, 2776

# Possible-duplicate park pairs reported in Step 4 (counted; sensitivity only)
DUP_PAIRS = [(("relation", 3100000), ("way", 26040203)),     # Oberseepark
             (("way", 386923425), ("way", 572780302))]       # Koppenplatz

# Step 5.1 park-node investigation (2026-12-25). Tags recorded from the Overpass response of the parks download.
# osm_id: (key tags, assessment, explanation, expected buildings within 800 m, expected buildings gaining a new park)
NODE_REVIEW = {
    3065191409: ("leisure=park; seamark:notice:category=no_passing; seamark:notice:function=prohibition",
                 "mis-tag", "waterway 'no passing' sign tagged as park; 44 m from park way/92003778", 216, 0),
    9844946880: ("leisure=park; name=Liegewiese", "component of existing park",
                 "sunbathing lawn at the edge of Volkspark Humboldthain (38 m from its polygon)", 656, 0),
    10733144583: ("leisure=park; landuse=fairground; name=Britzer Baumbluete; description=Volksfest im Fruehling",
                  "event/label inside existing park", "spring fair inside park relation/7094038", 361, 0),
    13236576287: ("leisure=park; name=Naturgarten wachsenlassen", "component of existing park",
                  "garden inside park way/234416089", 569, 0),
    13688545101: ("leisure=park; name=Rhododendronhain", "component of existing park",
                  "rhododendron grove inside Grosser Tiergarten (relation/7643526)", 56, 0),
    13796374102: ("leisure=park", "possibly independent, unverifiable",
                  "unnamed, no other tags, no park polygon within 148 m", 237, 237),
    14145248539: ("leisure=park; name=Eingang Vereinsmitglieder Bogensportverein Berlin und Gaeste; "
                  "description=nicht oeffentlich zugaenglich; operator:type=private_non_profit",
                  "entrance, non-public", "members' entrance of a private archery club, not a public park", 105, 105),
}
NODE_POLICY = "Park nodes are not counted in parks_800m (polygons only)."
NODE_POLICY_RATIONALE = (
    "Refines the Step 4 rule (which also counted nodes). Of the 7 retained park nodes, 4 are components or labels of "
    "existing park polygons, 1 is a mis-tagged waterway sign and 1 is the entrance of a non-public club (consistent with "
    "the Step 4 exclusion of access=private/no parks). With the 800 m buffer method, counting nodes would add 2,199 "
    "building-node pairs across 2,144 buildings, 1,857 of them double counts of parks already reached. The exact-distance "
    "investigation found 2,200 pairs across 2,145 buildings (1,858 double counts): building way/18811152 is 799.966 m from "
    "node 13236576287 (Naturgarten wachsenlassen), inside the true 800 m circle but outside the 256-sided buffer. The only "
    "plausible independent node (13796374102, unnamed) would add +1 for 237 buildings; reported as a limitation.")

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
    actual = md5(path)
    check(f"input checksum {os.path.basename(path)} = {expected}", actual == expected)
if failed():
    sys.exit("STOP: input checksum differs from the validated version - nothing created")

try:
    # ---------------- 1. input validation ----------------
    print("1. Input validation")
    apts = gpd.read_file(APTS, layer="apartments")
    check(f"apartments: {EXPECTED_APTS:,} features", len(apts) == EXPECTED_APTS)
    check("apartments: CRS EPSG:4326", apts.crs.to_epsg() == 4326)
    check("apartments: all Polygon/MultiPolygon", apts.geom_type.isin(["Polygon", "MultiPolygon"]).all())
    check("apartments: no empty geometries", not apts.is_empty.any())
    check("apartments: all geometries valid", apts.is_valid.all())
    check("apartments: unique OSM ids", not apts.duplicated(["osm_element", "osm_id"]).any())

    parks_all = gpd.read_file(AMEN, layer="parks")
    check(f"parks layer: {EXPECTED_PARK_FEATURES:,} features", len(parks_all) == EXPECTED_PARK_FEATURES)
    check("parks layer: CRS EPSG:4326", parks_all.crs.to_epsg() == 4326)
    check("parks layer: no empty geometries", not parks_all.is_empty.any())
    check("parks layer: all geometries valid", parks_all.is_valid.all())
    check("parks layer: unique OSM ids", not parks_all.duplicated(["osm_element", "osm_id"]).any())
    check("parks layer: all leisure=park", (parks_all["leisure"] == "park").all())

    is_poly = parks_all.geom_type.isin(["Polygon", "MultiPolygon"])
    parks = parks_all[parks_all["keep"] & is_poly].copy()
    park_nodes = parks_all[parks_all["keep"] & (parks_all.geom_type == "Point")].copy()
    check(f"parks counted: {EXPECTED_PARKS_COUNTED:,} retained polygons", len(parks) == EXPECTED_PARKS_COUNTED)
    check("retained park nodes are exactly the 7 reviewed nodes", set(park_nodes["osm_id"]) == set(NODE_REVIEW))
    print(f"  excluded parks (Step 4): {int((~parks_all['keep']).sum())}")

    # possible-duplicate pairs: look up by OSM element + id. Reported only - a missing or incomplete pair never
    # stops the run; its sensitivity calculation is skipped (section 6) and parks_800m is unaffected.
    keys_all = set(zip(parks_all["osm_element"], parks_all["osm_id"]))
    keys_counted = set(zip(parks["osm_element"], parks["osm_id"]))
    pair_status = []
    for a, b in DUP_PAIRS:
        status = {f"{k[0]}/{k[1]}": ("counted" if k in keys_counted else "in layer, not counted" if k in keys_all else "MISSING")
                  for k in (a, b)}
        pair_status.append(status)
        complete = all(v == "counted" for v in status.values())
        print(f"  possible-duplicate pair {status}: {'complete - sensitivity will be calculated' if complete else 'INCOMPLETE - sensitivity skipped'}")

    if failed():
        abort("input validation failed: " + ", ".join(failed()))

    # ---------------- 2. points and buffers in EPSG:25833 ----------------
    print("2. Representative points and buffers")
    apts33 = apts.to_crs(CRS)
    pts = gpd.GeoDataFrame({"bidx": range(len(apts33))}, geometry=apts33.representative_point().values, crs=CRS)
    check("representative point lies inside its building", shapely.within(pts.geometry.values, apts33.geometry.values).all())
    buffers = gpd.GeoDataFrame({"bidx": pts["bidx"]}, geometry=pts.buffer(BUFFER_M, resolution=QUAD_SEGS), crs=CRS)
    parks33 = parks.to_crs(CRS)
    parks33["park_key"] = parks33["osm_element"] + "/" + parks33["osm_id"].astype(str)

    # ---------------- 3. count parks intersecting each buffer ----------------
    print("3. Counting")
    pairs = gpd.sjoin(buffers, parks33[["park_key", "geometry"]], predicate="intersects")[["bidx", "park_key"]]
    n_pairs = len(pairs)
    pairs = pairs.drop_duplicates()
    check("each park counted at most once per building", len(pairs) == n_pairs)
    counts = pairs.groupby("bidx").size().reindex(range(len(apts33)), fill_value=0).astype("int64")

    # ---------------- 4. independent cross-checks ----------------
    print("4. Cross-checks")
    exact = gpd.sjoin(pts, parks33[["park_key", "geometry"]], predicate="dwithin", distance=BUFFER_M)
    exact_counts = exact.groupby("bidx").size().reindex(range(len(pts)), fill_value=0)
    diff = counts - exact_counts
    check("buffer count never exceeds exact 800 m distance count", (diff <= 0).all())
    print(f"  buildings where buffer and exact counts differ: {int((diff != 0).sum())} (parks within 0.06 m of the 800 m line)")
    cent = gpd.GeoDataFrame(parks33[["park_key"]].copy(), geometry=parks33.centroid, crs=CRS)
    cent_counts = gpd.sjoin(buffers, cent, predicate="intersects").groupby("bidx").size().reindex(range(len(pts)), fill_value=0)
    print(f"  mean parks per building - polygon intersection: {counts.mean():.2f} | centroid-in-buffer: {cent_counts.mean():.2f}")
    print(f"  buildings where intersection count > centroid count: {int((counts > cent_counts).sum()):,}")

    # ---------------- 5. result validation and distribution ----------------
    print("5. Result validation")
    check("one value per building", len(counts) == len(apts))
    check("no missing values", counts.notna().all())
    check("integer dtype", pd.api.types.is_integer_dtype(counts))
    check("non-negative", (counts >= 0).all())
    summary = {"buildings": len(counts), "zero_parks": int((counts == 0).sum()), "min": int(counts.min()),
               "median": float(counts.median()), "mean": round(float(counts.mean()), 2), "max": int(counts.max())}
    print("  summary:", summary)
    bins = pd.cut(counts, [-1, 0, 1, 2, 5, 10, 20, 30, 50, 1000],
                  labels=["0", "1", "2", "3-5", "6-10", "11-20", "21-30", "31-50", ">50"])
    print("  distribution:", bins.value_counts().sort_index().to_dict())

    pts_ll = pts.to_crs(4326)
    park_area = parks33.set_index("park_key")["area_m2"]
    print("  highest counts:")
    for i in counts.nlargest(5).index:
        areas = park_area.loc[pairs.loc[pairs["bidx"] == i, "park_key"]]
        print(f"    {apts.at[i, 'osm_element']}/{apts.at[i, 'osm_id']} at ({pts_ll.geometry[i].x:.5f}, {pts_ll.geometry[i].y:.5f}):"
              f" {counts[i]} parks, median park area {areas.median():,.0f} m2, parks < 1,000 m2: {int((areas < 1000).sum())}")
    zero = counts[counts == 0].index.rename(None)
    if len(zero):
        near = gpd.sjoin_nearest(pts.loc[zero], parks33[["park_key", "geometry"]], distance_col="d")
        near = near[~near.index.duplicated()]
        print(f"  zero-park buildings: {len(zero):,} | nearest park polygon: min {near['d'].min():.0f} m,"
              f" median {near['d'].median():.0f} m, max {near['d'].max():.0f} m")
        check(
            "zero-park buildings have no park within exact 800 m distance",
            (exact_counts.loc[counts == 0] == 0).all()
        )
        print("  zero-park examples:", [(int(apts.at[i, "osm_id"]), round(pts_ll.geometry[i].x, 5), round(pts_ll.geometry[i].y, 5))
                                        for i in list(zero[:5])])

    # ---------------- 6. sensitivity (reported only, not saved as indicator values) ----------------
    print("6. Sensitivity of the counting policy")
    nested_keys = set(parks33.loc[parks33["nested_in_park"], "park_key"])
    c_no_nested = pairs[~pairs["park_key"].isin(nested_keys)].groupby("bidx").size().reindex(range(len(pts)), fill_value=0)
    sens_nested = int((c_no_nested != counts).sum())
    print(f"  excluding {len(nested_keys)} nested parks: {sens_nested:,} buildings change, mean change {(c_no_nested - counts).mean():.3f}")
    sens_pairs = {}
    for (a, b), status in zip(DUP_PAIRS, pair_status):
        ka, kb = f"{a[0]}/{a[1]}", f"{b[0]}/{b[1]}"
        if status[ka] == "counted" and status[kb] == "counted":
            both = pairs[pairs["park_key"].isin([ka, kb])].groupby("bidx").size()
            sens_pairs[f"{ka} + {kb}"] = int((both == 2).sum())
        else:
            sens_pairs[f"{ka} + {kb}"] = f"not evaluated ({status})"
        print(f"  possible-duplicate pair {ka} + {kb}: counted together for {sens_pairs[f'{ka} + {kb}']} buildings")

    # park-node review: recompute the investigation's geometric figures
    nodes33 = park_nodes.to_crs(CRS)
    node_rows = []
    for _, n in nodes33.iterrows():
        oid = int(n["osm_id"])
        tags, assessment, explanation, exp_within, exp_new = NODE_REVIEW[oid]
        containing = parks33[parks33.contains(n.geometry)]
        d = parks33.distance(n.geometry)
        nearest_key, nearest_d = parks33.at[d.idxmin(), "park_key"], float(d.min())
        ref = containing if len(containing) else parks33[d <= 50]
        within = pts.distance(n.geometry) <= BUFFER_M
        also = int((pts.loc[within].distance(ref.geometry.union_all()) <= BUFFER_M).sum()) if len(ref) else 0
        n_within, n_new = int(within.sum()), int(within.sum()) - also
        check(f"node {oid}: recomputed figures match investigation ({n_within}/{n_new})", n_within == exp_within and n_new == exp_new)
        node_rows.append({"osm_element": "node", "osm_id": oid, "name": n["name"] if isinstance(n["name"], str) else None,
                          "key_tags": tags, "containing_park": "; ".join(containing["park_key"]) or None,
                          "nearest_park": nearest_key, "nearest_park_m": round(nearest_d, 1), "assessment": assessment,
                          "explanation": explanation, "double_count_risk": n_new == 0 and n_within > 0,
                          "buildings_within_800m": n_within, "buildings_gaining_new_park_if_counted": n_new, "counted": False})
    node_review = pd.DataFrame(node_rows)
    node_pairs = gpd.sjoin(buffers, nodes33[["osm_id", "geometry"]], predicate="intersects")
    print(f"  counting the 7 nodes would add {len(node_pairs):,} building-node pairs across {node_pairs['bidx'].nunique():,} buildings")
    # Buffer method gives 2,199 pairs / 2,144 buildings. The exact-distance investigation found 2,200 / 2,145 because
    # building way/18811152 is 799.966 m from node 13236576287 ("Naturgarten wachsenlassen"): inside the true 800 m
    # circle but outside the 256-sided buffer approximation.
    check("node pairs match buffer method (2,199 pairs, 2,144 buildings)", len(node_pairs) == 2199 and node_pairs["bidx"].nunique() == 2144)

    # ---------------- 7. manual spot checks ----------------
    print("7. Manual spot checks (brute force, no spatial index)")
    boundary33 = gpd.read_file(BOUNDARY).to_crs(CRS).geometry.iloc[0]
    targets = {"central (Alexanderplatz)": (13.4132, 52.5219), "outer (Marzahn-Hellersdorf)": (13.6000, 52.5360),
               "inner west (Charlottenburg)": (13.3050, 52.5050)}
    picks = {}
    for label, (lon, lat) in targets.items():
        tp = gpd.GeoSeries([shapely.Point(lon, lat)], crs=4326).to_crs(CRS).iloc[0]
        picks[label] = int(pts.distance(tp).idxmin())
    picks["boundary area (closest to city boundary)"] = int(pts.distance(boundary33.boundary).idxmin())
    picks["highest count"] = int(counts.idxmax())
    if len(zero):
        picks["zero parks"] = int(zero[0])

    spot_rows, spot_geoms = [], {}
    park_list = list(zip(parks33["park_key"], parks33["name"], parks33.geometry, parks33["nested_in_park"], parks33["dup_status"]))
    for label, i in picks.items():
        rp = apts33.geometry.iloc[i].representative_point()        # recomputed independently
        buf = rp.buffer(BUFFER_M, quad_segs=QUAD_SEGS)
        hits = [(k, nm, g.distance(rp), nest, dup) for k, nm, g, nest, dup in park_list if g.intersects(buf)]
        manual = {h[0] for h in hits}
        calculated = set(pairs.loc[pairs["bidx"] == i, "park_key"])
        ok = len(manual) == int(counts[i]) and manual == calculated
        check(f"spot check '{label}': manual {len(manual)} = calculated {int(counts[i])}, same parks", ok)
        spot_geoms[label] = (i, rp, buf, sorted(manual))
        spot_rows.append({"check": label, "osm_element": apts.at[i, "osm_element"], "osm_id": int(apts.at[i, "osm_id"]),
                          "lon": round(pts_ll.geometry[i].x, 6), "lat": round(pts_ll.geometry[i].y, 6),
                          "parks_800m": int(counts[i]), "manual_count": len(manual), "match": ok,
                          "nested_counted": int(sum(h[3] for h in hits)),
                          "possible_dup_counted": int(sum(h[4] == "possible" for h in hits)),
                          "parks": "; ".join(f"{k} ({nm if isinstance(nm, str) else 'unnamed'}, {dd:.0f} m)"
                                             for k, nm, dd, *_ in sorted(hits, key=lambda h: h[2]))})
    spot = pd.DataFrame(spot_rows)
    print(spot.drop(columns="parks").to_string(index=False))

    if failed():
        abort("calculation or spot-check validation failed: " + ", ".join(failed()))

    # ---------------- 8. write TEMPORARY outputs ----------------
    print("8. Writing temporary outputs")
    out = apts.copy()
    out["parks_800m"] = counts.values
    meta = {
        "step": "5.1 parks_800m", "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/livability_berlin/indicator_parks_800m.py",
        "input_apartments": "data/livability_berlin/berlin_apartments_v2.gpkg (layer apartments)",
        "input_apartments_md5": EXPECTED_MD5[APTS],
        "input_parks": "data/livability_berlin/berlin_amenities_v2.gpkg (layer parks)", "input_parks_md5": EXPECTED_MD5[AMEN],
        "parks_osm_timestamp": ";".join(sorted(parks["osm_timestamp"].unique())),
        "parks_retrieved": ";".join(sorted(parks["retrieved"].unique())),
        "parks_overpass_server": ";".join(sorted(parks["overpass_server"].unique())),
        "analysis_crs": "EPSG:25833 (ETRS89 / UTM zone 33N)", "output_crs": "EPSG:4326 (original geometry unchanged)",
        "building_point": "shapely representative_point (inside polygon)",
        "buffer_m": BUFFER_M, "buffer_quad_segs": QUAD_SEGS,
        "parks_counted": f"keep=True and Polygon/MultiPolygon ({len(parks)}); access=private/no excluded in Step 4",
        "counting_rule": "park polygon intersects 800 m buffer; each park once per building; centroids not used",
        "node_policy": NODE_POLICY, "node_policy_rationale": NODE_POLICY_RATIONALE,
        "node_review_layer": "park_node_review",
        "nested_parks_policy": f"counted ({len(nested_keys)} nested); excluding them would change {sens_nested} buildings",
        "possible_duplicate_pairs": "; ".join(f"{k}: {v}" for s in pair_status for k, v in s.items()),
        "possible_duplicate_pairs_buildings_counted_together": "; ".join(f"{k}: {v}" for k, v in sens_pairs.items()),
        "summary": str(summary),
        "python": platform.python_version(), "geopandas": gpd.__version__, "pandas": pd.__version__,
        "shapely": shapely.__version__, "pyproj": pyproj.__version__, "proj": pyproj.proj_version_str,
        "pyogrio": pyogrio.__version__, "gdal": pyogrio.__gdal_version_string__, "folium": folium.__version__,
    }
    meta_df = pd.DataFrame({"key": list(meta), "value": [str(v) for v in meta.values()]})

    created_tmp.append(TMP_GPKG)
    out.to_file(TMP_GPKG, layer="apartments", driver="GPKG")
    pyogrio.write_dataframe(spot, TMP_GPKG, layer="spotchecks_parks_800m", driver="GPKG")
    pyogrio.write_dataframe(node_review, TMP_GPKG, layer="park_node_review", driver="GPKG")
    pyogrio.write_dataframe(meta_df, TMP_GPKG, layer="processing_metadata", driver="GPKG")

    tiles = xyz.OpenStreetMap.Mapnik
    m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution)
    for label, (i, rp, buf, keys) in spot_geoms.items():
        fg = folium.FeatureGroup(name=f"{label}: {int(counts[i])} parks")
        if keys:
            folium.GeoJson(parks33[parks33["park_key"].isin(keys)].to_crs(4326)[["park_key", "name", "geometry"]],
                           style_function=lambda f: {"color": "#2ca02c", "weight": 1, "fillOpacity": 0.5},
                           tooltip=folium.GeoJsonTooltip(["park_key", "name"])).add_to(fg)
        folium.GeoJson(gpd.GeoSeries([buf], crs=CRS).to_crs(4326),
                       style_function=lambda f: {"color": "#1f77b4", "weight": 2, "fillOpacity": 0.05}).add_to(fg)
        folium.GeoJson(apts.iloc[[i]][["osm_id", "geometry"]],
                       style_function=lambda f: {"color": "#d62728", "weight": 2}).add_to(fg)
        p = gpd.GeoSeries([rp], crs=CRS).to_crs(4326).iloc[0]
        folium.CircleMarker([p.y, p.x], radius=4, color="#d62728", fill=True,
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
          {"apartments", "spotchecks_parks_800m", "park_node_review", "processing_metadata"})
    back = gpd.read_file(TMP_GPKG, layer="apartments")
    check("output: feature count", len(back) == len(apts))
    check("output: CRS EPSG:4326", back.crs.to_epsg() == 4326)
    check("output: geometries identical to input", back.geometry.geom_equals_exact(apts.geometry, tolerance=0).all())
    orig_cols = [c for c in apts.columns if c != "geometry"]
    check("output: original attributes identical", back[orig_cols].astype(str).equals(apts[orig_cols].astype(str)))
    check("output: parks_800m identical to calculated, integer, no nulls",
          (back["parks_800m"].values == counts.values).all() and pd.api.types.is_integer_dtype(back["parks_800m"])
          and back["parks_800m"].notna().all())
    check("output: spot-check table re-read", len(pyogrio.read_dataframe(TMP_GPKG, layer="spotchecks_parks_800m")) == len(spot))
    nr = pyogrio.read_dataframe(TMP_GPKG, layer="park_node_review")
    check("output: node review re-read (7 rows, none counted)", len(nr) == 7 and (~nr["counted"].astype(bool)).all())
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
