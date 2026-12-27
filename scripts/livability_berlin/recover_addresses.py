"""Address recovery for the web map: find addresses stored on OSM address points that belong to an apartment building.

Display step only - no indicator, score, GeoPackage or exported GeoJSON is calculated or changed.

Rules:
  1. Buildings with their own street or house number are skipped; their address is never replaced.
  2. Candidates are address points (street and house number) on the building's own OSM outline or inside its polygon.
     Distance is never used.
  3. Points that belong to two or more apartment buildings are excluded.
  4. Identical addresses within one building are merged; all distinct addresses are kept, none is selected.

Inputs (read-only, checksum-verified):
  the preserved Overpass response of the apartment download (outside the repository, see RESPONSE)
  data/livability_berlin/berlin_apartments_v2.gpkg (layer apartments)
Output (new): outputs/livability_berlin/web/data/recovered_addresses.json
  Same inputs always give the same file (no run time is stored). An existing file is never overwritten.
Run with: conda run -n agentic_gis python scripts/livability_berlin/recover_addresses.py [other output path]
"""
import os
import re
import sys
import json
import hashlib
from collections import defaultdict

# Use this environment's own PROJ/GDAL data (process only; system variables are not changed)
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj")
os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")

import geopandas as gpd

# ---------------- parameters ----------------
PROJECT = r"I:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
RESPONSE = (r"I:\Agentic_GIS\berlin_osm_original_responses\apartments_2026-12-24"
            r"\43a12c9a5813e07f29876196ac9abc0f27b49783.json")
APTS = os.path.join(PROJECT, "data", "livability_berlin", "berlin_apartments_v2.gpkg")
EXPECTED_MD5 = {RESPONSE: "38060e0f23ce1923808949b9718cdbe4", APTS: "290435c7aef802186b1933186ce35084"}
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJECT, "outputs", "livability_berlin", "web", "data",
                                                         "recovered_addresses.json")

# approved classification of the 85,442 buildings
EXPECTED_COUNTS = {"own_address": 19824, "one_recovered": 10273, "multiple_recovered": 4668,
                   "only_shared_points": 7, "no_point": 50670}


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def text(value):
    """Tag value without surrounding spaces; empty string if missing."""
    return value.strip() if isinstance(value, str) else ""


def compare_key(street, number):
    """Form used only to recognise identical addresses; the original spelling is kept for display."""
    street = re.sub(r"\s+", " ", street).lower().replace("strasse", "straße").replace("str.", "straße")
    return street, re.sub(r"\s+", "", number).lower()


def sort_key(entry):
    """Street, then house number in natural order (2 before 10, 10 before 10a)."""
    street, number, _ = entry
    digits = re.match(r"\d+", number)
    return street, int(digits.group()) if digits else 0, number


# ---------------- 1. inputs ----------------
if os.path.exists(OUT):
    sys.exit(f"STOP: {OUT} already exists - not overwriting it")
for path, expected in EXPECTED_MD5.items():
    if md5(path) != expected:
        sys.exit(f"STOP: checksum of {path} differs from the accepted version")

with open(RESPONSE, encoding="utf-8") as fh:
    response = json.load(fh)
osm = {"node": {}, "way": {}, "relation": {}}
for element in response["elements"]:
    osm[element["type"]][element["id"]] = element
apts = gpd.read_file(APTS, layer="apartments")
buildings = list(zip(apts["osm_element"], apts["osm_id"].astype(int)))

# address points: OSM node id -> (street, house number)
points = {}
for node_id, node in osm["node"].items():
    tags = node.get("tags", {})
    street, number = text(tags.get("addr:street")), text(tags.get("addr:housenumber"))
    if street and number:
        points[node_id] = (street, number)


# ---------------- 2. candidate points of every building ----------------
def outline_nodes(element, osm_id):
    """Ids of all OSM nodes that form the outline of a building (way, or member ways of a relation)."""
    if element == "way":
        ways = [osm_id]
    else:
        ways = [m["ref"] for m in osm["relation"][osm_id]["members"] if m["type"] == "way" and m["ref"] in osm["way"]]
    return {node_id for way in ways for node_id in osm["way"][way]["nodes"]}


candidates = [{n for n in outline_nodes(*building) if n in points} for building in buildings]

node_ids = list(points)
point_layer = gpd.GeoDataFrame({"node_id": node_ids}, crs=4326, geometry=gpd.points_from_xy(
    [osm["node"][n]["lon"] for n in node_ids], [osm["node"][n]["lat"] for n in node_ids]))
inside = gpd.sjoin(point_layer, apts[["geometry"]], predicate="within")
for node_id, row in zip(inside["node_id"], inside["index_right"]):
    candidates[row].add(node_id)

buildings_of_point = defaultdict(set)
for row, nodes in enumerate(candidates):
    for node_id in nodes:
        buildings_of_point[node_id].add(row)
shared = {n for n, rows in buildings_of_point.items() if len(rows) > 1}

# ---------------- 3. classification ----------------
counts = dict.fromkeys(EXPECTED_COUNTS, 0)
addresses = {}
for row, (element, osm_id) in enumerate(buildings):
    if text(apts["addr:street"].iloc[row]) or text(apts["addr:housenumber"].iloc[row]):
        counts["own_address"] += 1
        continue
    found = {}                                             # compare key -> [street, house number, [node ids]]
    for node_id in sorted(candidates[row] - shared):
        street, number = points[node_id]
        found.setdefault(compare_key(street, number), [street, number, []])[2].append(node_id)
    if found:
        addresses[f"{element}/{osm_id}"] = sorted(found.values(), key=sort_key)
        counts["one_recovered" if len(found) == 1 else "multiple_recovered"] += 1
    else:
        counts["only_shared_points" if candidates[row] else "no_point"] += 1

print("Counts:", counts, "| shared points excluded:", len(shared))
if counts != EXPECTED_COUNTS or sum(counts.values()) != len(buildings):
    sys.exit(f"STOP: counts differ from the approved classification {EXPECTED_COUNTS} - nothing written")

# ---------------- 4. output ----------------
header = {
    "description": "Addresses recovered from OSM address points on the outline of, or inside, an apartment building "
                   "that has no street or house number of its own. For display only.",
    "attribution": "OpenStreetMap contributors, ODbL 1.0",
    "script": "scripts/livability_berlin/recover_addresses.py",
    "source_response": os.path.basename(RESPONSE),
    "source_response_md5": EXPECTED_MD5[RESPONSE],
    "source_osm_timestamp": response["osm3s"]["timestamp_osm_base"],
    "apartments_gpkg": "data/livability_berlin/berlin_apartments_v2.gpkg",
    "apartments_md5": EXPECTED_MD5[APTS],
    "counts": counts,
    "shared_points_excluded": sorted(shared),
    "entry_format": "building: [[street, house number, [OSM node ids]], ...]",
}
# one building per line, sorted, so that the file is easy to read and compare
lines = [f"    {json.dumps(k)}: {json.dumps(addresses[k], ensure_ascii=False)}"
         for k in sorted(addresses, key=lambda k: (k.split("/")[0], int(k.split("/")[1])))]
content = json.dumps(header, indent=2, ensure_ascii=False)[:-2] + ',\n  "addresses": {\n' + ",\n".join(lines) + "\n  }\n}\n"
if json.loads(content) != {**header, "addresses": addresses}:
    sys.exit("STOP: output does not match the calculated addresses - nothing written")
with open(OUT, "x", encoding="utf-8", newline="\n") as fh:
    fh.write(content)
print(f"Written: {OUT} ({os.path.getsize(OUT):,} bytes, md5 {md5(OUT)})")
