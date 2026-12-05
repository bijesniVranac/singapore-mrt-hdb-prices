"""
03_geocode_onemap.py
Phase 3: geocode UNIQUE HDB addresses (block + street) with the OneMap Search API.

- Reads credentials from the project's .env file (ONEMAP_EMAIL, ONEMAP_PASSWORD). They are never printed.
- Caches every answer in data/processed/geocode_cache.jsonl, so the script can be stopped
  (Ctrl+C) and started again without repeating requests.
- Waits between requests (OneMap allows ~250 requests/minute).

Usage (QGIS Python, standard library only):
    & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\03_geocode_onemap.py --test   # 5 addresses
    & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\03_geocode_onemap.py          # all

Output: data/processed/geocoded_addresses.csv (address, X, Y in EPSG:3414, lat, lon, postal, match_type)
"""
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
CACHE = PROC / "geocode_cache.jsonl"
UA = "gis-portfolio-client/1.0"
PAUSE = 0.3  # seconds between requests

ABBR = {
    "AVE": "AVENUE", "ST": "STREET", "RD": "ROAD", "DR": "DRIVE", "CRES": "CRESCENT",
    "NTH": "NORTH", "STH": "SOUTH", "CTRL": "CENTRAL", "UPP": "UPPER", "C'WEALTH": "COMMONWEALTH",
    "BT": "BUKIT", "JLN": "JALAN", "KG": "KAMPONG", "LOR": "LORONG", "TG": "TANJONG",
    "PK": "PARK", "CL": "CLOSE", "PL": "PLACE", "TER": "TERRACE", "HTS": "HEIGHTS",
    "GDNS": "GARDENS", "MKT": "MARKET", "CTR": "CENTRE", "CT": "COURT", "SQ": "SQUARE",
}


def read_env():
    env = {}
    p = ROOT / ".env"
    if not p.exists():
        sys.exit("ERROR: .env not found in project folder.")
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("ONEMAP_EMAIL", "ONEMAP_PASSWORD"):
        if not env.get(k):
            sys.exit(f"ERROR: {k} missing in .env")
    return env


def get_token(env):
    body = json.dumps({"email": env["ONEMAP_EMAIL"], "password": env["ONEMAP_PASSWORD"]}).encode()
    req = urllib.request.Request("https://www.onemap.gov.sg/api/auth/post/getToken", data=body,
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        sys.exit(f"ERROR getting token: HTTP {e.code} {e.read().decode()[:200]}")


def search(query, token):
    url = ("https://www.onemap.gov.sg/api/common/elastic/search?"
           + urllib.parse.urlencode({"searchVal": query, "returnGeom": "Y", "getAddrDetails": "Y", "pageNum": 1}))
    req = urllib.request.Request(url, headers={"Authorization": token, "User-Agent": UA})
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r).get("results", [])
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(5 * (i + 1))
                continue
            raise
        except urllib.error.URLError:
            time.sleep(5 * (i + 1))
    return []


def expand(street):
    return " ".join(ABBR.get(w, w) for w in street.split())


def pick(results, block, street):
    """Prefer a result with the same block number and road name; then same block; else none."""
    same_blk = [r for r in results if r.get("BLK_NO", "").upper() == block.upper()]
    full = expand(street)
    exact = [r for r in same_blk if r.get("ROAD_NAME", "").upper() in (street, full)]
    if exact:
        return exact[0], "block+road"
    if same_blk:
        return same_blk[0], "block_only"
    return None, "not_found"


def main():
    test = "--test" in sys.argv
    env = read_env()
    token = get_token(env)
    print("Token OK.")

    with (PROC / "unique_addresses.csv").open(encoding="utf-8") as f:
        addrs = list(csv.DictReader(f))
    if test:
        addrs = addrs[:5]

    cache = {}
    if CACHE.exists():
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            cache[rec["address"]] = rec
    todo = [a for a in addrs if a["address"] not in cache]
    print(f"{len(addrs)} addresses, {len(addrs) - len(todo)} already cached, {len(todo)} to query.")

    t0 = time.time()
    with CACHE.open("a", encoding="utf-8") as cf:
        for i, a in enumerate(todo, 1):
            blk, st = a["block"], a["street_name"]
            res, how = pick(search(f"{blk} {st}", token), blk, st)
            time.sleep(PAUSE)
            if res is None:  # second try with expanded abbreviations
                res, how = pick(search(f"{blk} {expand(st)}", token), blk, st)
                time.sleep(PAUSE)
            rec = {"address": a["address"], "match_type": how}
            if res:
                rec.update({"X": float(res["X"]), "Y": float(res["Y"]),
                            "lat": float(res["LATITUDE"]), "lon": float(res["LONGITUDE"]),
                            "postal": res.get("POSTAL", ""), "onemap_address": res.get("ADDRESS", "")})
            cf.write(json.dumps(rec) + "\n")
            cf.flush()
            cache[a["address"]] = rec
            if i % 200 == 0 or i == len(todo):
                rate = i / (time.time() - t0)
                print(f"  {i}/{len(todo)}  (~{(len(todo) - i) / rate / 60:.0f} min left)")

    # Write final table
    fields = ["address", "block", "street_name", "town", "n_transactions",
              "X", "Y", "lat", "lon", "postal", "onemap_address", "match_type"]
    counts = {}
    with (PROC / "geocoded_addresses.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for a in addrs:
            rec = cache.get(a["address"], {"match_type": "not_found"})
            counts[rec["match_type"]] = counts.get(rec["match_type"], 0) + 1
            w.writerow({**a, **{k: rec.get(k, "") for k in fields if k not in a}})
    print("\nMatch summary:", counts)
    nf = counts.get("not_found", 0)
    print(f"Not found: {nf} of {len(addrs)} ({100 * nf / len(addrs):.2f} %)")
    print("Done. Tell Claude the summary above.")


if __name__ == "__main__":
    main()
