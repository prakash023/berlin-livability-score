"""Step 4e: build berlin_amenities_v2.gpkg.

- parks, restaurants_cafes, public_transport, study_area_1km: copied unchanged from v1.
- schools, supermarkets: v1 records kept as-is (original metadata); records from the Berlin + 3 km download whose
  (osm_element, osm_id) is not already in v1 are appended with their own metadata. Duplicate-candidate flags are
  recomputed on the merged layer (flags only, nothing excluded from counts).
- school_de corrected from the true OSM tag keys (school:de first, school:DE fills gaps), both tags preserved.
- download_metadata: non-spatial table, one row per download.
- Coverage diagnostic re-run (nothing saved to apartment data).
"""
import os, sys, json, pathlib
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import pandas as pd, geopandas as gpd, pyogrio

pd.set_option("display.width", 220); pd.set_option("display.max_columns", 20)
WORK = pathlib.Path(sys.argv[1])
DATA = pathlib.Path(r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial\data\livability_berlin")
V1, V2 = DATA / "berlin_amenities.gpkg", DATA / "berlin_amenities_v2.gpkg"
if V2.exists(): sys.exit(f"STOP: {V2} already exists, not overwriting")

boundary33 = gpd.read_file(DATA / "berlin_boundary.gpkg").to_crs(25833).geometry.iloc[0]
sa1 = gpd.read_file(V1, layer="study_area_1km")
sa3 = gpd.read_file(WORK / "study_area_3km.gpkg")
sa3["area_km2"] = round(sa3.to_crs(25833).area.iloc[0] / 1e6, 2)
study33 = {"1km": sa1.to_crs(25833).geometry.iloc[0], "3km": sa3.to_crs(25833).geometry.iloc[0]}
DUP_COLS = ["dup_status", "dup_rule", "dup_of_element", "dup_of_id"]


# ---------- helpers (same rules as Step 4b) ----------
def col(df, name):
    return df[name].astype("string") if name in df else pd.Series(pd.NA, index=df.index, dtype="string")

def norm_name(s):
    return s.str.lower().str.strip().str.replace(r"\s+", " ", regex=True)

def lifecycle_reason(df):
    cols = [c for c in df.columns if c.split(":")[0] in ("disused", "abandoned", "construction")]
    out = pd.Series(pd.NA, index=df.index, dtype="string")
    for c in cols:
        v = col(df, c); hit = v.notna() & (v.str.lower() != "no") & out.isna()
        out[hit] = "lifecycle_tag:" + c
    return out

def exclude(g, mask, reason):
    m = mask.fillna(False).astype(bool) & g["keep"]
    g.loc[m, "keep"] = False
    g.loc[m, "exclude_reason"] = reason[m] if isinstance(reason, pd.Series) else reason

def cache_elements(cache_dir):
    d = json.loads(next(pathlib.Path(cache_dir).glob("*.json")).read_text(encoding="utf-8"))
    return {(e["type"], e["id"]): e.get("tags", {}) for e in d["elements"]}

def base_frame(raw, meta):
    if (~raw["id"].astype(str).str.fullmatch(r"\d+")).any():
        sys.exit("STOP: non-numeric OSM id found - needs the id-tag repair used in Step 4b")
    g = gpd.GeoDataFrame({"osm_element": raw["element"].astype("string"), "osm_id": raw["id"].astype("int64"),
                          "name": col(raw, "name")}, geometry=raw.geometry, crs=raw.crs)
    g["osm_tag_id"] = pd.Series(pd.NA, index=g.index, dtype="string")
    g["geom_type"] = g.geom_type
    g["keep"] = True
    g["exclude_reason"] = pd.Series(pd.NA, index=g.index, dtype="string")
    g["inside_berlin"] = g.to_crs(25833).intersects(boundary33)
    g["retrieved"] = meta["retrieved"]
    lo, hi = meta["osm_timestamp_min"], meta["osm_timestamp_max"]
    g["osm_timestamp"] = lo if lo == hi else f"{lo} / {hi}"
    g["overpass_server"] = meta["overpass_server"]
    return g

def flag_duplicates(g, category):
    for c in DUP_COLS: g[c] = pd.NA
    g["dup_status"] = "none"
    g33 = g.to_crs(25833); g33["nname"] = norm_name(g33["name"].astype("string")); g33["cat"] = category
    named = g33[g33["nname"].notna() & (g33["nname"] != "")]
    nodes = named[named["osm_element"] == "node"]; polys = named[named.geom_type.isin(["Polygon", "MultiPolygon"])]
    pairs = []
    def mark(idx, status, rule, other):
        if g.at[idx, "dup_status"] == "strong_candidate": return
        g.at[idx, "dup_status"] = status; g.at[idx, "dup_rule"] = rule
        g.at[idx, "dup_of_element"] = g33.at[other, "osm_element"]; g.at[idx, "dup_of_id"] = int(g33.at[other, "osm_id"])
    if len(nodes) and len(polys):
        j = gpd.sjoin(nodes[["nname", "cat", "geometry"]], polys[["nname", "cat", "geometry"]], predicate="within")
        j = j[(j["nname_left"] == j["nname_right"]) & (j["cat_left"] == j["cat_right"])]; j = j[~j.index.duplicated()]
        for i, r in j.iterrows(): mark(i, "strong_candidate", "node_in_same_name_polygon", r["index_right"]); pairs.append(("strong_candidate", i, r["index_right"], 0.0))
    if len(nodes) > 1:
        j = gpd.sjoin(nodes[["nname", "cat", "geometry"]], nodes[["nname", "cat", "geometry"]], predicate="dwithin", distance=25)
        j = j[(j.index < j["index_right"]) & (j["nname_left"] == j["nname_right"]) & (j["cat_left"] == j["cat_right"])]
        for i, r in j.iterrows():
            d = g33.geometry[i].distance(g33.geometry[r["index_right"]])
            mark(r["index_right"], "possible", "same_name_nodes_within_25m", i); pairs.append(("possible", r["index_right"], i, round(d, 1)))
    if len(polys) > 1:
        j = gpd.sjoin(polys[["nname", "cat", "geometry"]], polys[["nname", "cat", "geometry"]], predicate="within")
        j = j[(j.index != j["index_right"]) & (j["nname_left"] == j["nname_right"]) & (j["cat_left"] == j["cat_right"])]; j = j[~j.index.duplicated()]
        for i, r in j.iterrows(): mark(i, "possible", "polygon_in_same_name_polygon", r["index_right"]); pairs.append(("possible", i, r["index_right"], 0.0))
    g["dup_status"] = g["dup_status"].astype("string"); g["dup_rule"] = g["dup_rule"].astype("string")
    g["dup_of_element"] = g["dup_of_element"].astype("string"); g["dup_of_id"] = g["dup_of_id"].astype("Int64")
    return pd.DataFrame([{"status": s, "feature": f"{g.at[a,'osm_element']}/{g.at[a,'osm_id']}", "feature_name": g.at[a, "name"],
                          "other": f"{g.at[b,'osm_element']}/{g.at[b,'osm_id']}", "other_name": g.at[b, "name"], "distance_m": d}
                         for s, a, b, d in pairs])

def process(name, raw, meta):
    g = base_frame(raw, meta)
    if name == "schools":
        g["amenity"] = col(raw, "amenity"); g["isced_level"] = col(raw, "isced:level")
    else:
        g["shop"] = col(raw, "shop"); g["brand"] = col(raw, "brand")
    exclude(g, g.geom_type.isin(["LineString", "MultiLineString"]), "linestring_geometry")
    if name == "supermarkets":
        lc = lifecycle_reason(raw); exclude(g, lc.notna(), lc)
    return g


# ---------- build merged schools / supermarkets ----------
v2_layers, merge_report, dup_reports = {}, {}, {}
for name in ["schools", "supermarkets"]:
    v1 = gpd.read_file(V1, layer=name)
    raw3 = gpd.read_file(WORK / f"raw_{name}_3km.gpkg")
    meta3 = json.loads((WORK / f"raw_{name}_3km_meta.json").read_text())
    g3 = process(name, raw3, meta3)
    key1 = set(zip(v1["osm_element"], v1["osm_id"])); key3 = list(zip(g3["osm_element"], g3["osm_id"]))
    is_new = pd.Series([k not in key1 for k in key3], index=g3.index)
    v1_not_in_3km = key1 - set(key3)

    base = v1.copy(); base["source_download"] = "1km"
    new = g3[is_new].copy(); new["source_download"] = "3km_extension"
    if name == "schools":   # v1 school_de columns are replaced by the corrected ones below
        base = base.drop(columns=[c for c in ["school_de", "school_de_source"] if c in base])
    merged = pd.concat([base, new[[c for c in base.columns if c in new.columns]]], ignore_index=True)
    merged = gpd.GeoDataFrame(merged, geometry="geometry", crs=4326)
    merged["in_3km_download"] = [k in set(key3) for k in zip(merged["osm_element"], merged["osm_id"])]
    # changed between downloads (v1 version kept)
    g3k = g3.set_index(["osm_element", "osm_id"])
    common = [k for k in zip(v1["osm_element"], v1["osm_id"]) if k in g3k.index]
    v1k = v1.set_index(["osm_element", "osm_id"])
    geom_changed = sum(not v1k.loc[k, "geometry"].equals_exact(g3k.loc[k, "geometry"], 0) for k in common)
    v1_dups_before = v1.set_index(["osm_element", "osm_id"])["dup_status"]

    dup_reports[name] = flag_duplicates(merged, "school" if name == "schools" else "supermarket")
    after = merged.set_index(["osm_element", "osm_id"])["dup_status"]
    dup_changed_v1 = int((v1_dups_before != after.loc[v1_dups_before.index]).sum())
    merge_report[name] = {"v1_records": len(v1), "download_3km": len(g3), "already_in_v1": int((~is_new).sum()),
                          "appended_new": int(is_new.sum()), "merged_total": len(merged),
                          "v1_records_absent_from_3km_download": len(v1_not_in_3km),
                          "common_records_geometry_changed_(v1_kept)": geom_changed,
                          "v1_records_whose_dup_status_changed_after_merge": dup_changed_v1}
    v2_layers[name] = merged

# ---------- school_de correction from the true tag keys ----------
sch = v2_layers["schools"]
tags = cache_elements(WORK / "cache_schools") | {k: v for k, v in cache_elements(WORK / "cache_schools_3km").items()}
tags1 = cache_elements(WORK / "cache_schools")   # v1 records: use their own (1 km) response
lower, upper = [], []
for el, oid, src in zip(sch["osm_element"], sch["osm_id"], sch["source_download"]):
    t = (tags1 if src == "1km" else tags).get((el, int(oid)), {})
    lower.append(t.get("school:de")); upper.append(t.get("school:DE"))
sch["tag_school_de_lowercase"] = pd.Series(lower, dtype="string").values
sch["tag_school_DE_uppercase"] = pd.Series(upper, dtype="string").values
lo, up = sch["tag_school_de_lowercase"], sch["tag_school_DE_uppercase"]
sch["school_de"] = lo.fillna(up)
sch["school_de_source"] = pd.Series(pd.NA, index=sch.index, dtype="string")
sch.loc[lo.notna(), "school_de_source"] = "school:de"
sch.loc[lo.isna() & up.notna(), "school_de_source"] = "school:DE"
sch["school_de_conflict"] = (lo.notna() & up.notna() & (lo.str.strip() != up.str.strip())).fillna(False).astype(bool)
school_de_report = {"from school:de": int(lo.notna().sum()), "from school:DE (gap fill)": int((lo.isna() & up.notna()).sum()),
                    "both present": int((lo.notna() & up.notna()).sum()), "conflicting non-empty": int(sch["school_de_conflict"].sum()),
                    "no value": int(sch["school_de"].isna().sum())}
# cross-check against the raw 1 km columns (school:DE kept its name; lowercase was saved as school:de_dup)
raw1 = gpd.read_file(WORK / "raw_schools.gpkg")
chk = sch[sch.source_download == "1km"].merge(pd.DataFrame({"osm_element": raw1["element"], "osm_id": raw1["id"].astype("int64"),
                                                            "r_lower": col(raw1, "school:de_dup"), "r_upper": col(raw1, "school:DE")}),
                                              on=["osm_element", "osm_id"])
raw_consistent = bool(((chk["tag_school_de_lowercase"].fillna("") == chk["r_lower"].fillna("")) &
                       (chk["tag_school_DE_uppercase"].fillna("") == chk["r_upper"].fillna(""))).all())

# ---------- download metadata table ----------
rows = []
for n in ["parks", "restaurants_cafes", "public_transport", "schools", "supermarkets"]:
    m = json.loads((WORK / f"raw_{n}_meta.json").read_text()); m["buffer_m"] = 1000; rows.append(m)
for n in ["schools", "supermarkets"]:
    rows.append(json.loads((WORK / f"raw_{n}_3km_meta.json").read_text()))
meta_df = pd.DataFrame([{"category": r["category"], "buffer_m": r["buffer_m"], "tags": json.dumps(r["tags"]),
                         "overpass_server": r["overpass_server"], "retrieved": r["retrieved"],
                         "osm_timestamp_min": r["osm_timestamp_min"], "osm_timestamp_max": r["osm_timestamp_max"],
                         "n_responses": r["n_responses"]} for r in rows])


# ---------- validation ----------
QUERY = {"parks": {"leisure": ["park"]}, "restaurants_cafes": {"amenity": ["restaurant", "cafe"]},
         "public_transport": {"highway": ["bus_stop", "platform"], "railway": ["station", "halt", "tram_stop", "platform", "subway_entrance", "train_station_entrance"],
                              "public_transport": ["platform", "station"]},
         "schools": {"amenity": ["school"]}, "supermarkets": {"shop": ["supermarket"]}}
TAGCOL = {"parks": ["leisure"], "restaurants_cafes": ["food_type"], "public_transport": ["highway", "railway", "public_transport"],
          "schools": ["amenity"], "supermarkets": ["shop"]}

def validate(name, g, expected_n, area_key, label):
    q = QUERY[name]; ok = pd.Series(False, index=g.index)
    for c in TAGCOL[name]:
        k = "amenity" if c == "food_type" else c
        ok |= g[c].astype("string").isin(q[k]).fillna(False)
    checks = {"feature count": len(g) == expected_n,
              "kept + excluded = total": int(g["keep"].sum()) + int((~g["keep"]).sum()) == len(g),
              "tags match query": bool(ok.all()), "no empty": not g.is_empty.any(), "all valid": bool(g.is_valid.all()),
              "CRS 4326": g.crs.to_epsg() == 4326, "unique OSM ids": not g.duplicated(["osm_element", "osm_id"]).any(),
              f"intersect study area {area_key}": bool(g.to_crs(25833).intersects(study33[area_key]).all()),
              "excluded have reason": bool(g.loc[~g["keep"], "exclude_reason"].notna().all()),
              "required attributes non-null": bool(g[["osm_element", "osm_id", "keep", "dup_status", "inside_berlin", "retrieved", "osm_timestamp", "overpass_server"]].notna().all().all())}
    if name in ("schools", "supermarkets"):
        checks["source_download set"] = bool(g["source_download"].isin(["1km", "3km_extension"]).all())
    print(f"  {label}: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in checks.items()))
    return all(checks.values())

copied = {n: gpd.read_file(V1, layer=n) for n in ["parks", "restaurants_cafes", "public_transport"]}
expected = {n: len(g) for n, g in copied.items()} | {n: merge_report[n]["merged_total"] for n in ["schools", "supermarkets"]}
area_of = {"parks": "1km", "restaurants_cafes": "1km", "public_transport": "1km", "schools": "3km", "supermarkets": "3km"}
final = copied | v2_layers
print("=== Validation before writing ===")
if not all(validate(n, final[n], expected[n], area_of[n], n) for n in final): sys.exit("Validation failed - nothing written")

# ---------- write ----------
sa1.to_file(V2, layer="study_area_1km", driver="GPKG")
sa3.to_file(V2, layer="study_area_3km", driver="GPKG")
for n in ["parks", "restaurants_cafes", "public_transport", "schools", "supermarkets"]:
    final[n].to_file(V2, layer=n, driver="GPKG")
pyogrio.write_dataframe(meta_df, V2, layer="download_metadata", driver="GPKG")
print("\nWritten:", V2, "| layers:", pyogrio.list_layers(V2).tolist())

print("\n=== Validation after re-reading ===")
all_ok = True
for n in ["parks", "restaurants_cafes", "public_transport", "schools", "supermarkets"]:
    back = gpd.read_file(V2, layer=n)
    all_ok &= validate(n, back, expected[n], area_of[n], n + " (re-read)")
    same = (back["osm_id"].values == final[n]["osm_id"].values).all() and back.geometry.geom_equals_exact(final[n].geometry.reset_index(drop=True), 0).all()
    print(f"    identical to in-memory: {bool(same)}")
    if n in copied:
        v1b = gpd.read_file(V1, layer=n)
        same_v1 = list(back.columns) == list(v1b.columns) and back.drop(columns="geometry").equals(v1b.drop(columns="geometry")) \
                  and back.geometry.geom_equals_exact(v1b.geometry, 0).all()
        print(f"    identical to v1 layer (attributes + geometry): {bool(same_v1)}")
    else:
        v1b = gpd.read_file(V1, layer=n); b1 = back[back["source_download"] == "1km"].reset_index(drop=True)
        keep_cols = [c for c in v1b.columns if c not in ("school_de", "school_de_source", "dup_status", "dup_rule", "dup_of_element", "dup_of_id", "geometry")]
        same_v1 = len(b1) == len(v1b) and (b1["osm_id"].values == v1b["osm_id"].values).all() and \
                  b1[keep_cols].astype(str).equals(v1b[keep_cols].astype(str)) and b1.geometry.geom_equals_exact(v1b.geometry, 0).all()
        print(f"    v1 records preserved (ids, geometry, metadata, keep/exclude): {bool(same_v1)}")
for n in ["study_area_1km", "study_area_3km"]:
    b = gpd.read_file(V2, layer=n); print(f"  {n} (re-read): {len(b)} feature | {b.crs} | valid {bool(b.is_valid.all())} | area_km2 {b['area_km2'].iloc[0]}")
mb = pyogrio.read_dataframe(V2, layer="download_metadata")
print("  download_metadata (re-read):", len(mb), "rows | identical:", mb.astype(str).equals(meta_df.astype(str)))
sb = gpd.read_file(V2, layer="schools")
print("  school_de re-read: from school:de", int((sb.school_de_source == "school:de").sum()), "| from school:DE", int((sb.school_de_source == "school:DE").sum()),
      "| conflicts", int(sb.school_de_conflict.sum()), "| both tag columns present:", {"tag_school_de_lowercase", "tag_school_DE_uppercase"} <= set(sb.columns))

# ---------- reports ----------
print("\n=== Merge report ===")
for n, r in merge_report.items(): print(f"  {n}: {r}")
for n in ["schools", "supermarkets"]:
    g = final[n]
    print(f"  {n}: retained {int(g.keep.sum())} | excluded {int((~g.keep).sum())} {g.loc[~g.keep,'exclude_reason'].value_counts().to_dict()}"
          f" | inside Berlin {int(g.inside_berlin.sum())} | by source {g.source_download.value_counts().to_dict()}")
    print(f"    dup_status: {g.dup_status.value_counts().to_dict()}")
    dup_reports[n].to_csv(WORK / f"dup_pairs_{n}_v2.csv", index=False)
print("\n=== school_de ===\n ", school_de_report, "| tag values consistent with raw 1 km columns:", raw_consistent)
print("  values:", sch["school_de"].value_counts().head(10).to_dict())
if sch["school_de_conflict"].any():
    print("  conflicts:", sch.loc[sch.school_de_conflict, ["osm_element", "osm_id", "name", "tag_school_de_lowercase", "tag_school_DE_uppercase"]].to_dict("records"))
print("\n=== download_metadata ===\n", meta_df.drop(columns="tags").to_string(index=False))

# ---------- coverage diagnostic ----------
print("\n=== Coverage diagnostic (v2, nothing saved) ===")
apts = gpd.read_file(DATA / "berlin_apartments_v2.gpkg", layer="apartments").to_crs(25833)
pts = gpd.GeoDataFrame(apts[["osm_element", "osm_id"]], geometry=apts.representative_point(), crs=25833)
edge = {k: (g.exterior if g.geom_type == "Polygon" else g.boundary) for k, g in study33.items()}
fac = {"public_transport": (final["public_transport"][final["public_transport"]["use_for_distance"]], "1km"),
       "schools": (final["schools"][final["schools"]["keep"]], "3km"),
       "supermarkets": (final["supermarkets"][final["supermarkets"]["keep"]], "3km")}
for n, (f, ak) in fac.items():
    de = pts.distance(edge[ak])
    j = gpd.sjoin_nearest(pts[["geometry"]], f[["geometry"]].to_crs(25833), distance_col="d")
    d = j[~j.index.duplicated()]["d"].reindex(pts.index)
    unresolved = d.isna(); reliable = ~unresolved & (d <= de)
    print(f"  {n:17s} study area {ak} | facilities {len(f):6d} | min dist to edge {de.min():5.0f} m | nearest median {d.median():5.0f} m, max {d.max():5.0f} m"
          f" | unresolved {int(unresolved.sum())} | unreliable {int((~reliable).sum())}")
    prev = WORK / f"coverage_unreliable_{n}.csv"
    if prev.exists():
        pv = pd.read_csv(prev)
        idx = pts.reset_index().merge(pv[["osm_element", "osm_id", "nearest_m"]], on=["osm_element", "osm_id"])["index"]
        now = pd.DataFrame({"osm_element": pts.loc[idx, "osm_element"].values, "osm_id": pts.loc[idx, "osm_id"].values,
                            "nearest_1km_m": pv.set_index(["osm_element", "osm_id"]).loc[list(zip(pts.loc[idx, "osm_element"], pts.loc[idx, "osm_id"])), "nearest_m"].values,
                            "nearest_v2_m": d[idx].round(0).values, "dist_to_edge_v2": de[idx].round(0).values, "reliable_v2": reliable[idx].values})
        print(f"    previous unreliable cases: {len(pv)} | matched {len(now)} | now reliable {int(now.reliable_v2.sum())}"
              f" | nearest distance got shorter: {int((now.nearest_v2_m < now.nearest_1km_m - 0.5).sum())}")
        now.to_csv(WORK / f"coverage_recheck_{n}.csv", index=False)
        print("    examples:", now.head(5).to_dict("records"))
print("\nRESULT:", "ALL RE-READ CHECKS PASSED" if all_ok else "RE-READ CHECKS FAILED")
