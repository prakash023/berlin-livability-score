import os
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import osmnx as ox, geopandas as gpd
from shapely.geometry import Polygon
gdf = ox.geocode_to_gdf("Berlin, Germany")   # served from osmnx cache
geom = gdf.geometry.iloc[0]
parts = gpd.GeoDataFrame(geometry=list(geom.geoms), crs=4326)
p33 = parts.to_crs(25833)
parts["area_m2"] = p33.area.round(1)
parts["centroid_lonlat"] = [(round(c.x,5), round(c.y,5)) for c in p33.centroid.to_crs(4326)]
parts["holes"] = [len(p.interiors) for p in parts.geometry]
print(parts.drop(columns="geometry").sort_values("area_m2", ascending=False))
for i, p in enumerate(parts.geometry):
    for ring in p.interiors:
        h = gpd.GeoSeries([Polygon(ring)], crs=4326)
        c = h.to_crs(25833).centroid.to_crs(4326).iloc[0]
        print(f"hole in part {i}: area {h.to_crs(25833).area.iloc[0]:.1f} m2 at ({c.x:.5f}, {c.y:.5f})")
