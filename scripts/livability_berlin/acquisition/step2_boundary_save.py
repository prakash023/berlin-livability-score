import os, sys
from datetime import date
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import osmnx as ox, geopandas as gpd, folium, xyzservices.providers as xyz
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

PROJECT = r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
DATA_DIR = os.path.join(PROJECT, "data", "livability_berlin")
OUT_DIR = os.path.join(PROJECT, "outputs", "livability_berlin")
GPKG = os.path.join(DATA_DIR, "berlin_boundary.gpkg")
MAP_HTML = os.path.join(OUT_DIR, "berlin_boundary_map.html")
for f in (GPKG, MAP_HTML):
    if os.path.exists(f): sys.exit(f"STOP: {f} already exists, not overwriting")

boundary = ox.geocode_to_gdf("Berlin, Germany")
area_km2 = boundary.to_crs(25833).area.iloc[0] / 1e6

# Validation gate
checks = {
    "one feature": len(boundary) == 1,
    "OSM relation 62422": boundary.osm_type.iloc[0] == "relation" and int(boundary.osm_id.iloc[0]) == 62422,
    "administrative boundary": boundary["class"].iloc[0] == "boundary" and boundary["type"].iloc[0] == "administrative",
    "CRS EPSG:4326": boundary.crs.to_epsg() == 4326,
    "polygonal": boundary.geom_type.iloc[0] in ("Polygon", "MultiPolygon"),
    "valid and not empty": bool(boundary.is_valid.iloc[0]) and not bool(boundary.is_empty.iloc[0]),
    "area within 1% of official 891.1 km2": abs(area_km2 - 891.1) / 891.1 < 0.01,
}
for k, v in checks.items(): print(f"  [{'PASS' if v else 'FAIL'}] {k}")
if not all(checks.values()): sys.exit("Validation failed - nothing saved")

os.makedirs(DATA_DIR, exist_ok=True); os.makedirs(OUT_DIR, exist_ok=True)
out = boundary[["osm_type", "osm_id", "name", "display_name", "class", "type", "geometry"]].copy()
out["source"] = "OpenStreetMap via Nominatim (osmnx.geocode_to_gdf)"
out["retrieved"] = date.today().isoformat()
out["area_km2"] = round(area_km2, 2)
out.to_file(GPKG, layer="berlin_boundary", driver="GPKG")
print("Saved:", GPKG)

# Re-read saved file to confirm round trip
chk = gpd.read_file(GPKG, layer="berlin_boundary")
print("Re-read:", len(chk), "feature |", chk.crs, "|", chk.geom_type.iloc[0], "| valid:", bool(chk.is_valid.iloc[0]),
      "| geometry identical:", chk.geometry.iloc[0].equals(boundary.geometry.iloc[0]))
print(chk.drop(columns="geometry").T)

# Folium inspection map (AGENTS.md workflow)
tiles = xyz.OpenStreetMap.Mapnik
minx, miny, maxx, maxy = chk.total_bounds
m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution)
folium.GeoJson(chk, name="Berlin boundary (OSM relation 62422)",
               style_function=lambda f: {"color": "#d62728", "weight": 3, "fillOpacity": 0.05},
               tooltip=folium.GeoJsonTooltip(["name", "osm_id", "area_km2", "retrieved"])).add_to(m)
folium.LayerControl().add_to(m)
m.fit_bounds([[miny, minx], [maxy, maxx]])
m.save(MAP_HTML)
print("Saved:", MAP_HTML)

# Static preview in scratchpad for the agent's own visual check only
fig, ax = plt.subplots(figsize=(8, 6))
chk.to_crs(25833).plot(ax=ax, facecolor="#fde0dd", edgecolor="#d62728")
ax.set_title(f"Berlin boundary, EPSG:25833 ({area_km2:.1f} km2)"); ax.set_aspect("equal")
fig.savefig(sys.argv[1], dpi=90, bbox_inches="tight")
