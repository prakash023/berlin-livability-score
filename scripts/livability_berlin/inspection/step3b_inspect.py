import os, sys
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import geopandas as gpd, pandas as pd, shapely
SCRATCH = sys.argv[1]
PROJECT = r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
raw = gpd.read_file(os.path.join(SCRATCH, "apartments_raw.gpkg"))
b = gpd.read_file(os.path.join(PROJECT, "data", "livability_berlin", "berlin_boundary.gpkg"))
print("CRS:", raw.crs, "| features:", len(raw))
print("\nElement x geometry type:\n", pd.crosstab(raw["element"], raw.geom_type, margins=True))
print("\nbuilding tag values:", raw["building"].value_counts().to_dict())
print("Empty:", int(raw.is_empty.sum()), "| null geom:", int(raw.geometry.isna().sum()), "| invalid:", int((~raw.is_valid).sum()))
inv = raw[~raw.is_valid]
if len(inv): print("invalid reasons:", inv.geometry.apply(shapely.validation.explain_validity).str.split("[").str[0].value_counts().to_dict())
print("Duplicate OSM ids:", int(raw.duplicated(["element", "id"]).sum()), "| duplicate geometries:", int(raw.geometry.to_wkb().duplicated().sum()))

r33 = raw.to_crs(25833); b33 = b.to_crs(25833); bg = b33.geometry.iloc[0]
poly = r33[r33.geom_type.isin(["Polygon", "MultiPolygon"])]
inside = poly.within(bg); rep_in = poly.representative_point().within(bg)
print(f"\nPolygons: {len(poly)} | fully within: {int(inside.sum())} | crossing boundary: {int((~inside & poly.intersects(bg)).sum())} "
      f"| rep. point inside: {int(rep_in.sum())} | rep. point outside: {int((~rep_in).sum())}")
a = poly.area
print("Footprint area m2:", a.describe(percentiles=[.01,.05,.5,.95,.99]).round(1).to_dict())
print("  < 20 m2:", int((a < 20).sum()), "| < 50 m2:", int((a < 50).sum()), "| > 10,000 m2:", int((a > 10000).sum()))
print("Largest 5 (id, m2, name):", list(zip(poly.loc[a.nlargest(5).index, "id"], a.nlargest(5).round(0), poly.loc[a.nlargest(5).index, "name"])) if "name" in poly else "")

# overlap check: apartment polygons overlapping each other (> 1 m2)
sj = gpd.sjoin(poly[["geometry"]], poly[["geometry"]], predicate="intersects")
sj = sj[sj.index < sj["index_right"]]
ov = [poly.geometry.loc[i].intersection(poly.geometry.loc[j]).area for i, j in zip(sj.index, sj["index_right"])]
print("Pairs overlapping > 1 m2:", sum(x > 1 for x in ov))

print("\nAttribute completeness (% of polygons):")
for c in ["addr:street", "addr:housenumber", "addr:postcode", "building:levels", "name", "start_date", "roof:levels", "building:flats"]:
    if c in poly: print(f"  {c:18s} {poly[c].notna().mean()*100:5.1f}%")
other = [c for c in ["amenity", "shop", "tourism", "disused", "abandoned", "construction", "demolished", "building:use"] if c in poly]
for c in other: print(f"  non-null {c}: {int(poly[c].notna().sum())}", poly[c].value_counts().head(5).to_dict())
