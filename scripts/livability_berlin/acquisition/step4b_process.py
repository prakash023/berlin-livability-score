"""Step 4b: classify, flag and validate the raw amenity downloads, then write berlin_amenities.gpkg.

All downloaded features are preserved. Nothing is deleted: exclusions and duplicate candidates are flags only.
"""
import os, sys, json, pathlib
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import pandas as pd, geopandas as gpd, pyogrio, shapely

pd.set_option("display.width", 220); pd.set_option("display.max_columns", 20); pd.set_option("display.max_colwidth", 40)
WORK = pathlib.Path(sys.argv[1])
DATA = pathlib.Path(r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial\data\livability_berlin")
OUT = DATA / "berlin_amenities.gpkg"
if OUT.exists(): sys.exit(f"STOP: {OUT} already exists, not overwriting")

boundary33 = gpd.read_file(DATA / "berlin_boundary.gpkg").to_crs(25833).geometry.iloc[0]
study_area = gpd.read_file(WORK / "study_area_1km.gpkg")
study33 = study_area.to_crs(25833).geometry.iloc[0]
LIFECYCLE = ("disused", "abandoned", "construction")


def col(df, name):
    """Column as string Series; all-NA if the tag never occurs."""
    return df[name].astype("string") if name in df else pd.Series(pd.NA, index=df.index, dtype="string")


def norm_name(s):
    return s.str.lower().str.strip().str.replace(r"\s+", " ", regex=True)


def lifecycle_reason(df):
    """Name of the first lifecycle tag present (disused=*, abandoned:*=*, construction=* ...), else NA."""
    cols = [c for c in df.columns if c.split(":")[0] in LIFECYCLE]
    out = pd.Series(pd.NA, index=df.index, dtype="string")
    for c in cols:
        v = col(df, c)
        hit = v.notna() & (v.str.lower() != "no") & out.isna()
        out[hit] = "lifecycle_tag:" + c
    return out


def base_frame(raw, meta):
    g = gpd.GeoDataFrame({
        "osm_element": raw["element"].astype("string"),
        "osm_id": raw["id"].astype("int64"),
        "name": col(raw, "name"),
    }, geometry=raw.geometry, crs=raw.crs)
    g["osm_tag_id"] = raw["osm_tag_id"]
    g["geom_type"] = g.geom_type
    g["keep"] = True
    g["exclude_reason"] = pd.Series(pd.NA, index=g.index, dtype="string")
    g33 = g.to_crs(25833)
    g["inside_berlin"] = g33.intersects(boundary33)
    g["retrieved"] = meta["retrieved"]
    lo, hi = meta["osm_timestamp_min"], meta["osm_timestamp_max"]
    g["osm_timestamp"] = lo if lo == hi else f"{lo} / {hi}"
    g["overpass_server"] = meta["overpass_server"]
    return g


def exclude(g, mask, reason):
    """reason is a fixed string or a per-feature Series (e.g. the lifecycle tag that triggered exclusion)."""
    m = mask.fillna(False).astype(bool) & g["keep"]
    g.loc[m, "keep"] = False
    g.loc[m, "exclude_reason"] = reason[m] if isinstance(reason, pd.Series) else reason


def flag_duplicates(g, category):
    """strong_candidate: named node inside a named polygon, same category + normalized name.
    possible: (a) named nodes with same category + name within 25 m, (b) named polygon inside same-category same-name polygon.
    Unnamed features are never matched. Flags only - nothing is removed or excluded from counts."""
    g["dup_status"] = "none"; g["dup_rule"] = pd.Series(pd.NA, index=g.index, dtype="string")
    g["dup_of_element"] = pd.Series(pd.NA, index=g.index, dtype="string")
    g["dup_of_id"] = pd.Series(pd.NA, index=g.index, dtype="Int64")
    g33 = g.to_crs(25833)
    g33["nname"] = norm_name(g33["name"]); g33["cat"] = category
    named = g33[g33["nname"].notna() & (g33["nname"] != "")]
    nodes = named[named["osm_element"] == "node"]
    polys = named[named.geom_type.isin(["Polygon", "MultiPolygon"])]
    pairs = []

    def mark(idx, status, rule, other):
        if g.at[idx, "dup_status"] == "strong_candidate": return
        g.at[idx, "dup_status"] = status; g.at[idx, "dup_rule"] = rule
        g.at[idx, "dup_of_element"] = g33.at[other, "osm_element"]; g.at[idx, "dup_of_id"] = int(g33.at[other, "osm_id"])

    # strong candidate: node within polygon, same category and name
    if len(nodes) and len(polys):
        j = gpd.sjoin(nodes[["nname", "cat", "geometry"]], polys[["nname", "cat", "geometry"]], predicate="within")
        j = j[(j["nname_left"] == j["nname_right"]) & (j["cat_left"] == j["cat_right"])]
        j = j[~j.index.duplicated()]
        for i, r in j.iterrows():
            mark(i, "strong_candidate", "node_in_same_name_polygon", r["index_right"])
            pairs.append(("strong_candidate", i, r["index_right"], 0.0))
    # possible (a): node pairs within 25 m
    if len(nodes) > 1:
        j = gpd.sjoin(nodes[["nname", "cat", "geometry"]], nodes[["nname", "cat", "geometry"]], predicate="dwithin", distance=25)
        j = j[(j.index < j["index_right"]) & (j["nname_left"] == j["nname_right"]) & (j["cat_left"] == j["cat_right"])]
        for i, r in j.iterrows():
            d = g33.geometry[i].distance(g33.geometry[r["index_right"]])
            mark(r["index_right"], "possible", "same_name_nodes_within_25m", i)
            pairs.append(("possible", r["index_right"], i, round(d, 1)))
    # possible (b): polygon within same-name polygon
    if len(polys) > 1:
        j = gpd.sjoin(polys[["nname", "cat", "geometry"]], polys[["nname", "cat", "geometry"]], predicate="within")
        j = j[(j.index != j["index_right"]) & (j["nname_left"] == j["nname_right"]) & (j["cat_left"] == j["cat_right"])]
        j = j[~j.index.duplicated()]
        for i, r in j.iterrows():
            mark(i, "possible", "polygon_in_same_name_polygon", r["index_right"])
            pairs.append(("possible", i, r["index_right"], 0.0))
    rows = [{"status": s, "feature": f"{g.at[a,'osm_element']}/{g.at[a,'osm_id']}", "feature_name": g.at[a, "name"],
             "other": f"{g.at[b,'osm_element']}/{g.at[b,'osm_id']}", "other_name": g.at[b, "name"], "distance_m": d}
            for s, a, b, d in pairs]
    return pd.DataFrame(rows, columns=["status", "feature", "feature_name", "other", "other_name", "distance_m"])


def load(name):
    raw = gpd.read_file(WORK / f"raw_{name}.gpkg")
    meta = json.loads((WORK / f"raw_{name}_meta.json").read_text())
    # osmnx merges tags into the feature record, so an OSM tag literally named 'id' overwrites the real OSM id.
    # Restore the true id from this layer's own cached Overpass response; keep the tag value in 'osm_tag_id'.
    raw["osm_tag_id"] = pd.Series(pd.NA, index=raw.index, dtype="string")
    bad = ~raw["id"].astype(str).str.fullmatch(r"\d+")
    if bad.any():
        cache = json.loads(next((WORK / f"cache_{name}").glob("*.json")).read_text(encoding="utf-8"))
        for i in raw.index[bad]:
            tag_val, elem, nm = str(raw.at[i, "id"]), raw.at[i, "element"], raw.at[i, "name"] if "name" in raw else None
            match = [e for e in cache["elements"] if e["type"] == elem and e.get("tags", {}).get("id") == tag_val
                     and e.get("tags", {}).get("name") == nm]
            if len(match) != 1: sys.exit(f"STOP: cannot uniquely restore OSM id for {elem} with id tag {tag_val!r}")
            raw.at[i, "osm_tag_id"] = tag_val; raw.at[i, "id"] = str(match[0]["id"])
            print(f"{name}: restored OSM id {elem}/{match[0]['id']} ('{nm}'), which carried tag id={tag_val!r}")
    return raw, meta


layers, reports = {}, {}

# ---------------- parks ----------------
raw, meta = load("parks")
g = base_frame(raw, meta)
g["leisure"] = col(raw, "leisure"); g["access"] = col(raw, "access")
g["area_m2"] = g.to_crs(25833).area.round(1)
exclude(g, g.geom_type.isin(["LineString", "MultiLineString"]), "linestring_geometry")
exclude(g, g["access"].isin(["private", "no"]), "access_private_or_no")
poly = g[g["keep"] & g.geom_type.isin(["Polygon", "MultiPolygon"])].to_crs(25833)
j = gpd.sjoin(poly[["geometry"]], poly[["geometry"]], predicate="within")
j = j[j.index != j["index_right"]]
g["nested_in_park"] = g.index.isin(j.index.unique())
reports["parks"] = flag_duplicates(g, "park")
layers["parks"] = (g, raw, {"leisure": ["park"]})

# ---------------- restaurants & cafes ----------------
raw, meta = load("restaurants_cafes")
g = base_frame(raw, meta)
g["food_type"] = col(raw, "amenity")
exclude(g, g.geom_type.isin(["LineString", "MultiLineString"]), "linestring_geometry")
# restaurants and cafes are flagged separately, so a restaurant is never matched with a cafe
DUP_COLS = ["dup_status", "dup_rule", "dup_of_element", "dup_of_id"]
parts = []
for t in ["restaurant", "cafe"]:
    sub = g.loc[g["food_type"] == t].copy()
    parts.append(flag_duplicates(sub, t).assign(food_type=t))
    for c in DUP_COLS:
        g.loc[sub.index, c] = sub[c]
g["dup_status"] = g["dup_status"].astype("string"); g["dup_rule"] = g["dup_rule"].astype("string")
g["dup_of_element"] = g["dup_of_element"].astype("string"); g["dup_of_id"] = g["dup_of_id"].astype("Int64")
reports["restaurants_cafes"] = pd.concat(parts, ignore_index=True)
layers["restaurants_cafes"] = (g, raw, {"amenity": ["restaurant", "cafe"]})

# ---------------- public transport ----------------
raw, meta = load("public_transport")
g = base_frame(raw, meta)
PT_TAGS = ["highway", "railway", "public_transport", "station", "subway", "light_rail", "train", "tram", "bus",
           "trolleybus", "network", "operator", "railway:preserved", "usage"]
for t in PT_TAGS:
    g[t.replace(":", "_")] = col(raw, t)
hw, rw, pt, st = g["highway"], g["railway"], g["public_transport"], g["station"]
yes = lambda c: g[c].str.lower() == "yes"
g["mode_bus"] = ((hw == "bus_stop") | yes("bus") | yes("trolleybus")).fillna(False).astype(bool)
g["mode_tram"] = ((rw == "tram_stop") | yes("tram")).fillna(False).astype(bool)
g["mode_ubahn"] = ((st == "subway") | yes("subway")).fillna(False).astype(bool)
g["mode_sbahn"] = ((st == "light_rail") | yes("light_rail")).fillna(False).astype(bool)

role = pd.Series(pd.NA, index=g.index, dtype="string")
role[(hw == "bus_stop").fillna(False) | (hw == "platform").fillna(False) | (rw == "platform").fillna(False) | (pt == "platform").fillna(False)] = "platform"
role[(rw == "tram_stop").fillna(False) & role.isna()] = "stop"
role[(rw.isin(["station", "halt"])).fillna(False) | (pt == "station").fillna(False)] = "station"
role[(rw.isin(["subway_entrance", "train_station_entrance"])).fillna(False)] = "entrance"
g["pt_role"] = role

# entrances: subway_entrance reported as U-Bahn; train_station_entrance generic unless explicit tags
ent = g["pt_role"] == "entrance"
g.loc[ent & (rw == "subway_entrance"), "mode_ubahn"] = True
g["entrance_type"] = pd.Series(pd.NA, index=g.index, dtype="string")
g.loc[ent & (rw == "subway_entrance"), "entrance_type"] = "ubahn_entrance"
te = ent & (rw == "train_station_entrance")
g.loc[te & g["mode_sbahn"], "entrance_type"] = "sbahn_entrance"
g.loc[te & ~g["mode_sbahn"] & g["mode_ubahn"], "entrance_type"] = "ubahn_entrance"
g.loc[te & g["entrance_type"].isna(), "entrance_type"] = "rail_entrance_generic"

four = g[["mode_bus", "mode_tram", "mode_ubahn", "mode_sbahn"]]
g["modes"] = four.apply(lambda r: ";".join(m for m, v in zip(["bus", "tram", "ubahn", "sbahn"], r) if v), axis=1)
g["pt_class"] = g["modes"].where(g["modes"] != "", None)
g.loc[g["pt_class"].isna() & yes("train").fillna(False), "pt_class"] = "train_only_or_unclassified_rail"
g.loc[g["pt_class"].isna(), "pt_class"] = "unclassified"
g.loc[ent & (g["entrance_type"] == "rail_entrance_generic"), "pt_class"] = "rail_entrance_generic"

lc = lifecycle_reason(raw); exclude(g, lc.notna(), lc)
exclude(g, (g["railway_preserved"] == "yes").fillna(False), "railway_preserved")
exclude(g, (g["usage"] == "tourism").fillna(False), "usage_tourism")
exclude(g, (st == "miniature").fillna(False), "station_miniature")
g["use_for_distance"] = g["keep"] & g["pt_role"].isin(["station", "platform", "stop"]) & four.any(axis=1)
# entrances never used, even when their mode is U-Bahn
g.loc[ent, "use_for_distance"] = False
reports["public_transport"] = flag_duplicates(g, "public_transport")
layers["public_transport"] = (g, raw, {"highway": ["bus_stop", "platform"],
                                       "railway": ["station", "halt", "tram_stop", "platform", "subway_entrance", "train_station_entrance"],
                                       "public_transport": ["platform", "station"]})

# ---------------- schools ----------------
raw, meta = load("schools")
g = base_frame(raw, meta)
g["amenity"] = col(raw, "amenity"); g["isced_level"] = col(raw, "isced:level")
# school:de clash: lowercase tag values were saved as 'school:de_dup'; 'School:de' only fills gaps
print("Schools raw columns matching school:de (case-insensitive):", [c for c in raw.columns if c.lower().startswith("school:de")])
lower_src, upper_src = col(raw, "school:de_dup"), col(raw, "School:de")
g["school_de"] = lower_src.fillna(upper_src)
g["school_de_source"] = pd.Series(pd.NA, index=g.index, dtype="string")
g.loc[lower_src.notna(), "school_de_source"] = "school:de"
g.loc[lower_src.isna() & upper_src.notna(), "school_de_source"] = "School:de"
both = lower_src.notna() & upper_src.notna()
conflict = both & (lower_src.str.strip() != upper_src.str.strip())
print(f"school_de populated from school:de (school:de_dup): {int(lower_src.notna().sum())} | from School:de (gap fill): "
      f"{int((lower_src.isna() & upper_src.notna()).sum())} | both present: {int(both.sum())} | conflicting non-empty: {int(conflict.sum())}")
if both.any():
    print("  features with both:", pd.DataFrame({"osm": g.loc[both, "osm_element"] + "/" + g.loc[both, "osm_id"].astype(str),
                                                 "school:de": lower_src[both], "School:de": upper_src[both]}).to_dict("records"))
exclude(g, g.geom_type.isin(["LineString", "MultiLineString"]), "linestring_geometry")
reports["schools"] = flag_duplicates(g, "school")
layers["schools"] = (g, raw, {"amenity": ["school"]})

# ---------------- supermarkets ----------------
raw, meta = load("supermarkets")
g = base_frame(raw, meta)
g["shop"] = col(raw, "shop"); g["brand"] = col(raw, "brand")
exclude(g, g.geom_type.isin(["LineString", "MultiLineString"]), "linestring_geometry")
lc = lifecycle_reason(raw); exclude(g, lc.notna(), lc)
reports["supermarkets"] = flag_duplicates(g, "supermarket")
layers["supermarkets"] = (g, raw, {"shop": ["supermarket"]})


# ---------------- validation ----------------
def validate(name, g, raw, tags, label):
    n_raw = len(raw)
    tag_ok = pd.Series(False, index=g.index)
    for k, vals in tags.items():
        if k in raw: tag_ok |= raw[k].astype("string").isin(vals).fillna(False).values
    g33 = g.to_crs(25833)
    checks = {
        "feature count = raw download": len(g) == n_raw,
        "kept + excluded = downloaded": int(g["keep"].sum()) + int((~g["keep"]).sum()) == n_raw,
        "every feature matches query tags": bool(tag_ok.all()),
        "no empty geometries": not g.is_empty.any(),
        "no invalid geometries": bool(g.is_valid.all()),
        "CRS EPSG:4326": g.crs.to_epsg() == 4326,
        "unique OSM ids": not g.duplicated(["osm_element", "osm_id"]).any(),
        "all intersect study area": bool(g33.intersects(study33).all()),
        "every excluded has a reason": bool(g.loc[~g["keep"], "exclude_reason"].notna().all()),
    }
    print(f"  {label}: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in checks.items()))
    if not checks["no invalid geometries"]:
        inv = g[~g.is_valid]
        print("    invalid:", inv[["osm_element", "osm_id", "name"]].to_dict("records")[:10],
              inv.geometry.apply(shapely.validation.explain_validity).tolist()[:10])
    return checks


all_checks = {}
print("=== Validation before writing ===")
for name, (g, raw, tags) in layers.items():
    all_checks[name] = validate(name, g, raw, tags, name)
hard = ["feature count = raw download", "kept + excluded = downloaded", "every feature matches query tags",
        "no empty geometries", "CRS EPSG:4326", "unique OSM ids", "all intersect study area", "every excluded has a reason"]
if not all(all(c[k] for k in hard) for c in all_checks.values()):
    sys.exit("Hard validation failed - nothing written")

# ---------------- write ----------------
sa = study_area.copy(); sa["buffer_m"] = 1000; sa["area_km2"] = round(study33.area / 1e6, 2)
sa.to_file(OUT, layer="study_area_1km", driver="GPKG")
for name, (g, raw, tags) in layers.items():
    g.to_file(OUT, layer=name, driver="GPKG")
print("\nWritten:", OUT, "| layers:", pyogrio.list_layers(OUT).tolist())

print("\n=== Validation after re-reading ===")
for name, (g, raw, tags) in layers.items():
    back = gpd.read_file(OUT, layer=name)
    c = validate(name, back, raw, tags, name + " (re-read)")
    same = (back["osm_id"].values == g["osm_id"].values).all() and back.geometry.geom_equals_exact(g.geometry.reset_index(drop=True), tolerance=0).all()
    print(f"    ids and geometries identical to in-memory layer: {same} | geometry types stored: {back.geom_type.value_counts().to_dict()}")
sab = gpd.read_file(OUT, layer="study_area_1km")
print("  study_area_1km (re-read):", len(sab), "feature |", sab.crs, "| area_km2", sab["area_km2"].iloc[0], "| valid", bool(sab.is_valid.all()))

# ---------------- reporting ----------------
print("\n=== Counts per layer ===")
for name, (g, raw, tags) in layers.items():
    ex = g.loc[~g["keep"], "exclude_reason"].value_counts().to_dict()
    print(f"\n{name}: downloaded {len(g)} | retained {int(g['keep'].sum())} | excluded {int((~g['keep']).sum())} {ex}")
    print(f"  inside Berlin {int(g['inside_berlin'].sum())} | edge ring only {int((~g['inside_berlin']).sum())}")
    print("  element x geometry:", pd.crosstab(g["osm_element"], g["geom_type"]).to_dict())
    print("  dup_status (all features):", g["dup_status"].value_counts().to_dict(),
          "| among retained:", g.loc[g["keep"], "dup_status"].value_counts().to_dict())
    print("  unnamed features:", int(g["name"].isna().sum()))
    print("  osm_timestamp:", g["osm_timestamp"].iloc[0], "| server:", g["overpass_server"].iloc[0], "| retrieved:", g["retrieved"].iloc[0])
    rep = reports[name]
    rep.to_csv(WORK / f"dup_pairs_{name}.csv", index=False)
    if len(rep):
        print(f"  duplicate candidate pairs: {len(rep)} -> {rep['status'].value_counts().to_dict()}; first 8:")
        print(rep.head(8).to_string(index=False))

g = layers["parks"][0]
print("\nParks nested_in_park (retained):", int((g["nested_in_park"] & g["keep"]).sum()),
      "| area m2 (retained polygons):", g.loc[g["keep"] & g.geom_type.isin(["Polygon", "MultiPolygon"]), "area_m2"].describe().round(0).to_dict())
print("  nested examples:", g.loc[g["nested_in_park"], ["osm_element", "osm_id", "name", "area_m2"]].head(6).to_dict("records"))

g = layers["public_transport"][0]
k = g[g["keep"]]
print("\n=== Public transport (retained) ===")
print("pt_role x pt_class:\n", pd.crosstab(k["pt_class"], k["pt_role"], margins=True))
for m, label in [("mode_ubahn", "U-Bahn"), ("mode_sbahn", "S-Bahn"), ("mode_tram", "Tram"), ("mode_bus", "Bus")]:
    sub = k[k[m]]
    by = pd.crosstab(sub["pt_role"], sub["inside_berlin"].map({True: "inside", False: "edge_ring"}))
    print(f"{label}: " + "; ".join(f"{r}: {int(by.loc[r].sum())} (inside {int(by.loc[r].get('inside', 0))})" for r in by.index))
st_names = k[(k["pt_role"] == "station") & k["mode_ubahn"] & k["inside_berlin"]]
print("U-Bahn station features inside Berlin:", len(st_names), "| distinct names:", st_names["name"].str.lower().nunique())
sb_names = k[(k["pt_role"] == "station") & k["mode_sbahn"] & k["inside_berlin"]]
print("S-Bahn station features inside Berlin:", len(sb_names), "| distinct names:", sb_names["name"].str.lower().nunique())
print("use_for_distance:", int(g["use_for_distance"].sum()), "of", len(g))
plat = g[g["pt_role"] == "platform"]
only_rw = plat[(plat["railway"] == "platform").fillna(False) & plat["public_transport"].isna()]
only_hw = plat[(plat["highway"] == "platform").fillna(False) & plat["public_transport"].isna()]
print(f"Platforms found only via railway=platform: {len(only_rw)} (of which mode-classified: {int(only_rw[['mode_bus','mode_tram','mode_ubahn','mode_sbahn']].any(axis=1).sum())})")
print(f"Platforms found only via highway=platform: {len(only_hw)} (of which mode-classified: {int(only_hw[['mode_bus','mode_tram','mode_ubahn','mode_sbahn']].any(axis=1).sum())})")
unc = k[k["pt_class"] == "unclassified"]
print("Unclassified (retained) by role:", unc["pt_role"].value_counts().to_dict())
print("  sample:", unc[["osm_element", "osm_id", "name", "railway", "highway", "public_transport"]].head(8).to_dict("records"))
rev = k[(k["modes"] == "") & (k["network"].str.contains("S-Bahn|U-Bahn", case=False, na=False) |
                              k["operator"].str.contains("S-Bahn|U-Bahn", case=False, na=False))]
print("No mode tags but network/operator mentions S-Bahn/U-Bahn (review only):", len(rev),
      rev[["osm_element", "osm_id", "name", "pt_role", "network"]].head(6).to_dict("records"))
tr = k[k["pt_class"] == "train_only_or_unclassified_rail"]
print("train_only_or_unclassified_rail:", tr["pt_role"].value_counts().to_dict(), "| names:", tr.loc[tr.pt_role == "station", "name"].head(12).tolist())
print("Entrances by type:", k.loc[k["pt_role"] == "entrance", "entrance_type"].value_counts().to_dict())

g = layers["schools"][0]
print("\nSchools school:de top values:", g["school_de"].value_counts().head(8).to_dict(), "| isced_level non-null:", int(g["isced_level"].notna().sum()))
g = layers["supermarkets"][0]
print("Supermarkets top brands:", g["brand"].value_counts().head(8).to_dict())
print("\nDONE")
