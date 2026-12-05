"""
06_hexbin.py
Aggregate HDB transactions into a hexagonal grid (pointy-top hexagons, 500 m flat-to-flat,
area ~0.22 km2) and compute the median price per m2 per hexagon.

Why a hex grid: equal-area cells remove the "big polygon dominates the map" problem of
choropleths by planning area, and hexagons have the same distance to all 6 neighbours.
Hexagons with fewer than MIN_TX transactions are dropped (median not reliable).

Input : data/processed/transactions_xy.csv  (X, Y in EPSG:3414)
Output: data/processed/hex_500m_price.geojson (EPSG:3414)
Run   : & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\06_hexbin.py
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
WIDTH = 500.0                 # flat-to-flat distance in metres
R = WIDTH / math.sqrt(3)      # circumradius
MIN_TX = 10

df = pd.read_csv(PROC / "transactions_xy.csv", usecols=["X", "Y", "price_psm", "dist_mrt_m", "remaining_lease_years"])

# Point -> axial hex coordinates (q, r), with cube rounding
x, y = df["X"].to_numpy(), df["Y"].to_numpy()
qf = (math.sqrt(3) / 3 * x - y / 3) / R
rf = (2 / 3 * y) / R
sf = -qf - rf
q, r, s = np.round(qf), np.round(rf), np.round(sf)
dq, dr, ds = np.abs(q - qf), np.abs(r - rf), np.abs(s - sf)
fix_q = (dq > dr) & (dq > ds)
fix_r = ~fix_q & (dr > ds)
q = np.where(fix_q, -r - s, q)
r = np.where(fix_r, -q - s, r)
df["q"], df["r"] = q.astype(int), r.astype(int)

agg = (df.groupby(["q", "r"]).agg(n_tx=("price_psm", "size"), median_psm=("price_psm", "median"),
                                  median_dist_mrt=("dist_mrt_m", "median"),
                                  median_lease=("remaining_lease_years", "median"))
         .reset_index())
agg = agg[agg["n_tx"] >= MIN_TX]

feats = []
for i, row in enumerate(agg.itertuples(index=False), 1):
    cx = R * math.sqrt(3) * (row.q + row.r / 2)
    cy = R * 1.5 * row.r
    ring = [[cx + R * math.cos(math.radians(60 * k - 30)), cy + R * math.sin(math.radians(60 * k - 30))]
            for k in range(6)]
    ring.append(ring[0])
    feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                  "properties": {"hex_id": i, "n_tx": int(row.n_tx), "median_psm": round(float(row.median_psm)),
                                 "median_dist_mrt_m": round(float(row.median_dist_mrt)),
                                 "median_lease_yrs": round(float(row.median_lease), 1)}})

gj = {"type": "FeatureCollection",
      "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::3414"}},
      "features": feats}
(PROC / "hex_500m_price.geojson").write_text(json.dumps(gj), encoding="utf-8")
v = agg["median_psm"]
print(f"{len(feats)} hexagons with >= {MIN_TX} transactions "
      f"(covering {agg['n_tx'].sum():,} of {len(df):,} transactions)")
print("median_psm quintiles:", [round(v.quantile(p)) for p in (0, .2, .4, .6, .8, 1)])
