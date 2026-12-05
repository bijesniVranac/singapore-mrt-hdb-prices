"""
05_download_osm_rail.py
Download MRT/LRT route geometry for Singapore from OpenStreetMap (Overpass API, ODbL).
Output: data/raw/osm_rail_routes.geojson (one LineString/MultiLineString per route relation,
        with name, ref, colour, route type).
Run: & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\05_download_osm_rail.py
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "osm_rail_routes.geojson"
BBOX = "1.15,103.55,1.48,104.10"  # south, west, north, east
QUERY = f"""
[out:json][timeout:120];
relation["type"="route"]["route"~"^(subway|light_rail|monorail)$"]({BBOX});
out geom;
"""

ENDPOINTS = ["https://overpass-api.de/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter",
             "https://overpass.private.coffee/api/interpreter"]
data = None
for attempt in range(2):
    for url in ENDPOINTS:  # public Overpass servers are often busy: try mirrors
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": QUERY}).encode(),
                                         headers={"User-Agent": "gis-portfolio-client/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.load(r)
            print(f"OK from {url}")
            break
        except Exception as e:
            print(f"  {url} failed: {e}")
            time.sleep(10)
    if data:
        break
if data is None:
    raise SystemExit("All Overpass endpoints failed, try again later.")

feats = []
for rel in data["elements"]:
    lines = [[[p["lon"], p["lat"]] for p in m["geometry"]]
             for m in rel.get("members", []) if m["type"] == "way" and m.get("geometry")]
    if not lines:
        continue
    t = rel.get("tags", {})
    feats.append({"type": "Feature",
                  "geometry": {"type": "MultiLineString", "coordinates": lines},
                  "properties": {"osm_id": rel["id"], "name": t.get("name", ""), "ref": t.get("ref", ""),
                                 "route": t.get("route", ""), "colour": t.get("colour", ""),
                                 "network": t.get("network", ""), "operator": t.get("operator", "")}})

OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
print(f"{len(feats)} route relations -> {OUT.name}")
for f in feats:
    p = f["properties"]
    print(f"  {p['route']:10} {p['ref']:6} {p['colour']:8} {p['name'][:60]}")
