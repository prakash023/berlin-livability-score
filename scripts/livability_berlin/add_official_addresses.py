"""Official Berlin addresses for the web map: used only for apartment buildings that have no OSM address.

Display step only - no indicator, score, GeoPackage, exported GeoJSON or OSM address is calculated or changed.

Rules:
  1. Buildings with an OSM address (own tag, or recovered from an OSM address point) are skipped.
  2. An official address point (Quality A) must lie strictly inside exactly one apartment building.
     Distance is never used. Points inside two or more buildings are not assigned.
  3. A building is left out completely if it is on the reviewed exclusion list (official_address_exclusions.csv), or
     if one of its official addresses already belongs to another apartment building in OSM. Addresses are compared by
     street, number and postcode; if this cannot tell two addresses apart, they count as the same address.
  4. All addresses of a building are kept, grouped by street and postcode; none is selected.

Inputs (read-only, checksum-verified):
  the preserved download of "Adressen Berlin" (outside the repository, see OFFICIAL)
  the preserved Overpass response of the apartment download (outside the repository, see RESPONSE)
  data/livability_berlin/berlin_apartments_v2.gpkg (layer apartments)
  outputs/livability_berlin/web/data/recovered_addresses.json
  scripts/livability_berlin/official_address_exclusions.csv
Output (new): outputs/livability_berlin/web/data/official_addresses.json
  Same inputs always give the same file (no run time is stored). An existing file is never overwritten.
Run with: conda run -n agentic_gis python scripts/livability_berlin/add_official_addresses.py [other output path]
"""
import os
import re
import sys
import json
import hashlib
import unicodedata
from collections import Counter, defaultdict

# Use this environment's own PROJ/GDAL data (process only; system variables are not changed)
ENV = r"C:\Users\praka\miniconda3\envs\agentic_gis"
os.environ["PROJ_LIB"] = os.path.join(ENV, "Library", "share", "proj")
os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"]
os.environ["GDAL_DATA"] = os.path.join(ENV, "Library", "share", "gdal")

import geopandas as gpd
import pandas as pd
import shapely

# ---------------- parameters ----------------
PROJECT = r"I:\Agentic_GIS\agentic_coding_geospatial\agentic_coding_geospatial"
RESPONSE = (r"I:\Agentic_GIS\berlin_osm_original_responses\apartments_2026-12-24"
            r"\43a12c9a5813e07f29876196ac9abc0f27b49783.json")
OFFICIAL = (r"I:\Agentic_GIS\berlin_official_addresses_2026-12-27\original\wfs_adressen_berlin"
            r"\adressen_berlin_wfs.geojson")
APTS = os.path.join(PROJECT, "data", "livability_berlin", "berlin_apartments_v2.gpkg")
WEB_DATA = os.path.join(PROJECT, "outputs", "livability_berlin", "web", "data")
LOOKUP = os.path.join(WEB_DATA, "recovered_addresses.json")
EXCLUSIONS = os.path.join(PROJECT, "scripts", "livability_berlin", "official_address_exclusions.csv")
EXPECTED_MD5 = {RESPONSE: "38060e0f23ce1923808949b9718cdbe4", OFFICIAL: "a73b34096900fa19fc4cd1d254f510a9",
                APTS: "290435c7aef802186b1933186ce35084", LOOKUP: "fb2d2bfb7d9315ced906aef9afd920d7",
                EXCLUSIONS: "16d55a8623ae54fb6a2dccf9fb21c5fc"}
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(WEB_DATA, "official_addresses.json")

# approved result
EXPECTED_COUNTS = {"eligible_buildings": 46654, "excluded_buildings": 706, "accepted_buildings": 45948,
                   "one_address": 30715, "several_addresses": 15233, "accepted_addresses": 80407}


def md5(path):
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "md5").hexdigest()


def text(value):
    """Tag value without surrounding spaces; empty string if missing."""
    return value.strip() if isinstance(value, str) else ""


def street_key(street):
    """Tolerant spelling, used only to find the same address twice: case, accents, spaces, hyphens, Str./Strasse."""
    street = street.lower().replace("strasse", "straße")
    street = re.sub(r"str\.?(?=$|\s)", "straße", street)
    street = "".join(c for c in unicodedata.normalize("NFD", street) if c not in "\u0300\u0301\u0302")
    return re.sub(r"[\s\-.'’`´]", "", street)


def osm_numbers(value):
    """All house numbers an OSM value can mean: '5-7' -> 5, 6, 7; '6abc' -> 6a, 6b, 6c; '13II' -> 13II, 13."""
    found = set()
    for part in re.split(r"[,;+]", value.lower().replace("–", "-").replace("/", ",")):
        number = re.sub(r"\s+", "", part)
        if not number:
            continue
        found.add(number)
        if m := re.match(r"(\d+)([a-z]?)-(\d+)([a-z]?)$", number):               # 5-7, 5a-7b
            first, last = sorted((int(m[1]), int(m[3])))
            if last - first <= 60:
                found |= {str(n) for n in range(first, last + 1)}
            found |= {m[1] + m[2], m[3] + m[4]}
        elif m := re.match(r"(\d+)([a-z])-([a-z])$", number):                    # 120a-g
            found |= {m[1] + chr(c) for c in range(ord(m[2]), ord(m[3]) + 1)}
        elif m := re.match(r"(\d+)([a-h]{2,})$", number):                        # 6abc
            found |= {m[1] + letter for letter in m[2]}
        elif m := re.match(r"(\d+)(i{1,3}|iv|v|vi|\.\d|hinterhaus|hh)$", number):  # stairwell or rear building
            found.add(m[1])
    return found


# ---------------- 1. inputs ----------------
if os.path.exists(OUT):
    sys.exit(f"STOP: {OUT} already exists - not overwriting it")
for path, expected in EXPECTED_MD5.items():
    if md5(path) != expected:
        sys.exit(f"STOP: checksum of {path} differs from the accepted version")

apts = gpd.read_file(APTS, layer="apartments")
apts["id"] = apts["osm_element"] + "/" + apts["osm_id"].astype(str)

official = gpd.read_file(OFFICIAL)
official = official[official["typ"] == "Adresse"].copy()                         # without street and square midpoints
official["suffix"] = official["hnr_zusatz"].map(text)
official["hnr"] = official["hnr"].astype(int)
official["number"] = official["hnr"].astype(str) + official["suffix"]
official["key"] = list(zip(official["str_name"].map(street_key), official["number"].str.lower()))
points = official[official["qualitaet"] == "Qualitaet A"].reset_index(drop=True)
if points["adressid"].duplicated().any() or points.duplicated(["str_nr", "number", "plz"]).any():
    sys.exit("STOP: duplicate official addresses")

with open(LOOKUP, encoding="utf-8") as fh:
    recovered = json.load(fh)["addresses"]
exclusions = set(pd.read_csv(EXCLUSIONS)["building_id"])

with open(RESPONSE, encoding="utf-8") as fh:
    elements = json.load(fh)["elements"]
ways = {e["id"]: e["nodes"] for e in elements if e["type"] == "way"}
relations = {e["id"]: e["members"] for e in elements if e["type"] == "relation"}
osm_points = {e["id"]: e for e in elements if e["type"] == "node"
              and text(e.get("tags", {}).get("addr:street")) and text(e["tags"].get("addr:housenumber"))}

# ---------------- 2. official points strictly inside a building ----------------
polygons = apts.geometry.to_crs(official.crs).values                             # EPSG:25833, in memory only
rows, inside = shapely.STRtree(points.geometry.values).query(polygons, predicate="contains")
buildings_per_point = Counter(inside)
points_of_building = defaultdict(list)
for row, point in zip(rows, inside):
    if buildings_per_point[point] == 1:
        points_of_building[row].append(point)

# ---------------- 3. every OSM address with its building(s) ----------------
has_osm_address = set(recovered)
osm_addresses = defaultdict(set)                                  # (street, number) -> {(building, postcode)}
for building, street, number, postcode in zip(apts["id"], apts["addr:street"].map(text),
                                              apts["addr:housenumber"].map(text), apts["addr:postcode"].map(text)):
    if street or number:
        has_osm_address.add(building)
    if street and number:
        for n in osm_numbers(number):
            osm_addresses[street_key(street), n].add((building, postcode))

# OSM address points on the outline of, or inside, any apartment building (also of buildings with their own tag)
owners = defaultdict(set)
for building, element, osm_id in zip(apts["id"], apts["osm_element"], apts["osm_id"]):
    outline = [osm_id] if element == "way" else [m["ref"] for m in relations[osm_id]
                                                 if m["type"] == "way" and m["ref"] in ways]
    for node_id in (n for way in outline for n in ways[way] if n in osm_points):
        owners[node_id].add(building)
node_ids = list(osm_points)
node_tree = shapely.STRtree(shapely.points([(osm_points[n]["lon"], osm_points[n]["lat"]) for n in node_ids]))
for row, position in zip(*node_tree.query(apts.geometry.values, predicate="contains")):
    owners[node_ids[position]].add(apts["id"].iloc[row])
for node_id, buildings in owners.items():
    tags = osm_points[node_id]["tags"]
    for n in osm_numbers(text(tags["addr:housenumber"])):
        osm_addresses[street_key(text(tags["addr:street"])), n] |= {(b, text(tags.get("addr:postcode"))) for b in buildings}

# ---------------- 4. exclusions ----------------
# more than 1: the same street name and number exist several times in Berlin
streets_with_address = official.groupby("key")["str_nr"].nunique()
postcodes_of_building = {apts["id"].iloc[row]: {points["plz"].iloc[p] for p in found}
                         for row, found in points_of_building.items()}


def on_other_building(building, point):
    """True if OSM has this official address on another apartment building."""
    key, postcode = points["key"].iloc[point], points["plz"].iloc[point]
    for other, osm_postcode in osm_addresses.get(key, ()):
        if other == building:
            continue
        known = {osm_postcode} if osm_postcode else postcodes_of_building.get(other)
        if streets_with_address[key] == 1 or not known or postcode in known:
            return True
    return False


eligible = [row for row in points_of_building if apts["id"].iloc[row] not in has_osm_address]
accepted = {}
for row in eligible:
    building = apts["id"].iloc[row]
    if building not in exclusions and not any(on_other_building(building, p) for p in points_of_building[row]):
        accepted[building] = points_of_building[row]

# ---------------- 5. output ----------------
addresses = {}
for building in sorted(accepted, key=lambda b: (b.split("/")[0], int(b.split("/")[1]))):
    groups = defaultdict(list)
    for p in accepted[building]:
        groups[points["str_name"].iloc[p], points["plz"].iloc[p]].append(points.iloc[p])
    addresses[building] = [
        [street, postcode, [[a["number"], a["adressid"], a["hko_id"]]
                            for a in sorted(found, key=lambda a: (a["hnr"], a["suffix"].lower()))]]  # 2, 10, 10A
        for (street, postcode), found in sorted(groups.items())]

one = sum(len(found) == 1 for found in accepted.values())
counts = {"eligible_buildings": len(eligible), "excluded_buildings": len(eligible) - len(accepted),
          "accepted_buildings": len(accepted), "one_address": one, "several_addresses": len(accepted) - one,
          "accepted_addresses": sum(len(found) for found in accepted.values())}
print("Counts:", counts)
if counts != EXPECTED_COUNTS:
    sys.exit(f"STOP: counts differ from the approved result {EXPECTED_COUNTS} - nothing written")

header = {
    "description": "Official Berlin addresses (Quality A) of apartment buildings that have no OSM address. "
                   "For display only.",
    "source": "Adressen Berlin (WFS), Amt für Statistik Berlin-Brandenburg / Geoportal Berlin",
    "source_url": "https://gdi.berlin.de/services/wfs/adressen_berlin",
    "licence": "Datenlizenz Deutschland - Zero - Version 2.0",
    "source_revision": "2026-06-30",
    "downloaded": "2026-12-27",
    "source_md5": EXPECTED_MD5[OFFICIAL],
    "quality": "A",
    "matching": "address point strictly inside exactly one apartment building; "
                "no distance or nearest-neighbour matching",
    "apartments_md5": EXPECTED_MD5[APTS],
    "osm_lookup_md5": EXPECTED_MD5[LOOKUP],
    "counts": counts,
    "entry_format": "building: [[street, postcode, [[house number with suffix, adressid, hko_id], ...]], ...]",
}
# one building per line, sorted, so that the file is easy to read and compare
lines = [f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in addresses.items()]
content = json.dumps(header, indent=2, ensure_ascii=False)[:-2] + ',\n  "addresses": {\n' + ",\n".join(lines) + "\n  }\n}\n"
if json.loads(content) != {**header, "addresses": addresses}:
    sys.exit("STOP: output does not match the calculated addresses - nothing written")
with open(OUT, "x", encoding="utf-8", newline="\n") as fh:
    fh.write(content)
print(f"Written: {OUT} ({os.path.getsize(OUT):,} bytes, md5 {md5(OUT)})")
