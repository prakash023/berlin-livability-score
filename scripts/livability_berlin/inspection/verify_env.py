import os
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
# Point PROJ and GDAL at this environment's own data (process-only, not system-wide)
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj")
os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")

import sys, importlib
print("Python", sys.version.split()[0])
for m in ["osmnx", "geopandas", "networkx", "rasterio", "sklearn", "pyproj", "shapely", "pandas", "numpy", "pyogrio"]:
    mod = importlib.import_module(m)
    print(f"  {m:10s} {mod.__version__}")

import pyproj, rasterio, pyogrio
print("PROJ (pyproj)  :", pyproj.proj_version_str, "| data dir:", pyproj.datadir.get_data_dir())
print("GDAL (pyogrio) :", pyogrio.__gdal_version_string__, "| GDAL (rasterio):", rasterio.__gdal_version__)

from pyproj import Transformer
import geopandas as gpd
from shapely.geometry import Point

lon, lat = 13.377704, 52.516275   # Brandenburg Gate
t = Transformer.from_crs(4326, 25833, always_xy=True)
x, y = t.transform(lon, lat)
print(f"pyproj   4326 -> 25833: E={x:.2f} N={y:.2f}")
g = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(25833)
print(f"geopandas 4326 -> 25833: E={g.x[0]:.2f} N={g.y[0]:.2f}")
back = g.to_crs(4326)
err_m = abs(back.x[0] - lon) * 111320 * 0.61 + abs(back.y[0] - lat) * 111320
print(f"round-trip error ~ {err_m:.6f} m")
print("CRS name:", pyproj.CRS(25833).name)
# Sanity: UTM 33N easting for 13.38E should be ~389-390 km, northing ~5.82 Mm
assert 385_000 < x < 395_000 and 5_815_000 < y < 5_825_000
assert abs(g.x[0] - x) < 1e-6 and err_m < 0.001
print("ALL CHECKS PASSED")
