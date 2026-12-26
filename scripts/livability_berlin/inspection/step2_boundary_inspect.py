import os
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj")
os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")

import osmnx as ox
import pandas as pd
pd.set_option("display.width", 200); pd.set_option("display.max_columns", 30)

print("osmnx", ox.__version__)
gdf = ox.geocode_to_gdf("Berlin, Germany")
print("Feature count:", len(gdf))
print(gdf.drop(columns="geometry").T)
print("CRS:", gdf.crs)
print("Geometry type:", gdf.geom_type.tolist())
print("Valid:", gdf.is_valid.tolist(), "| Empty:", gdf.is_empty.tolist())
print("Bounds (lon/lat):", [round(v, 5) for v in gdf.total_bounds])
geom = gdf.geometry.iloc[0]
parts = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
print("Parts:", len(parts), "| interior rings (holes):", sum(len(p.interiors) for p in parts))
print("Vertices:", sum(len(p.exterior.coords) for p in parts))
g33 = gdf.to_crs(25833)
print(f"Area EPSG:25833: {g33.area.iloc[0]/1e6:.2f} km2 | perimeter {g33.length.iloc[0]/1e3:.1f} km")
