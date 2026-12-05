"""
08_export_web_data.py
Export compact GeoJSON (EPSG:4326, 5 decimals ~1 m) for the web map and inject it into
scripts/webmap_template.html -> output/web/index.html (one standalone file, works from disk).

Layers: hexagons (median price/m2), HDB blocks (popup data), MRT lines, LRT lines,
        MRT stations, land (fallback basemap when OpenFreeMap tiles cannot load).
Run: & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\08_export_web_data.py
"""
import json
import sqlite3
from pathlib import Path

import pandas as pd
from osgeo import gdal, ogr

gdal.UseExceptions()
ROOT = Path(__file__).resolve().parents[1]
GPKG = str(ROOT / "data" / "processed" / "singapur.gpkg")
OUT = ROOT / "output" / "web"
OUT.mkdir(parents=True, exist_ok=True)
TMP = OUT / "_tmp"
TMP.mkdir(exist_ok=True)


def layer_geojson(layer, fields, simplify=None, where=None):
    dst = str(TMP / f"{layer}.geojson")
    opts = ["-f", "GeoJSON", "-t_srs", "EPSG:4326", "-lco", "COORDINATE_PRECISION=5", "-lco", "RFC7946=YES"]
    if fields:
        opts += ["-select", ",".join(fields)]
    if simplify:
        opts += ["-simplify", str(simplify)]  # tolerance in source units (metres, EPSG:3414)
    if where:
        opts += ["-where", where]
    gdal.VectorTranslate(dst, GPKG, options=opts + [layer])
    gj = json.loads(Path(dst).read_text(encoding="utf-8"))
    for f in gj["features"]:
        f.pop("id", None)
        if not fields:
            f["properties"] = {}
    return gj


data = {
    "hex": layer_geojson("hex_500m_price", ["n_tx", "median_psm", "median_dist_mrt_m", "median_lease_yrs"]),
    "mrt": layer_geojson("mrt_lines", ["ref"], simplify=5),
    "lrt": layer_geojson("lrt_lines", ["ref"], simplify=5),
    "stations": layer_geojson("mrt_stations", ["station"]),
    "land": layer_geojson("land", [], simplify=20),
}

# Blocks: lat/lon + popup attributes, joined with per-block price summary
with sqlite3.connect(GPKG) as con:
    b = pd.read_sql("SELECT address, town, PLN_AREA_N, lat, lon, mrt_STATION_NA, mrt_EXIT_CODE, "
                    "dist_mrt_m, dist_band FROM hdb_blocks", con)
s = pd.read_csv(ROOT / "data" / "processed" / "block_price_summary.csv")
b = b.merge(s, on="address", how="inner")
feats = []
for r in b.itertuples(index=False):
    feats.append({"type": "Feature",
                  "geometry": {"type": "Point", "coordinates": [round(r.lon, 5), round(r.lat, 5)]},
                  "properties": {"a": r.address.title(), "t": r.town.title(), "p": r.PLN_AREA_N.title(),
                                 "s": r.mrt_STATION_NA.replace(" MRT STATION", "").title(),
                                 "e": r.mrt_EXIT_CODE, "d": int(round(r.dist_mrt_m)), "b": r.dist_band,
                                 "n": int(r.n_tx), "m": int(round(r.median_psm)),
                                 "pr": int(round(r.median_price, -3)), "l": round(float(r.median_lease), 1),
                                 "f": r.main_flat_type.title()}})
data["blocks"] = {"type": "FeatureCollection", "features": feats}

# Model results for the side panel
ols = pd.read_csv(ROOT / "output" / "tables" / "ols_main_bands_mrt.csv").set_index("term")
data["premium"] = [{"band": k, "pct": round(ols.at[f"dist_band_{k}", "pct_effect"], 1),
                    "lo": round(ols.at[f"dist_band_{k}", "pct_ci_low"], 1),
                    "hi": round(ols.at[f"dist_band_{k}", "pct_ci_high"], 1)}
                   for k in ["0-300 m", "300-600 m", "600-1000 m"]]

payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
tpl = (ROOT / "scripts" / "webmap_template.html").read_text(encoding="utf-8")
html = tpl.replace("/*__DATA__*/null", payload.replace("</", "<\\/"))
(OUT / "index.html").write_text(html, encoding="utf-8")
for p in TMP.glob("*"):
    p.unlink()
TMP.rmdir()
print({k: len(v["features"]) for k, v in data.items() if isinstance(v, dict)})
print(f"index.html: {(OUT / 'index.html').stat().st_size / 1e6:.2f} MB")
