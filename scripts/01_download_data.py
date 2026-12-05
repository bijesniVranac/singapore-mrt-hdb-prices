"""
01_download_data.py
Download raw data for the Singapore MRT vs HDB resale price project.

Sources (data.gov.sg, Singapore Open Data Licence v1.0):
  - HDB resale flat prices (Jan 2017 onwards)       d_8b84c4ee58e3cfc0ece0d773c8ca6abc  (CSV)
  - LTA MRT Station Exit                            d_b39d3a0871985372d7e1637193335da5  (GeoJSON)
  - URA Master Plan 2019 Planning Area (No Sea)     d_4765db0e87b9c86336792efe8a1f7a66  (GeoJSON)

Uses only the Python standard library. Run with any Python 3.9+:
    python scripts\01_download_data.py
Files land in data\raw\ and a download log is appended to data\raw\download_log.csv.
"""
import csv
import datetime as dt
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "gis-portfolio-client/1.0"}
POLL = "https://api-open.data.gov.sg/v1/public/api/datasets/{id}/poll-download"

DATASETS = [
    ("d_8b84c4ee58e3cfc0ece0d773c8ca6abc", "hdb_resale_2017_onwards.csv"),
    ("d_b39d3a0871985372d7e1637193335da5", "lta_mrt_station_exits.geojson"),
    ("d_4765db0e87b9c86336792efe8a1f7a66", "ura_mp2019_planning_areas.geojson"),
]


def get_json(url, tries=6):
    """GET JSON with retry: data.gov.sg has a strict anonymous rate limit."""
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 12 * (i + 1)
                print(f"  rate limited, waiting {wait} s ...")
                time.sleep(wait)
                continue
            raise
    raise RuntimeError(f"Gave up after {tries} tries: {url}")


def download(dataset_id, filename):
    target = RAW / filename
    if target.exists() and target.stat().st_size > 0:
        print(f"[skip] {filename} already exists ({target.stat().st_size/1e6:.1f} MB)")
        return target
    print(f"[poll] {dataset_id}")
    while True:
        resp = get_json(POLL.format(id=dataset_id))
        url = (resp.get("data") or {}).get("url")
        if url:
            break
        print("  file is being prepared, waiting 5 s ...")
        time.sleep(5)
    print(f"[get ] {filename}")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
        target.write_bytes(r.read())
    print(f"[ok  ] {filename}: {target.stat().st_size/1e6:.1f} MB")
    return target


def main():
    log = RAW / "download_log.csv"
    new_log = not log.exists()
    with log.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_log:
            w.writerow(["downloaded_at", "dataset_id", "file", "bytes"])
        for ds_id, name in DATASETS:
            p = download(ds_id, name)
            w.writerow([dt.datetime.now().isoformat(timespec="seconds"), ds_id, name, p.stat().st_size])
            time.sleep(12)  # stay under the anonymous rate limit

    # Quick sanity check of the HDB file
    with (RAW / "hdb_resale_2017_onwards.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    months = sorted({r["month"] for r in rows})
    print(f"\nHDB rows: {len(rows):,} | months {months[0]} .. {months[-1]}")
    for name in ("lta_mrt_station_exits.geojson", "ura_mp2019_planning_areas.geojson"):
        gj = json.loads((RAW / name).read_text(encoding="utf-8"))
        print(f"{name}: {len(gj['features'])} features")
    print("\nDone. Tell Claude the numbers above.")


if __name__ == "__main__":
    main()
