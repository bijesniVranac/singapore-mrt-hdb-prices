# Does living near an MRT station raise HDB resale prices in Singapore?

**HDB flats within 300 m of an MRT exit sell for about 18% more per m² than comparable flats more than 1 km away.** The premium falls steadily with distance: about 1.3% less per m² for every extra 100 m.

![Final map](output/singapore_mrt_hdb_A3.png)

- Final map: [`output/singapore_mrt_hdb_A3.pdf`](output/singapore_mrt_hdb_A3.pdf) (A3, 300 dpi) and [`.png`](output/singapore_mrt_hdb_A3.png)
- **Interactive web map (live): https://bijesnivranac.github.io/singapore-mrt-hdb-prices/output/web/** (MapLibre + OpenFreeMap, popup for every HDB block, address search; source: [`output/web/index.html`](output/web/index.html))

## 1. Problem

Singapore's public housing (HDB) resale market is large and well documented, and the MRT network is still expanding. Buyers and planners both ask: **how much more is a flat worth when it is close to an MRT station**, once flat type, remaining lease and location are taken into account?

- **H1:** flats within 300 m of an MRT exit have a higher price per m² than comparable flats further away, and the premium decreases with distance.
- **H0:** after controlling for flat type, remaining lease, floor, planning area and month of sale, distance to MRT has no effect.

## 2. Data

| Dataset | Source | Licence |
|---|---|---|
| HDB resale flat prices, Jan 2017 onwards (246,395 transactions) | HDB via data.gov.sg | Singapore Open Data Licence v1.0 |
| MRT/LRT station exits (613 exits, 188 stations) | LTA via data.gov.sg | Singapore Open Data Licence v1.0 |
| Master Plan 2019 planning areas (55) | URA via data.gov.sg | Singapore Open Data Licence v1.0 |
| Geocoding of block addresses | OneMap Search API (SLA), free account | OneMap Terms of Use |
| MRT/LRT lines | OpenStreetMap (Overpass API) | ODbL 1.0 |
| Locator map | Natural Earth 1:50m countries | Public domain |
| Web basemap | OpenFreeMap / OpenMapTiles | ODbL / free use |

All data were downloaded on 5 Dec 2026. Full details, dataset IDs and a processing log are in [`data/raw/IZVORI.md`](data/raw/IZVORI.md).

## 3. Methods

All analysis is done in **EPSG:3414 (SVY21 / Singapore TM)**, so distances are in metres.

1. **Preparation** ([`02_prepare_transactions.py`](scripts/02_prepare_transactions.py)). Keep the last 24 complete months, Dec 2024 to Nov 2026 (51,097 sales), to limit the effect of inflation. Compute price per m² and remaining lease in years. Quality checks: no missing values or invalid rows. 24 exact duplicates were kept, because HDB data has no transaction ID and identical flats can sell at the same price in the same month. 3,416 IQR outliers were flagged and kept.
2. **Geocoding** ([`03_geocode_onemap.py`](scripts/03_geocode_onemap.py)). Only the **9,235 unique addresses** (block + street) are geocoded, not the 51k sales. Results are cached and requests paused. **0 addresses were not found.** 23 matched on block number only ("ST. GEORGE'S" = "SAINT GEORGE'S") and were checked by hand.
3. **Distance** (QGIS). *Join Attributes by Nearest* from each block to the nearest MRT exit (straight-line). LRT exits are kept separately for a robustness check. Bands: 0–300, 300–600, 600–1000 and >1000 m. Planning area is added with *Join Attributes by Location*.
4. **Analysis** ([`04_analysis.py`](scripts/04_analysis.py)). Medians by band and flat type, then a hedonic **OLS regression**:
   `log(price per m²) ~ distance band + remaining lease + lease² + floor + flat type + planning area FE + month FE`.
   Standard errors are cluster-robust by block (9,235 clusters). A coefficient *b* is a premium of (eᵇ − 1) × 100%.
5. **Mapping**. Sales are aggregated into 500 m hexagons ([`06_hexbin.py`](scripts/06_hexbin.py), at least 10 sales per hexagon, 647 hexagons). Viridis classes are based on quintiles. The A3 layout is made in QGIS, and the web map in MapLibre ([`08_export_web_data.py`](scripts/08_export_web_data.py)).

## 4. Results

**Raw medians (SGD per m²)**

| Distance to MRT exit | Sales | All flats | 4-room |
|---|---:|---:|---:|
| 0–300 m | 7,721 | 7,188 | 8,206 |
| 300–600 m | 15,501 | 6,418 | 6,586 |
| 600–1000 m | 15,941 | 6,260 | 6,337 |
| >1000 m | 11,934 | 6,562 | 6,611 |

The raw pattern is U-shaped because blocks more than 1 km away are mostly **newer estates** such as Punggol and Sengkang. Their median remaining lease is 86.7 years, compared with about 69 years for the other bands, so their prices are higher. This is a confounder, which is why the regression is needed.

**Regression-adjusted premium vs. flats >1 km away** (R² = 0.86, n = 51,097)

| Band | Premium | 95% CI |
|---|---:|---:|
| 0–300 m | **+17.6%** | 16.7 – 18.4 |
| 300–600 m | +11.6% | 11.0 – 12.2 |
| 600–1000 m | +6.2% | 5.7 – 6.8 |
| Continuous | **−1.3% per 100 m** | −1.31 – −1.20 |

**Robustness:**

| Check | Premium for 0–300 m |
|---|---:|
| LRT exits counted as rail access | +16.1% |
| Outliers removed | +15.9% |
| 4-room flats only | +19.5% |
| Without planning-area controls | +26.5% |

Without planning-area controls the premium is larger, which shows that location alone explains part of the raw gap.

## 5. Limitations

- **Correlation, not causation.** Shops, clinics, hawker centres and bus interchanges cluster around MRT stations, so part of the premium belongs to them, not to the train. A causal estimate would need a difference-in-differences design around a new line opening, for example the Thomson–East Coast Line.
- **Straight-line distance.** Real walking distance on the pedestrian network can be much longer where there are expressways, canals or fences. The planned next step is network distance from OSM.
- **Planning area is a coarse location control.** Unobserved within-area factors remain, such as views, school proximity and block age within an estate. Spatial autocorrelation probably makes the confidence intervals somewhat too narrow.
- **Network timing.** The exits layer is the current network. Punggol Coast (Dec 2024), Hume (Feb 2025) and the Circle Line Stage 6 stations (Jul 2026) opened during the analysis window but are treated as existing throughout.
- **Prices are registration-month resale prices.** They do not include cash-over-valuation or renovation condition.

## 6. How it was made

This project was built as a learning portfolio piece, **working together with Claude (AI assistant) connected to QGIS through the QGIS MCP plugin**:

- **Claude** planned the phases, wrote the Python scripts (download, cleaning, geocoding, regression, hexbin, web export), ran the spatial analysis and styling in QGIS through MCP, designed the A3 layout and the web map, and explained each GIS concept along the way.
- **I (Djordje)** set the research question and the cartographic standards, approved the plan, created the OneMap account and kept the credentials locally (`.env`, not in the repository), ran the download and geocoding scripts, reviewed the intermediate results, made the design decisions (basemap, MRT-only main model), and checked the final map against the checklist.

Tools: QGIS 3.44 LTR, Python 3.12 (pandas, numpy, GDAL), MapLibre GL JS 4.7, OpenFreeMap.

### Reproduce

```powershell
$py = "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat"
& $py scripts\01_download_data.py
& $py scripts\02_prepare_transactions.py
& $py scripts\03_geocode_onemap.py        # needs .env with ONEMAP_EMAIL / ONEMAP_PASSWORD
# distance + layers: QGIS project singapur.qgz (see data/raw/IZVORI.md processing log)
& $py scripts\04_analysis.py
& $py scripts\05_download_osm_rail.py
& $py scripts\06_hexbin.py
& $py scripts\07_premium_chart.py
& $py scripts\08_export_web_data.py
```

### Repository layout

```
data/raw/          source files + IZVORI.md (sources, licences, processing log)
data/processed/    singapur.gpkg (all layers, EPSG:3414) + cleaned tables
scripts/           01–08 Python scripts, web map template
output/            A3 map (PDF/PNG), chart, tables/, web/index.html
singapur.qgz       QGIS project (layout "A3 final map")
```
