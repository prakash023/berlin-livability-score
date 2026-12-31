"""Prepare the web map for GitHub Pages: copy outputs/livability_berlin/web to an empty folder that becomes the website root.

No data is calculated or changed. The files are copied as they are, and apartments.geojson and berlin_boundary.geojson
must match the checksums in data_info.json. The local CARTO key file is never copied: a key is only written if the
environment variable CARTO_KEY is set, and it is never printed. Without it, the map shows its missing-key message.
A key is only accepted if CARTO delivers tiles for this website and refuses a request that names no website, which is how
CARTO treats every key with website restrictions (https://docs.carto.com/faqs/carto-basemaps).

Used by .github/workflows/deploy-pages.yml and for local tests (standard library only):
  python scripts/livability_berlin/prepare_site.py <empty output folder>
"""
import os
import sys
import json
import shutil
import hashlib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "outputs" / "livability_berlin" / "web"
KEY_FILE = "config/basemap.local.json"            # the file that main.js reads
NOT_PUBLISHED = {KEY_FILE, "config/basemap.local.example.json"}
REQUIRED = ["index.html", "css/layout.css", "css/map.css", "css/hexagons.css", "js/main.js", "js/map.js", "js/layers.js", "js/controls.js",
            "js/indicators.js", "js/hexagons.js", "js/texts.js", "js/errors.js", "config/indicators.json",
            "data/data_info.json", "data/apartments.geojson",
            "data/berlin_boundary.geojson", "data/recovered_addresses.json", "data/official_addresses.json",
            "data/hexagons.geojson", "data/hexagons_info.json"]
SITE = "https://prakash023.github.io/"
TILE = "https://basemaps.cartocdn.com/rastertiles/light_all/10/550/335.png"      # a tile of Berlin


def request_tile(key="", website=None):
    """HTTP status and content of the test tile. Only this website may be named, otherwise no Referer is sent."""
    url = TILE + (f"?key={urllib.parse.quote(key)}" if key else "")
    request = urllib.request.Request(url, headers={"Referer": website} if website else {})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except OSError:
        sys.exit("STOP: CARTO could not be reached to check the key")


def check_key(key):
    """Stop unless the key works for this website and has website restrictions."""
    notice = request_tile()[1]                    # without a valid key, CARTO sends a notice image with status 200
    status, tile = request_tile(key, SITE)
    if status != 200 or tile == notice:
        sys.exit(f"STOP: CARTO does not accept the key for {SITE} (status {status})")
    status = request_tile(key)[0]
    if status != 403:                             # a restricted key is always refused if no website is named
        sys.exit(f"STOP: the CARTO key has no confirmed website restriction (status {status}); restrict it to prakash023.github.io")


if len(sys.argv) != 2:
    sys.exit("Usage: python prepare_site.py <empty output folder>")
site = Path(sys.argv[1]).resolve()
if site.exists() and any(site.iterdir()):
    sys.exit(f"STOP: {site} is not empty")

missing = [name for name in REQUIRED if not (WEB / name).is_file()]
if missing:
    sys.exit(f"STOP: missing files: {', '.join(missing)}")
info = json.loads((WEB / "data" / "data_info.json").read_text(encoding="utf-8"))
for name, expected in info["files"].items():
    if hashlib.md5((WEB / "data" / name).read_bytes()).hexdigest() != expected["md5"]:
        sys.exit(f"STOP: checksum of {name} differs from data_info.json")

for name in REQUIRED:
    (site / name).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(WEB / name, site / name)
others = {p.relative_to(WEB).as_posix() for p in WEB.rglob("*") if p.is_file()} - set(REQUIRED) - NOT_PUBLISHED
if others:
    sys.exit(f"STOP: files not listed in REQUIRED: {', '.join(sorted(others))}")

key = os.environ.get("CARTO_KEY", "").strip()
if key:
    check_key(key)
    (site / KEY_FILE).write_text(json.dumps({"carto_key": key}), encoding="utf-8")

size = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
print(f"Site ready: {len(REQUIRED)} files, {size / 1e6:.1f} MB, {info['feature_count']:,} buildings, checksums correct")
print("Background map: key set, works for this website and has website restrictions" if key else "Background map: no key, the map will show its missing-key message")
