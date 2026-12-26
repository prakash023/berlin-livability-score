import os, sys
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import geopandas as gpd, pyogrio, osmnx as ox
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
PROJECT = r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
GPKG = os.path.join(PROJECT, "data", "livability_berlin", "berlin_boundary.gpkg")
HTML = os.path.join(PROJECT, "outputs", "livability_berlin", "berlin_boundary_map.html")

print("Layers:", pyogrio.list_layers(GPKG).tolist())
b = gpd.read_file(GPKG, layer="berlin_boundary")
print("Features:", len(b), "| CRS:", b.crs, "| type:", b.geom_type.iloc[0], "| valid:", bool(b.is_valid.iloc[0]))
print("Bounds:", [round(float(v), 5) for v in b.total_bounds])
print(f"Area recomputed EPSG:25833: {b.to_crs(25833).area.iloc[0]/1e6:.2f} km2")
print(b.drop(columns="geometry").T)
orig = ox.geocode_to_gdf("Berlin, Germany")
print("Geometry identical to OSM response:", b.geometry.iloc[0].equals(orig.geometry.iloc[0]))

html = open(HTML, encoding="utf-8").read()
print("HTML size:", len(html), "| Mapnik tiles:", "tile.openstreetmap.org" in html,
      "| boundary layer:", "Berlin boundary (OSM relation 62422)" in html, "| fitBounds:", "fitBounds" in html)

fig, ax = plt.subplots(figsize=(8, 6))
b.to_crs(25833).plot(ax=ax, facecolor="#fde0dd", edgecolor="#d62728")
ax.set_title("Berlin boundary, EPSG:25833"); ax.set_aspect("equal")
fig.savefig(sys.argv[1], dpi=90, bbox_inches="tight"); print("preview written")
