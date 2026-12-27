"""Web export: copy the validated apartment indicators and the final livability score into browser-readable GeoJSON for the Leaflet frontend.

Presentation step only - no indicator or score is calculated or changed. The GeoPackage stays the authoritative result.

Inputs (read-only, checksum-verified):
  outputs/livability_berlin/berlin_apartments_livability_score.gpkg (layer apartments, final scoring GeoPackage)
  data/livability_berlin/berlin_boundary.gpkg (layer berlin_boundary)
  outputs/livability_berlin/web/config/indicators.json (which indicators are available / pending)
Outputs (new, in outputs/livability_berlin/web/data/): apartments.geojson, berlin_boundary.geojson, data_info.json.
  Written to temporary files first; released only after all checks pass; existing files are never overwritten.
Run with: conda run -n agentic_gis python scripts/livability_berlin/export_web_data.py
"""
import os
import sys
import json
import hashlib
import platform
from datetime import datetime, timezone

# Use this environment's own PROJ/GDAL data (process only; system variables are not changed)
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj")
os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
import pyproj
import pyogrio

# ---------------- parameters ----------------
PROJECT = r"I:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
SRC = os.path.join(PROJECT, "outputs", "livability_berlin", "berlin_apartments_livability_score.gpkg")
BOUNDARY = os.path.join(PROJECT, "data", "livability_berlin", "berlin_boundary.gpkg")
WEB_DIR = os.path.join(PROJECT, "outputs", "livability_berlin", "web")
CONFIG = os.path.join(WEB_DIR, "config", "indicators.json")
DATA_DIR = os.path.join(WEB_DIR, "data")
EXPECTED_MD5 = {SRC: "fb25ea16efdc23d4a1b856d5485869f4", BOUNDARY: "62f43e6cd6ed59e2b8b69a67f02f27c6"}

OUT_APTS = os.path.join(DATA_DIR, "apartments.geojson")
OUT_BOUNDARY = os.path.join(DATA_DIR, "berlin_boundary.geojson")
OUT_INFO = os.path.join(DATA_DIR, "data_info.json")
TMP = {f: os.path.splitext(f)[0] + "__tmp" + os.path.splitext(f)[1]      # e.g. apartments__tmp.geojson
       for f in (OUT_APTS, OUT_BOUNDARY, OUT_INFO)}

EXPECTED_APTS = 85442
COORD_PRECISION = 7          # decimal places (about 1 cm); 6 would make 4 buildings self-intersecting (user decision)
GEOM_TOL_DEG = 1e-6          # maximum Hausdorff distance between exported and original geometry, degrees
FLOAT_RTOL = 1e-12           # maximum relative difference for float indicator values
ID_COLS = ["osm_element", "osm_id"]
INFO_COLS = ["addr:street", "addr:housenumber", "name"]
GEOJSON_OPTIONS = {"RFC7946": "YES", "COORDINATE_PRECISION": str(COORD_PRECISION)}

checks = {}
created_tmp = []     # temporary files created by this run (removed if the run does not complete)


def check(name, ok):
    checks[name] = bool(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}")


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def abort(msg):
    for f in created_tmp:
        if os.path.exists(f):
            os.remove(f)
            print(f"  removed temporary file {f}")
    sys.exit(f"STOP: {msg} - no final output written")


def failed():
    return [k for k, v in checks.items() if not v]


def rel(path):
    return os.path.relpath(path, PROJECT).replace("\\", "/")


# ---------------- 0. pre-flight: checksums and output names (before any file is created) ----------------
print("0. Pre-flight")
for f in [OUT_APTS, OUT_BOUNDARY, OUT_INFO] + list(TMP.values()):
    if os.path.exists(f):
        sys.exit(f"STOP: {f} already exists - not overwriting or deleting it")
for path, expected in EXPECTED_MD5.items():
    check(f"input checksum {os.path.basename(path)} = {expected}", md5(path) == expected)
config_md5 = md5(CONFIG)
print(f"  config {rel(CONFIG)} md5 {config_md5}")
if failed():
    sys.exit("STOP: input checksum differs from the accepted version - nothing created")

try:
    # ---------------- 1. config validation ----------------
    print("1. Config validation")
    with open(CONFIG, encoding="utf-8") as fh:
        config = json.load(fh)
    palette = config["palette"]
    inds = config["indicators"]
    check("palette: 5 hex colours", len(palette) == 5 and all(isinstance(c, str) and len(c) == 7 and c[0] == "#" for c in palette))
    check("indicator fields unique", len({i["field"] for i in inds}) == len(inds))
    check("every status is 'available' or 'pending'", all(i["status"] in ("available", "pending") for i in inds))
    check("every 'better' is 'higher' or 'lower'", all(i["better"] in ("higher", "lower") for i in inds))
    check("every type is 'int' or 'float'", all(i["type"] in ("int", "float") for i in inds))
    available = [i for i in inds if i["status"] == "available"]
    pending = [i for i in inds if i["status"] == "pending"]
    for i in available:
        b = i["breaks"]
        ok = (isinstance(b, list) and len(b) + 1 == len(palette) and all(isinstance(x, (int, float)) for x in b)
              and all(b[k] < b[k + 1] for k in range(len(b) - 1))
              and (i["type"] == "float" or all(isinstance(x, int) for x in b)))
        check(f"config {i['field']}: breaks ascending, {len(palette) - 1} breaks for {len(palette)} colours", ok)

    # ---------------- 2. source validation ----------------
    print("2. Source validation")
    apts = gpd.read_file(SRC, layer="apartments")
    N = len(apts)
    check(f"apartments: {EXPECTED_APTS:,} features", N == EXPECTED_APTS)
    check("apartments: CRS EPSG:4326", apts.crs.to_epsg() == 4326)
    check("apartments: all geometries valid", apts.is_valid.all())
    check("apartments: unique OSM ids", not apts.duplicated(ID_COLS).any())
    for i in available:
        f = i["field"]
        present = f in apts.columns
        type_ok = present and (pd.api.types.is_integer_dtype(apts[f]) if i["type"] == "int"
                               else pd.api.types.is_float_dtype(apts[f]))
        check(f"available {f}: in GeoPackage, {i['type']}, no nulls, finite",
              type_ok and apts[f].notna().all() and np.isfinite(apts[f].to_numpy(dtype=float)).all())
    for i in pending:
        check(f"pending {i['field']}: not yet in GeoPackage (config must be updated when it is added)",
              i["field"] not in apts.columns)
    check("info columns present (addr:street, addr:housenumber, name)", all(c in apts.columns for c in INFO_COLS))

    bnd = gpd.read_file(BOUNDARY, layer="berlin_boundary")
    check("boundary: one feature, EPSG:4326, valid", len(bnd) == 1 and bnd.crs.to_epsg() == 4326 and bnd.is_valid.all())

    if failed():
        abort("input validation failed: " + ", ".join(failed()))

    # ---------------- 3. write TEMPORARY GeoJSON files ----------------
    print(f"3. Writing temporary GeoJSON (RFC 7946, {COORD_PRECISION} decimal places)")
    os.makedirs(DATA_DIR, exist_ok=True)
    ind_fields = [i["field"] for i in available]
    web = apts[ID_COLS + INFO_COLS + ind_fields + ["geometry"]].copy()     # values unchanged (no rounding)
    bnd_web = bnd[["osm_type", "osm_id", "name", "geometry"]].copy()
    created_tmp.append(TMP[OUT_APTS])
    pyogrio.write_dataframe(web, TMP[OUT_APTS], driver="GeoJSON", layer_options=GEOJSON_OPTIONS)
    created_tmp.append(TMP[OUT_BOUNDARY])
    pyogrio.write_dataframe(bnd_web, TMP[OUT_BOUNDARY], driver="GeoJSON", layer_options=GEOJSON_OPTIONS)

    # ---------------- 4. validate the temporary GeoJSON files ----------------
    print("4. Validating temporary GeoJSON")
    back = gpd.read_file(TMP[OUT_APTS])
    check("apartments.geojson: feature count", len(back) == N)
    check("apartments.geojson: CRS EPSG:4326", back.crs.to_epsg() == 4326)
    check("apartments.geojson: columns as selected", list(back.columns) == list(web.columns))
    check("apartments.geojson: ids identical and in the same order",
          (back["osm_element"].values == web["osm_element"].values).all() and (back["osm_id"].values == web["osm_id"].values).all())
    for c in INFO_COLS:
        check(f"apartments.geojson: {c} identical", back[c].fillna("").astype(str).equals(web[c].fillna("").astype(str)))
    for i in available:
        f = i["field"]
        if i["type"] == "int":
            ok = pd.api.types.is_integer_dtype(back[f]) and np.array_equal(back[f].values, web[f].values)
            check(f"apartments.geojson: {f} identical (integer, exact)", ok)
        else:
            ok = pd.api.types.is_float_dtype(back[f]) and np.isclose(back[f].values, web[f].values, rtol=FLOAT_RTOL, atol=0).all()
            n_exact = int((back[f].values == web[f].values).sum())
            check(f"apartments.geojson: {f} identical (relative difference < {FLOAT_RTOL}; bit-exact {n_exact:,} of {N:,})", ok)
    hd = shapely.hausdorff_distance(back.geometry.values, web.geometry.values)
    check(f"apartments.geojson: every geometry within {GEOM_TOL_DEG} deg of the original (max {hd.max():.2e})",
          (hd < GEOM_TOL_DEG).all())
    check("apartments.geojson: all 85,442 geometries valid (hard check)", back.is_valid.all() and len(back) == EXPECTED_APTS)
    check("apartments.geojson: no empty geometries", not back.is_empty.any())

    bback = gpd.read_file(TMP[OUT_BOUNDARY])
    bhd = float(shapely.hausdorff_distance(bback.geometry.values, bnd_web.geometry.values).max())
    check(f"berlin_boundary.geojson: one valid feature within {GEOM_TOL_DEG} deg of the original (max {bhd:.2e})",
          len(bback) == 1 and bback.is_valid.all() and bhd < GEOM_TOL_DEG)

    for path, expected in EXPECTED_MD5.items():
        check(f"input unchanged after export: {os.path.basename(path)}", md5(path) == expected)
    check("config unchanged during export", md5(CONFIG) == config_md5)

    if failed():
        abort("export validation failed: " + ", ".join(failed()))

    # ---------------- 5. data_info.json (provenance for the frontend) ----------------
    print("5. Writing data_info.json")
    info = {
        "export_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/livability_berlin/export_web_data.py",
        "source_gpkg": rel(SRC), "source_layer": "apartments", "source_md5": EXPECTED_MD5[SRC],
        "boundary_gpkg": rel(BOUNDARY), "boundary_md5": EXPECTED_MD5[BOUNDARY],
        "config": rel(CONFIG), "config_md5": config_md5,
        "crs": "EPSG:4326 (GeoJSON RFC 7946)",
        "coordinate_precision": COORD_PRECISION,
        "coordinate_precision_note": "7 decimal places (about 1 cm), web export only; chosen because 6 decimals made 4 "
                                     "buildings self-intersecting; all exported geometries are valid; the GeoPackage "
                                     "geometry is unchanged",
        "values_note": "indicator values exported unchanged from the GeoPackage (no rounding)",
        "feature_count": N,
        "apartments_retrieved": sorted(apts["retrieved"].unique().tolist()),
        "indicators": [{"field": i["field"], "min": float(apts[i["field"]].min()), "max": float(apts[i["field"]].max()),
                        "mean": round(float(apts[i["field"]].mean()), 3)} for i in available],
        "pending_indicators": [i["field"] for i in pending],
        "files": {os.path.basename(f): {"bytes": os.path.getsize(TMP[f]), "md5": md5(TMP[f])} for f in (OUT_APTS, OUT_BOUNDARY)},
        "max_geometry_deviation_deg": float(hd.max()),
        "checks_passed": len(checks),
        "software": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                     "geopandas": gpd.__version__, "shapely": shapely.__version__, "pyproj": pyproj.__version__,
                     "pyogrio": pyogrio.__version__, "gdal": pyogrio.__gdal_version_string__},
    }
    created_tmp.append(TMP[OUT_INFO])
    with open(TMP[OUT_INFO], "x", encoding="utf-8", newline="\n") as fh:
        json.dump(info, fh, indent=2, ensure_ascii=False)
    with open(TMP[OUT_INFO], encoding="utf-8") as fh:
        check("data_info.json re-read: identical content", json.load(fh) == info)
    for name, meta in info["files"].items():
        print(f"  {name}: {meta['bytes'] / 1e6:.1f} MB, md5 {meta['md5']}")

    if failed():
        abort("export validation failed: " + ", ".join(failed()))

    # ---------------- 6. release final outputs (all-or-nothing) ----------------
    finals = (OUT_APTS, OUT_BOUNDARY, OUT_INFO)
    for f in finals:
        if os.path.exists(f):
            abort(f"{f} appeared during the run")        # never touch a file this run did not create
    released = []
    try:
        for f in finals:
            os.replace(TMP[f], f)
            released.append(f)
    except Exception as exc:
        for f in released:                                # roll back: remove only finals created by this run
            if os.path.exists(f):
                os.remove(f)
                print(f"  rolled back {f}")
        abort(f"release failed ({type(exc).__name__}: {exc})")
    created_tmp.clear()
    print("6. Final outputs:")
    for f in finals:
        print("  ", f)
    print(f"  checks: {len(checks)}")
    print("RESULT: ALL CHECKS PASSED")

except SystemExit:
    raise
except Exception as exc:          # any unexpected error: remove this run's temporary files
    abort(f"unexpected error {type(exc).__name__}: {exc}")
