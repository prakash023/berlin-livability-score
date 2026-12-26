import os, sys, time
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import osmnx as ox, geopandas as gpd

SCRATCH = sys.argv[1]
ox.settings.cache_folder = os.path.join(SCRATCH, "osmnx_cache")   # keep cache out of the project
ox.settings.requests_timeout = 600
PROJECT = r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
boundary = gpd.read_file(os.path.join(PROJECT, "data", "livability_berlin", "berlin_boundary.gpkg"))
polygon = boundary.geometry.iloc[0]

t0 = time.time()
apts = ox.features_from_polygon(polygon, tags={"building": "apartments"})
print(f"Downloaded {len(apts)} features in {time.time()-t0:.0f}s | columns: {apts.shape[1]}")
raw = apts.reset_index()   # index is (element, id)
# keep a raw copy in scratch only; GPKG cannot store list values, so stringify object columns
for c in raw.columns:
    if c != "geometry" and raw[c].dtype == object:
        raw[c] = raw[c].astype("string")
raw.to_file(os.path.join(SCRATCH, "apartments_raw.gpkg"), driver="GPKG")
print("raw copy saved to scratchpad")
