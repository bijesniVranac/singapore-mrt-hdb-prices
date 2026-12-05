"""
04_analysis.py
Phase 5: how much more per m2 do HDB flats near MRT exits sell for?

1. Medians of price per m2 by distance band and flat type.
2. OLS (hedonic price model):
       log(price_psm) ~ distance band + remaining lease (+ squared) + flat type + storey
                        + planning area FE + month FE
   Standard errors are cluster-robust by block (address): transactions in the same block
   are not independent observations.
3. Robustness: (a) continuous distance (per 100 m), (b) LRT counted as rail access,
   (c) without IQR outliers, (d) 4 ROOM flats only.

Coefficient b on a dummy in a log model -> premium in % = (exp(b) - 1) * 100.
This is an ASSOCIATION (correlation) conditional on controls, not proof of causation.

Inputs : data/processed/hdb_transactions_clean.csv, data/processed/singapur.gpkg (layer hdb_blocks)
Outputs: output/tables/*.csv, data/processed/analysis_report.json
Run    : & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\04_analysis.py
"""
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
TAB = ROOT / "output" / "tables"
TAB.mkdir(parents=True, exist_ok=True)
BANDS = ["0-300 m", "300-600 m", "600-1000 m", ">1000 m"]
REF_BAND = ">1000 m"

# ---------- data ----------
with sqlite3.connect(PROC / "singapur.gpkg") as con:
    blocks = pd.read_sql("SELECT address, PLN_AREA_N AS planning_area, REGION_N AS region, "
                         "mrt_STATION_NA AS mrt_station, dist_mrt_m, dist_lrt_m, dist_band FROM hdb_blocks", con)
tx = pd.read_csv(PROC / "hdb_transactions_clean.csv")
df = tx.merge(blocks, on="address", how="inner", validate="many_to_one")
assert len(df) == len(tx), "some transactions have no geocoded block"
df["log_psm"] = np.log(df["price_psm"])


def band(d):
    return np.select([d <= 300, d <= 600, d <= 1000], BANDS[:3], BANDS[3])


df["dist_rail_m"] = df[["dist_mrt_m", "dist_lrt_m"]].min(axis=1)
df["rail_band"] = band(df["dist_rail_m"])

# ---------- 1. medians ----------
med = (df.groupby(["dist_band", "flat_type"])["price_psm"].agg(n="size", median_psm="median")
         .reset_index())
med_all = df.groupby("dist_band")["price_psm"].agg(n="size", median_psm="median").reindex(BANDS).reset_index()
med_all["flat_type"] = "ALL"
med = pd.concat([med_all, med])[["dist_band", "flat_type", "n", "median_psm"]]
med["median_psm"] = med["median_psm"].round(0)
med.to_csv(TAB / "median_psm_by_band_flat_type.csv", index=False)
pivot = med.pivot(index="flat_type", columns="dist_band", values="median_psm")[BANDS]
pivot.to_csv(TAB / "median_psm_pivot.csv")

# Composition by band: explains the raw (unadjusted) pattern
comp = df.groupby("dist_band").agg(median_lease=("remaining_lease_years", "median"),
                                   share_4room_plus=("flat_type", lambda s: s.isin(["4 ROOM", "5 ROOM", "EXECUTIVE", "MULTI-GENERATION"]).mean()),
                                   median_storey=("storey_mid", "median")).reindex(BANDS).round(2)
comp.to_csv(TAB / "band_composition.csv")


# ---------- 2. OLS with cluster-robust SE ----------
def ols(data, terms_num, terms_cat, cluster="address", ref=None):
    """Return coefficient table. terms_cat: {column: reference level}."""
    X = [pd.Series(1.0, index=data.index, name="const")]
    for t in terms_num:
        X.append(data[t].astype(float).rename(t))
    for c, r in terms_cat.items():
        d = pd.get_dummies(data[c].astype(str), prefix=c, dtype=float)
        d = d.drop(columns=f"{c}_{r}")
        X.append(d)
    X = pd.concat(X, axis=1)
    y = data["log_psm"].to_numpy()
    Xm = X.to_numpy()
    XtX_inv = np.linalg.pinv(Xm.T @ Xm)
    beta = XtX_inv @ Xm.T @ y
    resid = y - Xm @ beta
    # cluster-robust (CR1) sandwich
    g = data[cluster].to_numpy()
    order = np.argsort(g, kind="stable")
    gs, Xs, es = g[order], Xm[order], resid[order]
    cuts = np.flatnonzero(gs[1:] != gs[:-1]) + 1
    meat = np.zeros((Xm.shape[1], Xm.shape[1]))
    for Xg, eg in zip(np.split(Xs, cuts), np.split(es, cuts)):
        s = Xg.T @ eg
        meat += np.outer(s, s)
    n, k, G = len(y), Xm.shape[1], len(cuts) + 1
    V = XtX_inv @ meat @ XtX_inv * (G / (G - 1)) * ((n - 1) / (n - k))
    se = np.sqrt(np.diag(V))
    r2 = 1 - (resid @ resid) / ((y - y.mean()) @ (y - y.mean()))
    out = pd.DataFrame({"term": X.columns, "coef": beta, "se": se})
    out["t"] = out["coef"] / out["se"]
    out["ci_low"] = out["coef"] - 1.96 * out["se"]
    out["ci_high"] = out["coef"] + 1.96 * out["se"]
    out["pct_effect"] = (np.exp(out["coef"]) - 1) * 100
    out["pct_ci_low"] = (np.exp(out["ci_low"]) - 1) * 100
    out["pct_ci_high"] = (np.exp(out["ci_high"]) - 1) * 100
    return out, {"n": int(n), "k": int(k), "clusters": int(G), "r2": round(float(r2), 4)}


df["lease_sq"] = df["remaining_lease_years"] ** 2
CTRL_NUM = ["remaining_lease_years", "lease_sq", "storey_mid"]
CTRL_CAT = {"flat_type": "4 ROOM", "planning_area": df["planning_area"].mode()[0], "month": df["month"].min()}

report = {"n_transactions": len(df)}
models = {}

# Main model: distance bands, MRT only
m, info = ols(df, CTRL_NUM, {"dist_band": REF_BAND, **CTRL_CAT})
models["main_bands_mrt"] = (m, info)

# (a) continuous distance, per 100 m, capped at 2000 m
df["dist100"] = df["dist_mrt_m"].clip(upper=2000) / 100
models["continuous_per_100m"] = ols(df, ["dist100"] + CTRL_NUM, CTRL_CAT)
# (b) LRT counts as rail access
models["bands_rail_incl_lrt"] = ols(df, CTRL_NUM, {"rail_band": REF_BAND, **CTRL_CAT})
# (c) without outliers
d2 = df[df["psm_outlier"] == 0]
models["bands_no_outliers"] = ols(d2, CTRL_NUM, {"dist_band": REF_BAND, **CTRL_CAT})
# (d) 4 ROOM only
d4 = df[df["flat_type"] == "4 ROOM"]
models["bands_4room_only"] = ols(d4, CTRL_NUM, {"dist_band": REF_BAND,
                                                "planning_area": CTRL_CAT["planning_area"],
                                                "month": CTRL_CAT["month"]})
# (e) without planning-area FE (shows how much location confounds the raw gap)
models["bands_no_location_fe"] = ols(df, CTRL_NUM, {"dist_band": REF_BAND, "flat_type": "4 ROOM",
                                                    "month": CTRL_CAT["month"]})

summary = []
for name, (tab, info) in models.items():
    tab.to_csv(TAB / f"ols_{name}.csv", index=False)
    key = tab[tab["term"].str.startswith(("dist_band_", "rail_band_", "dist100", "remaining_lease_years", "storey_mid"))]
    for _, r in key.iterrows():
        summary.append({"model": name, **info, "term": r["term"], "coef": round(r["coef"], 5),
                        "se": round(r["se"], 5), "pct_effect": round(r["pct_effect"], 2),
                        "pct_ci_low": round(r["pct_ci_low"], 2), "pct_ci_high": round(r["pct_ci_high"], 2)})
summ = pd.DataFrame(summary)
summ.to_csv(TAB / "ols_summary_key_terms.csv", index=False)

# Per-block table for maps / web map
blk = (df.groupby("address").agg(n_tx=("price_psm", "size"), median_psm=("price_psm", "median"),
                                 median_price=("resale_price", "median"),
                                 median_lease=("remaining_lease_years", "median"),
                                 main_flat_type=("flat_type", lambda s: s.mode()[0]))
         .round(1).reset_index())
blk.to_csv(PROC / "block_price_summary.csv", index=False)

report["medians_all"] = med_all.set_index("dist_band")["median_psm"].round(0).to_dict()
report["composition"] = comp.reset_index().to_dict(orient="records")
report["models"] = {k: v[1] for k, v in models.items()}
(PROC / "analysis_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

pd.set_option("display.width", 200)
print(pivot, "\n")
print(comp, "\n")
print(summ.to_string(index=False))
