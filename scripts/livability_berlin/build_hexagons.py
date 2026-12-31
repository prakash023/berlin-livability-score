"""Build the hexagon dataset for the 3D mode of the web map (stage 2, preview only).

Regular hexagons in EPSG:25833, 1,000 m wide from flat side to flat side. Every apartment building belongs to the one
hexagon that contains its representative point (a point that always lies inside the building). Each hexagon gets
  - the mean of the five indicators and of the livability score            -> colour, with the existing classes
  - the mean of the existing normalised scores s_* and livability_score/100 -> height, 0 to 1, taller = better
All values come from the score GeoPackage, which is only read. No building score is calculated or changed.

Usage:  python build_hexagons.py          (Conda environment agentic_gis)
Output: outputs/livability_berlin/hexagon_preview/
          hexagons.gpkg        full grid over Berlin in EPSG:25833, also the empty hexagons
          hexagons.geojson     only hexagons with buildings, EPSG:4326, for the web map
          hexagons_info.json   method, sources, checksums and value ranges
          hexagons_run_log.txt all checks
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Use the PROJ/GDAL data of the running Conda environment (process only; system variables are not changed)
os.environ["PROJ_LIB"] = os.environ["PROJ_DATA"] = os.path.join(sys.prefix, "Library", "share", "proj")
os.environ["GDAL_DATA"] = os.path.join(sys.prefix, "Library", "share", "gdal")

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Polygon

# ---------------- parameters ----------------
PROJECT = Path(__file__).resolve().parents[2]
SCORES = PROJECT / "outputs/livability_berlin/berlin_apartments_livability_score.gpkg"
BOUNDARY = PROJECT / "data/livability_berlin/berlin_boundary.gpkg"
CONFIG = PROJECT / "outputs/livability_berlin/web/config/indicators.json"
OUT = PROJECT / "outputs/livability_berlin/hexagon_preview"
EXPECTED_MD5 = {SCORES: "fb25ea16efdc23d4a1b856d5485869f4", BOUNDARY: "62f43e6cd6ed59e2b8b69a67f02f27c6",
                CONFIG: "b365d620445744389d6befca5b9db133"}
BUILDINGS = 85442

CRS = 25833                               # ETRS89 / UTM zone 33N, metres
CENTRE = (13.4132, 52.5219)               # Alexanderplatz is the centre of hexagon 0_0
WIDTH = 1000                              # metres, flat side to flat side (west to east)
SIDE = WIDTH / np.sqrt(3)                 # side length = centre to corner

# indicator (mean value -> colour) and its existing normalised score (mean -> height)
HEIGHT_FIELDS = {"parks_800m": "s_parks", "restaurants_cafes_800m": "s_restaurants_cafes",
                 "public_transport_dist_m": "s_public_transport", "school_dist_m": "s_school",
                 "supermarket_dist_m": "s_supermarket", "livability_score": "livability_score"}

log_lines, failed = [], []


def say(line=""):
    print(line)
    log_lines.append(line)


def check(name, passed, detail=""):
    say(f"{'PASS' if passed else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not passed:
        failed.append(name)


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


# ---------------- hexagon grid ----------------
def hexagon_of(x, y):
    """Column q and row r of the hexagon that contains each point (metres from the centre of hexagon 0_0)."""
    q, r = (x / np.sqrt(3) - y / 3) / SIDE, 2 / 3 * y / SIDE
    s = -q - r
    rq, rr, rs = np.round(q), np.round(r), np.round(s)
    dq, dr, ds = abs(rq - q), abs(rr - r), abs(rs - s)
    column = np.where((dq > dr) & (dq > ds), -rr - rs, rq)
    row = np.where((dr >= dq) & (dr > ds), -rq - rs, rr)
    return column.astype(int), row.astype(int)


def hexagon(q, r, origin):
    """Hexagon with one corner to the north, one to the south and flat sides to the west and east."""
    cx, cy = origin.x + WIDTH * (q + r / 2), origin.y + 1.5 * SIDE * r
    angles = np.radians(90 + 60 * np.arange(6))
    return Polygon(np.c_[cx + SIDE * np.cos(angles), cy + SIDE * np.sin(angles)])


def grid_over(area, origin):
    """All hexagons that touch the study area."""
    west, south, east, north = area.bounds
    cells = []
    for r in range(int((south - origin.y) // (1.5 * SIDE)) - 1, int((north - origin.y) // (1.5 * SIDE)) + 3):
        for q in range(int((west - origin.x) // WIDTH - r / 2) - 2, int((east - origin.x) // WIDTH - r / 2) + 4):
            cells.append((q, r, hexagon(q, r, origin)))
    grid = gpd.GeoDataFrame(cells, columns=["q", "r", "geometry"], crs=CRS)
    return grid[grid.intersects(area)].reset_index(drop=True)


# ---------------- 1. inputs ----------------
say(f"Hexagon dataset, {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
for path, expected in EXPECTED_MD5.items():
    if md5(path) != expected:
        sys.exit(f"STOP: checksum of {path} differs from the accepted version")
indicators = {i["field"]: i for i in json.loads(CONFIG.read_text(encoding="utf-8"))["indicators"]}
fields, scores = list(HEIGHT_FIELDS), sorted(set(HEIGHT_FIELDS.values()) - {"livability_score"})
buildings = gpd.read_file(SCORES, layer="apartments", columns=["osm_element", "osm_id"] + fields + scores).to_crs(CRS)
berlin = gpd.read_file(BOUNDARY).to_crs(CRS).union_all()
origin = gpd.GeoSeries.from_xy([CENTRE[0]], [CENTRE[1]], crs=4326).to_crs(CRS).iloc[0]

say("\nInput")
check("number of buildings", len(buildings) == BUILDINGS, f"{len(buildings):,}")
check("no missing values", not buildings[fields + scores].isna().any().any())
check("no building twice", not buildings.duplicated(["osm_element", "osm_id"]).any())
check("normalised scores lie between 0 and 1", buildings[scores].min().min() >= 0 and buildings[scores].max().max() <= 1)
check("the config has exactly the six layers", set(indicators) == set(fields))

# ---------------- 2. assignment and means ----------------
points = buildings.representative_point()
buildings["q"], buildings["r"] = hexagon_of(points.x.to_numpy() - origin.x, points.y.to_numpy() - origin.y)
values = buildings[["q", "r"] + fields].copy()
for field, source in HEIGHT_FIELDS.items():
    values[f"height_{field}"] = buildings[source] / (100 if field == "livability_score" else 1)
heights = [f"height_{f}" for f in fields]
groups = values.groupby(["q", "r"])
means = groups[fields + heights].mean()
means.insert(0, "buildings", groups.size())

grid = grid_over(berlin, origin).merge(means.reset_index(), on=["q", "r"], how="left")
grid["buildings"] = grid["buildings"].fillna(0).astype(int)
grid.insert(0, "hex_id", grid["q"].astype(str) + "_" + grid["r"].astype(str))
grid = grid.sort_values(["r", "q"], ascending=[False, True]).drop(columns=["q", "r"]).reset_index(drop=True)
occupied = grid[grid["buildings"] > 0].reset_index(drop=True)

# ---------------- 3. files ----------------
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "hexagons.gpkg").unlink(missing_ok=True)
grid.to_file(OUT / "hexagons.gpkg", layer="hexagons", driver="GPKG")
occupied.to_crs(4326).to_file(OUT / "hexagons.geojson", driver="GeoJSON", engine="pyogrio", RFC7946="YES", COORDINATE_PRECISION=7)

# ---------------- 4. validation, from the saved files and with a second method ----------------
saved = gpd.read_file(OUT / "hexagons.gpkg", layer="hexagons")
web = gpd.read_file(OUT / "hexagons.geojson")
full = saved[saved["buildings"] > 0].set_index("hex_id")

say("\nGrid")
corner = np.array([np.array(g.exterior.coords)[:6] for g in saved.geometry])
sides = np.hypot(*np.moveaxis(corner - np.roll(corner, -1, axis=1), 2, 0))
flat = corner[..., 0].max(1) - corner[..., 0].min(1)
tip = corner[..., 1].max(1) - corner[..., 1].min(1)
check("width flat side to flat side", np.allclose(flat, WIDTH, atol=1e-6), f"{flat.mean():.3f} m, west to east")
check("height corner to corner", np.allclose(tip, 2 * SIDE, atol=1e-6), f"{tip.mean():.3f} m, north to south")
check("all sides equal", np.allclose(sides, SIDE, atol=1e-6), f"{sides.mean():.3f} m; area {saved.area.mean() / 1e6:.4f} km2")
check("no overlaps", abs(saved.union_all().area - saved.area.sum()) < 1, "area of the union equals the sum of the areas")
check("grid covers Berlin completely", berlin.difference(saved.union_all()).area < 1)
check("unique hexagon ids", saved["hex_id"].is_unique)
say(f"      hexagons that touch Berlin: {len(saved):,}; with buildings: {len(full):,}; empty: {len(saved) - len(full):,}")

say("\nAssignment (independent spatial join of the points with the saved hexagons)")
joined = gpd.sjoin(gpd.GeoDataFrame(values.drop(columns=["q", "r"]), geometry=points, crs=CRS), saved[["hex_id", "geometry"]],
                   how="left", predicate="intersects")
own_id = values["q"].astype(str) + "_" + values["r"].astype(str)
check("assigned buildings", joined["hex_id"].notna().sum() == BUILDINGS, f"{joined['hex_id'].notna().sum():,}")
check("unassigned buildings", joined["hex_id"].isna().sum() == 0, "0")
check("no building in two hexagons", not joined.index.duplicated().any())
check("same hexagon as in the calculation", (joined["hex_id"] == own_id.loc[joined.index]).all())
check("every representative point lies in its own building", points.intersects(buildings.geometry).all())
check("sum of the building counts", full["buildings"].sum() == BUILDINGS, f"{full['buildings'].sum():,}")

say("\nMeans (recalculated from the spatial join and the original GeoPackage)")
again = joined.groupby("hex_id")[fields + heights].mean().loc[full.index]
check("means of all hexagons", np.allclose(again, full[fields + heights], rtol=0, atol=1e-9),
      f"largest difference {np.abs(again - full[fields + heights]).max().max():.1e}")
for name in fields + heights:
    total, expected = np.average(full[name], weights=full["buildings"]), values[name].mean()
    check(f"mean over all buildings, {name}", abs(total - expected) < 1e-9, f"{total:.4f}")
parts = full[[h for h in heights if h != "height_livability_score"]].mean(axis=1)
check("height of the score = mean of the five other heights", np.allclose(parts, full["height_livability_score"], atol=1e-9))
check("heights lie between 0 and 1", full[heights].min().min() >= 0 and full[heights].max().max() <= 1)

say("\nWeb file")
web = web.set_index("hex_id")
check("same hexagons and values as the GeoPackage", web.index.equals(full.index)
      and np.allclose(web[["buildings"] + fields + heights], full[["buildings"] + fields + heights], rtol=0, atol=1e-9))
check("valid geometries", web.is_valid.all())
shift = web.to_crs(CRS).centroid.distance(full.centroid).max()
check("position", shift < 0.05, f"largest shift by rounding {shift * 100:.1f} cm")
check("source files unchanged", all(md5(p) == e for p, e in EXPECTED_MD5.items()))

# ---------------- 5. summary ----------------
count = full["buildings"]
say("\nBuildings per occupied hexagon: "
    f"min {count.min()}, median {count.median():.0f}, mean {count.mean():.1f}, max {count.max()}; fewer than 5: {(count < 5).sum()} hexagons")
say(f"\n{'mean per hexagon':26}{'min':>9}{'median':>9}{'max':>9}   hexagons per class (low to high value)")
classes = {}
for field in fields:
    breaks = indicators[field]["breaks"]
    classes[field] = np.searchsorted(breaks, full[field], side="right")
    say(f"{field:26}{full[field].min():9.1f}{full[field].median():9.1f}{full[field].max():9.1f}   "
        f"{np.bincount(classes[field], minlength=5).tolist()}  breaks {breaks}")
say(f"\n{'height per hexagon':34}{'min':>7}{'median':>8}{'max':>7}   mean height per colour class, worst to best")
for field in fields:
    h, k = full[f"height_{field}"], classes[field]
    order = range(4, -1, -1) if indicators[field]["better"] == "lower" else range(5)
    say(f"{'height_' + field:34}{h.min():7.3f}{h.median():8.3f}{h.max():7.3f}   {[round(float(h[k == c].mean()), 2) for c in order]}")

if failed:
    say(f"\n{len(failed)} CHECKS FAILED")
    (OUT / "hexagons_run_log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    sys.exit(1)
files = {n: {"bytes": (OUT / n).stat().st_size, "md5": md5(OUT / n)} for n in ("hexagons.geojson", "hexagons.gpkg")}
info = {
    "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "script": "scripts/livability_berlin/build_hexagons.py",
    "source_gpkg": SCORES.relative_to(PROJECT).as_posix(), "source_md5": EXPECTED_MD5[SCORES],
    "boundary_md5": EXPECTED_MD5[BOUNDARY], "config_md5": EXPECTED_MD5[CONFIG],
    "grid": {"crs": f"EPSG:{CRS}", "width_flat_to_flat_m": WIDTH, "corner_to_corner_m": round(2 * SIDE, 3), "side_m": round(SIDE, 3),
             "area_km2": round(1.5 * np.sqrt(3) * SIDE ** 2 / 1e6, 4), "orientation": "corners north and south, flat sides west and east",
             "centre_of_hexagon_0_0_lonlat": CENTRE},
    "assignment": "each building once, by its representative point (shapely point_on_surface)",
    "aggregation": "arithmetic mean over the buildings of a hexagon, every building counts equally",
    "colour_fields": fields, "height_fields": {f"height_{f}": f"mean of {s}{' / 100' if f == 'livability_score' else ''}" for f, s in HEIGHT_FIELDS.items()},
    "hexagons_touching_berlin": len(saved), "hexagons_with_buildings": len(full), "buildings": int(count.sum()),
    "ranges": {f: {"min": float(full[f].min()), "max": float(full[f].max())} for f in fields + heights}, "files": files}
(OUT / "hexagons_info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
say()
for name, f in files.items():
    say(f"{name}: {f['bytes']:,} bytes, md5 {f['md5']}")
say(f"\nAll {sum(line.startswith('PASS') for line in log_lines)} checks passed")
(OUT / "hexagons_run_log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
