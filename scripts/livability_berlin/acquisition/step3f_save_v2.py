import os, sys
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import geopandas as gpd, pyogrio

DATA = r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial\data\livability_berlin"
V1 = os.path.join(DATA, "berlin_apartments.gpkg")
V2 = os.path.join(DATA, "berlin_apartments_v2.gpkg")
if os.path.exists(V2): sys.exit(f"STOP: {V2} already exists, not overwriting")

v1 = gpd.read_file(V1, layer="apartments")
boundary = gpd.read_file(os.path.join(DATA, "berlin_boundary.gpkg"))
bg = boundary.to_crs(25833).geometry.iloc[0]

v2 = v1.copy()
area = v2.to_crs(25833).area                 # full precision
v2["small_footprint"] = area < 20            # flag from full-precision area
v2["area_m2"] = area.round(1)                # rounded for storage only

def validate(gdf, full_area, label):
    checks = {
        "feature count = 85,442": len(gdf) == 85442,
        "exactly 230 flagged": int(gdf["small_footprint"].sum()) == 230,
        "flag equals full-precision area < 20": (gdf["small_footprint"] == (full_area < 20)).all(),
        "way 385415195 flagged": bool(gdf.loc[(gdf.osm_element == "way") & (gdf.osm_id == 385415195), "small_footprint"].iloc[0]),
        "all valid": gdf.is_valid.all(),
        "no empty geometries": not gdf.is_empty.any(),
        "CRS EPSG:4326": gdf.crs.to_epsg() == 4326,
        "unique OSM ids (element+id)": not gdf.duplicated(["osm_element", "osm_id"]).any(),
        "all within Berlin": gdf.to_crs(25833).within(bg).all(),
        "geometries identical to v1": gdf.geometry.reset_index(drop=True).geom_equals_exact(v1.geometry, tolerance=0).all(),
        "same columns as v1": list(gdf.columns) == list(v1.columns),
    }
    print(f"{label}:")
    for k, v in checks.items(): print(f"  [{'PASS' if v else 'FAIL'}] {k}")
    return all(checks.values())

if not validate(v2, area, "Before saving"): sys.exit("Validation failed - nothing saved")
v2.to_file(V2, layer="apartments", driver="GPKG")
print("Saved:", V2)

back = gpd.read_file(V2, layer="apartments")
print("Layers:", pyogrio.list_layers(V2).tolist())
ok = validate(back, back.to_crs(25833).area, "After re-reading")
print("Flag changes v1 -> v2:", int((back["small_footprint"] != v1["small_footprint"]).sum()),
      "| area_m2 changes v1 -> v2:", int((back["area_m2"] != v1["area_m2"]).sum()))
print("RESULT:", "ALL CHECKS PASSED" if ok else "CHECKS FAILED")
