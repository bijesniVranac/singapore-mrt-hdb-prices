# Data sources

| # | Dataset | Publisher | Format | ID / URL | Licence | Data coverage | Downloaded |
|---|---------|-----------|--------|----------|---------|---------------|------------|
| 1 | Resale flat prices based on registration date from Jan-2017 onwards | Housing & Development Board (HDB), via data.gov.sg | CSV | [d_8b84c4ee58e3cfc0ece0d773c8ca6abc](https://data.gov.sg/datasets/d_8b84c4ee58e3cfc0ece0d773c8ca6abc/view) | Singapore Open Data Licence v1.0 | 2017-01 to 2026-12 (portal updated 2026-12-05) | 2026-12-05 |
| 2 | LTA MRT Station Exit (GeoJSON) | Land Transport Authority (LTA), via data.gov.sg | GeoJSON | [d_b39d3a0871985372d7e1637193335da5](https://data.gov.sg/datasets/d_b39d3a0871985372d7e1637193335da5/view) | Singapore Open Data Licence v1.0 | data from 2025-08-18 (portal updated 2026-10-18) | 2026-12-05 |
| 3 | Master Plan 2019 Planning Area Boundary (No Sea) | Urban Redevelopment Authority (URA), via data.gov.sg | GeoJSON | [d_4765db0e87b9c86336792efe8a1f7a66](https://data.gov.sg/datasets/d_4765db0e87b9c86336792efe8a1f7a66/view) | Singapore Open Data Licence v1.0 | MP2019 | 2026-12-05 |
| 4 | OneMap Search API (geocoding) | Singapore Land Authority (SLA) | REST API | https://www.onemap.gov.sg/api/common/elastic/search | OneMap Terms of Use; requires free account + token (checked 2026-12-05: anonymous call returns 401 Unauthorized) | live | _pending_ |
| 5 | OpenStreetMap: MRT/LRT lines, pedestrian network | OpenStreetMap contributors | Overpass / PBF | https://www.openstreetmap.org | ODbL 1.0 | live | _pending_ |
| 6 | OpenFreeMap basemap (web map) | OpenFreeMap / OpenMapTiles / OSM | vector tiles | https://openfreemap.org | ODbL (data), free use | live | n/a |

Exact download timestamps are logged automatically in `data/raw/download_log.csv`.

## Notes
- Analysis window: last 24 complete months of HDB transactions (2024-12 to 2026-11), to limit the effect of price inflation.
- data.gov.sg anonymous API is rate limited (about 1 request per 10 s); the download script waits and retries.
- Analysis CRS: EPSG:3414 (SVY21 / Singapore TM, metres).

## Processing log
- 2026-12-05 scripts/01_download_data.py: HDB 246,395 rows (2017-01..2026-12), 613 rail exits (188 stations: 147 MRT, 41 LRT), 55 planning areas.
- 2026-12-05 scripts/02_prepare_transactions.py: 51,097 transactions in 2024-12..2026-11; 0 missing values, 0 invalid rows; 24 exact duplicate rows reported but kept (no unique ID, identical flats can sell at the same price in the same month); 3,416 price/m² IQR outliers flagged (`psm_outlier`), kept. Median price/m² SGD 6,483. 9,235 unique addresses (block + street).
- 2026-12-05 QGIS: exits and planning areas reprojected to EPSG:3414 into data/processed/singapur.gpkg (layers `mrt_exits`, `planning_areas`). 5 planning-area polygons were invalid and fixed with Fix Geometries. Field `rail_type` (MRT/LRT) added to exits: main analysis uses MRT exits only, LRT is a sensitivity check.
- 2026-12-05 `scripts/03_geocode_onemap.py`: 9,235 unique addresses geocoded with OneMap, 0 not found (9,212 block+road match, 23 block-only: all "ST. GEORGE'S" = "SAINT GEORGE'S", verified correct).
- 2026-12-05 QGIS (MCP): layer `hdb_blocks` (9,235 points, EPSG:3414) = geocoded blocks + planning area (Join Attributes by Location, 0 unmatched) + nearest MRT exit (Join Attributes by Nearest, `dist_mrt_m`, Euclidean) + nearest LRT exit (`dist_lrt_m`) + `dist_band` (0-300 / 300-600 / 600-1000 / >1000 m). Median block distance to MRT exit 617 m, max 3,525 m (Changi Village).
- 2026-12-05 `scripts/04_analysis.py`: medians by band x flat type and hedonic OLS of log(price/m²), cluster-robust SE by block (9,235 clusters). Main model (MRT only, ref >1000 m, controls: remaining lease + lease², storey, flat type, planning-area FE, month FE; R² 0.86): 0-300 m +17.6% [16.7, 18.4], 300-600 m +11.6% [11.0, 12.2], 600-1000 m +6.2% [5.7, 6.8]. Continuous: -1.3% per 100 m (capped 2 km). Robust to LRT-as-rail (+16.1%), dropping outliers (+15.9%), 4 ROOM only (+19.5%). Without planning-area FE the 0-300 m gap is +26.5% → location explains part of the raw gap. Tables in `output/tables/`.
- 2026-12-05 Locator data: Natural Earth 1:50m Admin 0 countries (public domain), https://naciscdn.org/naturalearth/50m/cultural/ne_50m_admin_0_countries.zip, downloaded 2026-12-05 to `data/raw/natural_earth/`.
- 2026-12-05 OSM rail: `scripts/05_download_osm_rail.py` (Overpass, route relations subway/light_rail/monorail) → 45 relations; kept MRT lines EWL, NSL, NEL, CCL, DTL, TEL (dissolved by ref, layer `mrt_lines`) and LRT SKLRT, PGLRT, BPLRT (`lrt_lines`). Excluded: Jurong Region Line (not yet open), Changi Skytrain, Sentosa Express.
- 2026-12-05 `scripts/06_hexbin.py`: 647 pointy-top hexagons, 500 m flat-to-flat, ≥10 sales each (50,763 of 51,097 sales), layer `hex_500m_price`. Class breaks (rounded quintiles): 5,750 / 6,150 / 6,600 / 7,600 SGD/m².
- 2026-12-05 Final map: layout "A3 final map" → `output/singapore_mrt_hdb_A3.pdf` (300 dpi) and `.png` (150 dpi). Land = dissolved URA planning areas (no web basemap: CARTO tiles now require an API key).
- Limitation: station exits are the current network. Punggol Coast (opened Dec 2024), Hume (Feb 2025) and CCL6 Keppel / Cantonment / Prince Edward Road (12 Jul 2026) opened during the analysis window but are treated as existing for the whole period.
- 2026-12-05 Web map: `scripts/08_export_web_data.py` + `scripts/webmap_template.html` → `output/web/index.html` (2.7 MB, standalone, data inline, EPSG:4326 5 decimals). MapLibre GL JS 4.7.1 (unpkg), basemap OpenFreeMap Positron with fallback to the URA land outline if tiles cannot load. Tested in browser: desktop + 375 px phone, popup and address search work.
