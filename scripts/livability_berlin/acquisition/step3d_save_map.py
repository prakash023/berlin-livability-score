import os, sys
from datetime import date
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import geopandas as gpd, shapely, pyogrio, folium, xyzservices.providers as xyz
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

SCRATCH = sys.argv[1]
PROJECT = r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
GPKG = os.path.join(PROJECT, "data", "livability_berlin", "berlin_apartments.gpkg")
MAP_HTML = os.path.join(PROJECT, "outputs", "livability_berlin", "berlin_apartments_map.html")
for f in (GPKG, MAP_HTML):
    if os.path.exists(f): sys.exit(f"STOP: {f} already exists, not overwriting")

raw = gpd.read_file(os.path.join(SCRATCH, "apartments_raw.gpkg"))
boundary = gpd.read_file(os.path.join(PROJECT, "data", "livability_berlin", "berlin_boundary.gpkg"))

# Primary dataset: building=apartments polygons only
apts = raw[raw.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
keep = ["element", "id", "building", "name", "addr:street", "addr:housenumber", "addr:postcode",
        "building:levels", "building:use", "geometry"]
apts = apts[keep].rename(columns={"element": "osm_element", "id": "osm_id"})
apts["area_m2"] = apts.to_crs(25833).area.round(1)
apts["small_footprint"] = apts["area_m2"] < 20          # flagged for review, not removed
apts["retrieved"] = date.today().isoformat()

# Validation gate
bg = boundary.to_crs(25833).geometry.iloc[0]
checks = {
    "all building=apartments": (apts["building"] == "apartments").all(),
    "polygons only": apts.geom_type.isin(["Polygon", "MultiPolygon"]).all(),
    "no empty geometries": not apts.is_empty.any(),
    "all valid": apts.is_valid.all(),
    "unique OSM ids": not apts.duplicated(["osm_element", "osm_id"]).any(),
    "all within Berlin": apts.to_crs(25833).within(bg).all(),
    "CRS EPSG:4326": apts.crs.to_epsg() == 4326,
}
for k, v in checks.items(): print(f"  [{'PASS' if v else 'FAIL'}] {k}")
if not all(checks.values()): sys.exit("Validation failed - nothing saved")

apts.to_file(GPKG, layer="apartments", driver="GPKG")
chk = gpd.read_file(GPKG, layer="apartments")
print("Saved:", GPKG, "| layers:", pyogrio.list_layers(GPKG).tolist())
print("Re-read:", len(chk), "features |", chk.crs, "|", chk.geom_type.value_counts().to_dict(),
      "| invalid:", int((~chk.is_valid).sum()), "| small_footprint:", int(chk["small_footprint"].sum()))
print("Columns:", list(chk.columns))

# Folium inspection map (AGENTS.md workflow). Reduce coordinate precision to ~0.1 m to keep file size manageable.
m_data = chk[["osm_id", "area_m2", "small_footprint", "geometry"]].copy()
m_data["geometry"] = shapely.set_precision(m_data.geometry.values, 1e-6)
tiles = xyz.OpenStreetMap.Mapnik
minx, miny, maxx, maxy = boundary.total_bounds
m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution, prefer_canvas=True)
folium.GeoJson(boundary[["name", "geometry"]], name="Berlin boundary",
               style_function=lambda f: {"color": "#d62728", "weight": 3, "fillOpacity": 0}).add_to(m)
folium.GeoJson(m_data[~m_data["small_footprint"]], name="Apartment buildings (building=apartments)",
               style_function=lambda f: {"color": "#1f77b4", "weight": 0.5, "fillColor": "#1f77b4", "fillOpacity": 0.6},
               tooltip=folium.GeoJsonTooltip(["osm_id", "area_m2"])).add_to(m)
folium.GeoJson(m_data[m_data["small_footprint"]], name="Small footprints < 20 m2 (review)",
               style_function=lambda f: {"color": "#ff7f0e", "weight": 3, "fillColor": "#ff7f0e", "fillOpacity": 0.9},
               tooltip=folium.GeoJsonTooltip(["osm_id", "area_m2"])).add_to(m)
folium.LayerControl(collapsed=False).add_to(m)
m.fit_bounds([[miny, minx], [maxy, maxx]])
m.save(MAP_HTML)
print(f"Saved: {MAP_HTML} ({os.path.getsize(MAP_HTML)/1e6:.1f} MB)")

# Static overview for the agent's own visual check (scratchpad only)
fig, ax = plt.subplots(figsize=(10, 8))
boundary.to_crs(25833).plot(ax=ax, facecolor="none", edgecolor="#d62728", linewidth=1)
chk.to_crs(25833).plot(ax=ax, color="#1f77b4", linewidth=0)
ax.set_title(f"Berlin building=apartments ({len(chk):,} polygons), EPSG:25833"); ax.set_aspect("equal")
fig.savefig(os.path.join(SCRATCH, "apartments_preview.png"), dpi=110, bbox_inches="tight")

# small-footprint sample for the report
print("\nSmallest 8 footprints:")
print(chk.nsmallest(8, "area_m2")[["osm_element", "osm_id", "area_m2", "building:levels", "addr:street"]].to_string(index=False))
