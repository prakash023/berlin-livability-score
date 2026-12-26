import os, sys
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import geopandas as gpd, pandas as pd
pd.set_option("display.precision", 6)
SCRATCH = sys.argv[1]
GPKG = r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial\data\livability_berlin\berlin_apartments.gpkg"

saved = gpd.read_file(GPKG, layer="apartments")          # read-only
full_area = saved.to_crs(25833).area                       # full precision, EPSG:25833
saved["area_full_m2"] = full_area
below = full_area < 20

print("Features:", len(saved))
print("Full-precision area < 20 m2 :", int(below.sum()))
print("Saved small_footprint = True:", int(saved["small_footprint"].sum()))
print("Saved area_m2 < 20          :", int((saved["area_m2"] < 20).sum()))

diff = saved[below != saved["small_footprint"]]
print("\nFeatures where flag and full-precision test disagree:", len(diff))
print(diff[["osm_element", "osm_id", "area_full_m2", "area_m2", "small_footprint"]].to_string(index=False))

# Cross-check against the raw (pre-save) download used for the original 230 count
raw = gpd.read_file(os.path.join(SCRATCH, "apartments_raw.gpkg"))
raw = raw[raw.geom_type.isin(["Polygon", "MultiPolygon"])]
raw_area = raw.to_crs(25833).area
print("\nRaw download, area < 20 m2  :", int((raw_area < 20).sum()))
m = saved[["osm_element", "osm_id", "area_full_m2"]].merge(
    pd.DataFrame({"osm_element": raw["element"], "osm_id": raw["id"], "raw_area": raw_area.values}), on=["osm_element", "osm_id"])
print("Max |saved - raw| area difference (m2):", float((m["area_full_m2"] - m["raw_area"]).abs().max()))

print("\nFeatures with full-precision area in [19.9, 20.1) m2:")
near = saved[(full_area >= 19.9) & (full_area < 20.1)]
print(near[["osm_element", "osm_id", "area_full_m2", "area_m2", "small_footprint"]].sort_values("area_full_m2").to_string(index=False))
