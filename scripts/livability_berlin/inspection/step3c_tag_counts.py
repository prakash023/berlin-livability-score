import requests, time
import sys; URL = sys.argv[1] if len(sys.argv) > 1 else "https://overpass-api.de/api/interpreter"
HEAD = {"User-Agent": "osm-livability-coursework/1.0"}
AREA = 3600000000 + 62422   # Berlin relation 62422 as an Overpass area

def count(filter_):
    q = f"[out:json][timeout:300];area({AREA})->.berlin;nwr{filter_}(area.berlin);out count;"
    for attempt in range(4):
        try:
            r = requests.post(URL, data={"data": q}, headers=HEAD, timeout=400)
            if r.status_code == 200:
                d = r.json(); return d["elements"][0]["tags"], d["osm3s"].get("timestamp_osm_base")
            print(f"    HTTP {r.status_code}, retrying...")
        except requests.RequestException as e:
            print("    error", type(e).__name__, "retrying...")
        time.sleep(20 * (attempt + 1))
    raise RuntimeError("Overpass failed for " + filter_)

rows = [("terrace", '["building"="terrace"]'),
        ("dormitory", '["building"="dormitory"]'), ("yes", '["building"="yes"]'),
        ("residential + levels", '["building"="residential"]["building:levels"]'),
        ("yes + levels", '["building"="yes"]["building:levels"]'),
        ("any + building:use=resid.", '["building"]["building:use"~"residential|apartments"]')]
print(f"{'building=':28s}{'total':>9s}{'ways':>9s}{'relations':>11s}{'nodes':>8s}")
for name, f in rows:
    c, ts = count(f)
    print(f"  {name:26s}{int(c['total']):9,d}{int(c['ways']):9,d}{int(c['relations']):11,d}{int(c['nodes']):8,d}", flush=True)
    time.sleep(5)
print("OSM data timestamp:", ts)
