"""
02_prepare_transactions.py
Phase 2: clean HDB resale transactions and build the list of unique addresses to geocode.

Input : data/raw/hdb_resale_2017_onwards.csv
Output: data/processed/hdb_transactions_clean.csv   (one row per transaction, analysis window only)
        data/processed/unique_addresses.csv         (one row per block + street, for geocoding)
        data/processed/prep_report.json             (quality-check numbers)

Run with the QGIS Python (has pandas):
    & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\02_prepare_transactions.py
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "hdb_resale_2017_onwards.csv"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

START, END = "2024-12", "2026-11"  # last 24 complete months (2026-12 is still partial)

rep = {}
df = pd.read_csv(RAW, dtype=str)
rep["rows_raw"] = len(df)

# 1. Analysis window
df = df[(df["month"] >= START) & (df["month"] <= END)].copy()
rep["window"] = f"{START}..{END}"
rep["rows_in_window"] = len(df)

# 2. Types
df["floor_area_sqm"] = pd.to_numeric(df["floor_area_sqm"], errors="coerce")
df["resale_price"] = pd.to_numeric(df["resale_price"], errors="coerce")
df["lease_commence_date"] = pd.to_numeric(df["lease_commence_date"], errors="coerce")

# 3. Missing values per column (before cleaning)
rep["missing_per_column"] = {c: int(n) for c, n in df.isna().sum().items() if n}
for c in ["block", "street_name", "flat_type", "town"]:
    df[c] = df[c].str.strip().str.upper()

# 4. Remaining lease in years: "61 years 04 months" -> 61.33
def lease_years(s):
    if not isinstance(s, str):
        return None
    y = re.search(r"(\d+)\s*year", s)
    m = re.search(r"(\d+)\s*month", s)
    if not y:
        return None
    return int(y.group(1)) + (int(m.group(1)) / 12 if m else 0)

df["remaining_lease_years"] = df["remaining_lease"].map(lease_years)
# Fallback: 99-year lease minus age at sale
miss = df["remaining_lease_years"].isna()
sale_year = df["month"].str[:4].astype(int) + (df["month"].str[5:7].astype(int) - 1) / 12
df.loc[miss, "remaining_lease_years"] = 99 - (sale_year[miss] - df.loc[miss, "lease_commence_date"])
rep["remaining_lease_fallback_used"] = int(miss.sum())
df["remaining_lease_years"] = df["remaining_lease_years"].round(2)

# 5. Price per m2 and helper fields
df["price_psm"] = (df["resale_price"] / df["floor_area_sqm"]).round(1)
lo_hi = df["storey_range"].str.extract(r"(\d+)\s*TO\s*(\d+)").astype(float)
df["storey_mid"] = lo_hi.mean(axis=1)
df["address"] = df["block"] + " " + df["street_name"]

# 6. Drop rows unusable for analysis
before = len(df)
df = df.dropna(subset=["price_psm", "remaining_lease_years", "block", "street_name"])
df = df[(df["floor_area_sqm"] > 0) & (df["resale_price"] > 0)]
rep["rows_dropped_invalid"] = before - len(df)

# 7. Exact duplicates: reported, NOT removed. Two identical flats in one block can
#    legitimately sell for the same price in the same month; HDB data has no unique ID.
rep["exact_duplicate_rows"] = int(df.duplicated().sum())

# 8. Outliers in price_psm (IQR rule): flagged only, kept for the median-based analysis
q1, q3 = df["price_psm"].quantile([0.25, 0.75])
iqr = q3 - q1
df["psm_outlier"] = ((df["price_psm"] < q1 - 1.5 * iqr) | (df["price_psm"] > q3 + 1.5 * iqr)).astype(int)
rep["psm_outliers_flagged"] = int(df["psm_outlier"].sum())

rep["rows_clean"] = len(df)
rep["price_psm_summary"] = {k: round(float(v), 1) for k, v in df["price_psm"].describe().items()}
rep["flat_type_counts"] = df["flat_type"].value_counts().to_dict()
rep["towns"] = int(df["town"].nunique())

cols = ["month", "town", "flat_type", "flat_model", "block", "street_name", "address",
        "storey_range", "storey_mid", "floor_area_sqm", "lease_commence_date",
        "remaining_lease_years", "resale_price", "price_psm", "psm_outlier"]
df[cols].to_csv(OUT / "hdb_transactions_clean.csv", index=False)

addr = (df.groupby(["address", "block", "street_name", "town"], as_index=False)
          .agg(n_transactions=("price_psm", "size")))
rep["unique_addresses"] = len(addr)
rep["addresses_in_multiple_towns"] = int(addr["address"].duplicated().sum())
addr.to_csv(OUT / "unique_addresses.csv", index=False)

(OUT / "prep_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
print(json.dumps(rep, indent=2))
