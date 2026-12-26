"""Step 4c: coverage diagnostic (no indicator values saved) and Folium inspection map."""
import os, sys, pathlib
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import pandas as pd, geopandas as gpd, shapely, folium, xyzservices.providers as xyz

WORK = pathlib.Path(sys.argv[1])
PROJECT = pathlib.Path(r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial")
DATA = PROJECT / "data" / "livability_berlin"
AMEN = DATA / "berlin_amenities.gpkg"
MAP_HTML = PROJECT / "outputs" / "livability_berlin" / "berlin_amenities_map.html"
if MAP_HTML.exists(): sys.exit(f"STOP: {MAP_HTML} already exists, not overwriting")

L = {n: gpd.read_file(AMEN, layer=n) for n in ["study_area_1km", "parks", "restaurants_cafes", "public_transport", "schools", "supermarkets"]}
boundary = gpd.read_file(DATA / "berlin_boundary.gpkg")

# ---------------- coverage diagnostic ----------------
apts = gpd.read_file(DATA / "berlin_apartments_v2.gpkg", layer="apartments").to_crs(25833)
pts = gpd.GeoDataFrame(apts[["osm_element", "osm_id"]], geometry=apts.representative_point(), crs=25833)
edge = L["study_area_1km"].to_crs(25833).geometry.iloc[0].exterior if L["study_area_1km"].geom_type.iloc[0] == "Polygon" \
    else L["study_area_1km"].to_crs(25833).geometry.iloc[0].boundary
pts["dist_to_edge"] = pts.distance(edge)
print(f"Apartment points: {len(pts)} | distance to study-area edge: min {pts.dist_to_edge.min():.0f} m, median {pts.dist_to_edge.median():.0f} m")

facilities = {
    "public_transport": L["public_transport"][L["public_transport"]["use_for_distance"]],
    "schools": L["schools"][L["schools"]["keep"]],
    "supermarkets": L["supermarkets"][L["supermarkets"]["keep"]],
}
print("\nCoverage diagnostic (nearest distances are NOT saved; diagnostic only):")
for name, fac in facilities.items():
    fac33 = fac[["geometry"]].to_crs(25833)
    if len(fac33) == 0:
        d = pd.Series(float("nan"), index=pts.index)
    else:
        j = gpd.sjoin_nearest(pts[["geometry"]], fac33, distance_col="d")
        d = j[~j.index.duplicated()]["d"].reindex(pts.index)
    unresolved = d.isna()
    reliable = (~unresolved) & (d <= pts["dist_to_edge"])
    print(f"  {name:17s} facilities {len(fac33):6d} | nearest d: median {d.median():6.0f} m, max {d.max():6.0f} m, >1000 m: {int((d > 1000).sum()):4d}"
          f" | unresolved {int(unresolved.sum())} | unreliable {int((~reliable).sum())}")
    if (~reliable).any():
        bad = pts.loc[~reliable, ["osm_element", "osm_id"]].assign(nearest_m=d[~reliable].round(0), dist_to_edge=pts.loc[~reliable, "dist_to_edge"].round(0))
        print("    unreliable buildings:", bad.head(20).to_dict("records"))
        bad.to_csv(WORK / f"coverage_unreliable_{name}.csv", index=False)

# ---------------- inspection map ----------------
def to_points(g):
    g = g.copy(); g["geometry"] = g.geometry.representative_point(); return g

def light(g, cols):
    g = g[cols + ["geometry"]].copy()
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-6)
    for c in cols:
        g[c] = g[c].astype(str)
    return g

def points_layer(m, g, name, color, show=True, radius=3):
    fg = folium.FeatureGroup(name=name, show=show)
    folium.GeoJson(g, marker=folium.CircleMarker(radius=radius, weight=0, fill=True, fill_color=color, fill_opacity=0.8),
                   tooltip=folium.GeoJsonTooltip([c for c in g.columns if c != "geometry"])).add_to(fg)
    fg.add_to(m)

tiles = xyz.OpenStreetMap.Mapnik
m = folium.Map(tiles=tiles.build_url(), attr=tiles.html_attribution, prefer_canvas=True)
folium.GeoJson(L["study_area_1km"][["geometry"]], name="Study area (Berlin + 1 km)",
               style_function=lambda f: {"color": "#555555", "weight": 2, "dashArray": "6", "fillOpacity": 0}).add_to(m)
folium.GeoJson(boundary[["name", "geometry"]], name="Berlin boundary",
               style_function=lambda f: {"color": "#d62728", "weight": 2, "fillOpacity": 0}).add_to(m)

parks = L["parks"]
pk = parks[parks["keep"] & parks.geom_type.isin(["Polygon", "MultiPolygon"])]
folium.GeoJson(light(pk, ["osm_element", "osm_id", "name", "area_m2", "nested_in_park", "dup_status"]), name="Parks (retained polygons)",
               style_function=lambda f: {"color": "#2ca02c", "weight": 1, "fillColor": "#2ca02c", "fillOpacity": 0.4},
               tooltip=folium.GeoJsonTooltip(["osm_element", "osm_id", "name", "area_m2", "nested_in_park", "dup_status"])).add_to(m)
points_layer(m, light(parks[parks["keep"] & (parks.geom_type == "Point")], ["osm_element", "osm_id", "name", "dup_status"]),
             "Parks (retained nodes)", "#2ca02c", radius=5)
rc = L["restaurants_cafes"]
points_layer(m, light(to_points(rc[rc["keep"]]), ["osm_element", "osm_id", "name", "food_type", "dup_status"]),
             "Restaurants and cafes (retained)", "#ff7f0e", show=False)
pt = L["public_transport"]
points_layer(m, light(to_points(pt[pt["use_for_distance"]]), ["osm_element", "osm_id", "name", "pt_role", "modes"]),
             "Public transport used for distance", "#1f77b4", radius=2.5)
points_layer(m, light(to_points(pt[pt["keep"] & (pt["pt_role"] == "entrance")]), ["osm_element", "osm_id", "name", "entrance_type"]),
             "Station entrances (not used for distance)", "#17becf", show=False, radius=2)
points_layer(m, light(to_points(pt[pt["keep"] & ~pt["use_for_distance"] & (pt["pt_role"] != "entrance")]),
                      ["osm_element", "osm_id", "name", "pt_role", "pt_class"]),
             "PT unclassified / train-only (review)", "#9467bd", show=False, radius=4)
sc = L["schools"]
points_layer(m, light(to_points(sc[sc["keep"]]), ["osm_element", "osm_id", "name", "school_de"]), "Schools (retained)", "#8c564b", radius=4)
su = L["supermarkets"]
points_layer(m, light(to_points(su[su["keep"]]), ["osm_element", "osm_id", "name", "brand"]), "Supermarkets (retained)", "#e377c2", radius=4)
excl = pd.concat([to_points(L[n][~L[n]["keep"]]).assign(layer=n) for n in ["parks", "restaurants_cafes", "public_transport", "schools", "supermarkets"]])
points_layer(m, light(gpd.GeoDataFrame(excl, crs=4326), ["layer", "osm_element", "osm_id", "name", "exclude_reason"]),
             "Excluded features (all layers)", "#7f7f7f", show=False, radius=4)
cand = pd.concat([to_points(L[n][L[n]["dup_status"] != "none"]).assign(layer=n) for n in ["parks", "restaurants_cafes", "public_transport", "schools", "supermarkets"]])
points_layer(m, light(gpd.GeoDataFrame(cand, crs=4326), ["layer", "osm_element", "osm_id", "name", "dup_status", "dup_rule", "dup_of_element", "dup_of_id"]),
             "Duplicate candidates (review)", "#000000", show=False, radius=5)
folium.LayerControl(collapsed=False).add_to(m)
minx, miny, maxx, maxy = L["study_area_1km"].total_bounds
m.fit_bounds([[miny, minx], [maxy, maxx]])
m.save(MAP_HTML)
print(f"\nSaved map: {MAP_HTML} ({MAP_HTML.stat().st_size/1e6:.1f} MB)")

# static overview for the agent's own visual check (scratchpad only)
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, axes = plt.subplots(2, 3, figsize=(18, 11))
panels = [("Parks", pk, "#2ca02c"), ("Restaurants and cafes", to_points(rc[rc["keep"]]), "#ff7f0e"),
          ("Public transport (distance set)", to_points(pt[pt["use_for_distance"]]), "#1f77b4"),
          ("Schools", to_points(sc[sc["keep"]]), "#8c564b"), ("Supermarkets", to_points(su[su["keep"]]), "#e377c2"),
          ("Station entrances", to_points(pt[pt["keep"] & (pt["pt_role"] == "entrance")]), "#17becf")]
for ax, (title, g, c) in zip(axes.flat, panels):
    L["study_area_1km"].to_crs(25833).boundary.plot(ax=ax, color="#555555", linewidth=0.6, linestyle="--")
    boundary.to_crs(25833).boundary.plot(ax=ax, color="#d62728", linewidth=0.8)
    g.to_crs(25833).plot(ax=ax, color=c, markersize=1.5, linewidth=0)
    ax.set_title(f"{title} ({len(g):,})"); ax.set_axis_off(); ax.set_aspect("equal")
fig.savefig(WORK / "amenities_overview.png", dpi=80, bbox_inches="tight")
print("overview written")
