"""Step 4a: download the five amenity categories for Berlin + 1 km into the scratchpad (raw, unmodified)."""
import os, sys, json, time, pathlib
from datetime import date
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj"); os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")
import osmnx as ox, geopandas as gpd

WORK = pathlib.Path(sys.argv[1])
DATA = pathlib.Path(r"i:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial\data\livability_berlin")
MAIN, MIRROR = "https://overpass-api.de/api", "https://overpass.private.coffee/api"
ox.settings.requests_timeout = 900

CATEGORIES = {
    "parks": {"leisure": "park"},
    "restaurants_cafes": {"amenity": ["restaurant", "cafe"]},
    "public_transport": {"highway": ["bus_stop", "platform"],
                         "railway": ["station", "halt", "tram_stop", "platform", "subway_entrance", "train_station_entrance"],
                         "public_transport": ["platform", "station"]},
    "schools": {"amenity": "school"},
    "supermarkets": {"shop": "supermarket"},
}

boundary = gpd.read_file(DATA / "berlin_boundary.gpkg")
study_area = boundary.to_crs(25833).buffer(1000).to_crs(4326)
gpd.GeoDataFrame({"buffer_m": [1000]}, geometry=study_area, crs=4326).to_file(WORK / "study_area_1km.gpkg")
polygon = study_area.iloc[0]

def osm_timestamps(cache_dir):
    stamps = []
    for f in pathlib.Path(cache_dir).glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        ts = d.get("osm3s", {}).get("timestamp_osm_base") if isinstance(d, dict) else None
        stamps.append(ts)
    return stamps

for name, tags in CATEGORIES.items():
    raw_path, meta_path = WORK / f"raw_{name}.gpkg", WORK / f"raw_{name}_meta.json"
    if raw_path.exists() and meta_path.exists():
        print(f"{name}: already downloaded, skipping"); continue
    cache_dir = WORK / f"cache_{name}"
    ox.settings.cache_folder = str(cache_dir)
    gdf, server = None, None
    for attempt, url in enumerate([MAIN, MAIN, MAIN, MIRROR, MIRROR]):
        ox.settings.overpass_url = url
        try:
            t0 = time.time()
            gdf = ox.features_from_polygon(polygon, tags=tags); server = url
            print(f"{name}: {len(gdf)} features in {time.time()-t0:.0f}s from {url}"); break
        except Exception as e:
            print(f"{name}: attempt {attempt+1} on {url} failed: {type(e).__name__}: {str(e)[:120]}")
            time.sleep(30 * (attempt + 1))
    if gdf is None: sys.exit(f"{name}: all attempts failed")
    stamps = osm_timestamps(cache_dir)
    raw = gdf.reset_index()
    # GeoPackage field names are case-insensitive: rename clashing tags (e.g. 'Note' vs 'note'), values kept
    seen, renamed = set(), {}
    for c in raw.columns:
        new = c
        while new.lower() in seen: new = new + "_dup"
        seen.add(new.lower())
        if new != c: renamed[c] = new
    if renamed: print("   renamed case-clashing columns:", renamed)
    raw.columns = [renamed.get(c, c) for c in raw.columns]
    for c in raw.columns:
        if c != "geometry" and raw[c].dtype == object: raw[c] = raw[c].astype("string")
    raw.to_file(raw_path, driver="GPKG")
    meta = {"category": name, "tags": tags, "overpass_server": server, "retrieved": date.today().isoformat(),
            "n_responses": len(stamps),
            "osm_timestamp_min": min([s for s in stamps if s], default="unavailable"),
            "osm_timestamp_max": max([s for s in stamps if s], default="unavailable"),
            "responses_without_timestamp": sum(1 for s in stamps if not s)}
    meta_path.write_text(json.dumps(meta, indent=2)); print("   meta:", meta)
    time.sleep(10)
