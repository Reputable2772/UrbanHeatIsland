# UrbanHeat – Project Flaws & Real-World Data Replacement Feasibility Report

**Prepared**: 2026-12-07  
**Scope**: Static code review, runtime/test verification, and architectural feasibility assessment for replacing the synthetic `Veridia Metro` demonstration dataset with real municipal & USGS Landsat 8/9 datasets (`real_world_data/`).

---

## 1. Executive Summary

UrbanHeat is a well-structured FastAPI + React/TypeScript geospatial analytics platform with strong scientific framing (explicit surface-skin vs. air-temperature caveats, optical Sentinel-2 vs. thermal Landsat/MODIS distinctions, and whitelisted AI tool calling without arbitrary SQL). However, inspecting the codebase and exercising it against both the synthetic 12-ward demo and real 15–243-ward datasets reveals **16 concrete flaws** across backend engineering, scalability, frontend UX, AI integration, and testing—plus a clear, low-risk path to replacing the synthetic dataset with real satellite telemetry.

---

## 2. Observed Flaws & Technical Debt

### 2.1 Unimplemented External Satellite Ingestion
* **Connector stubs only**: `backend/app/config.py` (`nasa_modis_configured`, `usgs_landsat_configured`, `sentinel2_configured`, `gee_configured`) and `backend/app/services/satellite.py` (`get_satellite_connectors`) only verify whether environment variables are non-empty to display readiness badges. There is no live HTTP/SDK fetcher for NASA Earthdata, USGS EROS M2M, Copernicus Data Space, or Google Earth Engine.
* **Untested raster helper**: `compute_zonal_raster_stats` in `backend/app/services/geospatial.py` (lines 673–689) is never invoked by any router or covered by any unit test in `backend/app/tests/`.

### 2.2 Duplicated & Divergent Domain Logic
* **Inconsistent hotspot priority formula**:
  * `backend/app/services/hotspot.py` (`_compute_priority_score`, lines 11–16) computes:
    `max(0, (avg_lst - 30) * 3.8) + max(0, (30 - min(veg_pct, 30)) * 1.4) + max(0, (0.35 - min(ndvi, 0.35)) * 45.0)`
  * `backend/app/services/geospatial.py` (lines 368–371) and `backend/app/services/seed_demo.py` (lines 376–379) compute:
    `max(0, (avg_lst - 30) * 4.5 + (30 - min(veg_pct, 30)) * 1.4)` (different multiplier and ignores NDVI).
* **Duplicated heat classification**: `identify_hotspots` in `backend/app/services/hotspot.py` (lines 113–125) re-implements `classify_heat_category` inline whenever `threshold_override` is supplied instead of passing an optional threshold into `classify_heat_category` in `backend/app/services/analytics.py`.
* **Repeated "latest record per ward" pattern**: Six separate functions (`get_city_wards_summary`, `get_city_dashboard`, `get_vegetation_statistics`, `analyze_vegetation_temperature_relationship`, `identify_hotspots`, and `get_city_heatmap`) each independently query all historical `EnvironmentalData` rows and loop in Python to keep the newest record per ward.

### 2.3 Database, Geospatial & Report Generation Scaling Bottlenecks
* **Full-history Python scans**: Fetching every `EnvironmentalData` row into Python memory (`records = query.all()`) for latest-snapshot endpoints degrades linearly as multi-year observations accumulate; SQL window functions (`ROW_NUMBER() OVER (PARTITION BY ward_id ORDER BY observation_date DESC)`) would avoid loading historical rows for snapshot views.
* **N+1 ward queries in comparisons**: `compare_wards` (`backend/app/services/analytics.py`, lines 494–498) calls `get_ward_statistics` once per ward inside a loop instead of querying all requested `ward_ids` together.
* **Per-feature GeoPandas reprojection**: `process_and_import_geojson` (`backend/app/services/geospatial.py`, lines 564–566) instantiates and reprojects a new single-row `GeoDataFrame` to `EPSG:6933` for every feature in the loop rather than vectorizing once across all valid geometries. On 243-ward Bengaluru, this creates noticeable startup/upload overhead.
* **Sequential redundant queries & blocking Matplotlib in PDF generation**: `generate_pdf_report` (`backend/app/services/report_generator.py`, lines 245–272) runs 8 service calls sequentially (re-reading the same ward and observation tables multiple times) and executes Matplotlib rendering synchronously on the FastAPI request thread.
* **Default SQLite fallback**: Local mode stores GeoJSON as plain `Text` in SQLite (`GeoBoundaryType`), disabling spatial indexing and PostGIS queries unless PostgreSQL + PostGIS (`docker-compose.yml`) is configured.

### 2.4 Frontend UI & PDF Readability Flaws (Exposed at 243 Wards)
* **Unbounded ward chip lists**: `WardAnalysisPage.tsx` (lines 340–358), `HistoricalTrendsPage.tsx` (lines 199–217), and `ReportsPage.tsx` (lines 225–244) each render every ward as a pill button in a `flex-wrap` container with no search input or scroll cap—turning into a 243-chip wall for Bengaluru.
* **Unbounded charts & ranking tables**: `OverviewPage.tsx` plots all wards in the vegetation `<BarChart>` (colliding X-axis labels above ~25 wards) and renders every ward row in `ward_ranking`; `WardAnalysisPage.tsx` (`all_wards_ranked`, `insufficient_vegetation_wards`) and `HistoricalTrendsPage.tsx` (`ward_summaries`) have the same unbounded rendering.
* **Crowded PDF map labels & tables**: `_render_ward_map_png` (`report_generator.py`, lines 94–107) draws centroid text labels on all wards regardless of ward count, overlapping heavily on 243-ward cities, while Section 2 and Section 3 tables dump all 243 rows into multi-page PDFs.
* **Alphabetical default city ordering**: `backend/app/routers/cities.py` (line 17) orders by `City.city_name.asc()`, making 243-ward **Bengaluru** load before **Mumbai** (24 wards) and **Pune** (15 wards).
* **UI coupling & error handling gaps**:
  * `AIAnalystPage.tsx` hardcodes `"Compare it with Botanical Parklands"` (line 205), labels the missing-LLM alert `"OpenAI API Key Required"` despite Ollama support (line 186), and omits a `catch` error handler in `handleRunStructuredAnalysis` (lines 112–124).
  * `OverviewPage.tsx` (line 118) and `DataManagementPage.tsx` (line 242) still hardcode `"synthetic demonstration dataset"` wording.

### 2.5 AI Analyst, Security & Operational Gaps
* **Small local model constraints**: `.env` defaults to `qwen2.5:1.5b` via Ollama; `ai_analyst.py` (lines 378–387) caps Ollama sessions at `max_rounds=2` and `max_tokens=450`, which can truncate synthesis or fail multi-tool reasoning on 1.5B-parameter models.
* **Unbounded file uploads**: `datasets.py` calls `await file.read()` on uploaded GeoJSON/CSV files with no maximum byte size limit.
* **Orphaned PDF artifacts**: `backend/generated_reports/` accumulates generated PDFs indefinitely; there is no delete endpoint or cleanup lifecycle (26 orphaned PDFs remained on disk after earlier DB resets).
* **Frontend dependency & chunk warnings**: `recharts@2.15.4` is deprecated in favor of v3, Vite emits a >500 kB chunk warning (`vendor-charts` at `578.80 kB`), and `vendor-react` is `0.04 kB` due to manual-chunking mismatch.
* **Stale Windows virtualenv**: `backend/.venv/` contains Windows binaries (`Scripts/`, `Lib/`) unusable on Linux/NixOS (resolved locally by adding `flake.nix` + `flake.lock`).

---

## 3. Feasibility Study: Removing Synthetic Data & Replacing with `real_world_data/`

### 3.1 Verdict
**Fully feasible** with localized, low-risk changes across backend seeding, API endpoints, frontend UI components, and 4 backend test files.

### 3.2 Dependency Inventory (What Breaks if `seed_demo.py` & `data/demo/` Are Removed)
1. **Application startup (`backend/app/main.py`, lines 10 & 22)**: `lifespan` imports `seed_demo_city` and seeds `Veridia Metro (Synthetic Demo)` whenever `db.query(City).count() == 0`.
2. **Dataset API (`backend/app/routers/datasets.py`, lines 22 & 50–51)**: Exposes `POST /api/datasets/seed-demo`.
3. **Frontend Data Management (`frontend/src/api/client.ts` & `DataManagementPage.tsx`)**: Exposes `seedDemoDataset` and the `"Reset Synthetic Demo City"` button.
4. **Backend Test Suite (4 of 6 test files)**:
   * `test_phase2_geospatial.py`: Calls `POST /api/datasets/seed-demo` and asserts `ward_count == 12`, `len(available_dates) == 14`, and `len(history) == 14`.
   * `test_phase3_analytics.py`: Calls `POST /api/datasets/seed-demo` and asserts `"Industrial"` / `"Botanical"` ward names, `min_lst=43.0`, `yearly_series == 3`, and `"2024-08"` in `missing_months`.
   * `test_phase4_ai.py`: Calls `POST /api/datasets/seed-demo` and mocks tool calls referencing `"Industrial Corridor West"` and `"Botanical Parklands"`.
   * `test_phase5_reports.py`: Calls `POST /api/datasets/seed-demo` to generate city and multi-ward PDFs.

### 3.3 Real-World Data Characteristics vs. Synthetic Data
| Dimension | Old Synthetic (`Veridia Metro`) | New Real-World (`Pune`, `Mumbai`, `Bengaluru`) | Impact |
|---|---|---|---|
| **Provenance** | Synthetic sine-wave profile (`is_demonstration=true`) | Data{Meet} municipal boundaries + USGS Landsat 8/9 C2 L2 `ST_B10` & `SR_B4`/`SR_B5` (`is_demonstration=false`) | Authentic UHI patterns & real vegetation–LST correlations ($r = -0.44$ to $-0.65$) |
| **Scale** | 1 city, 12 wards, 14 dates (168 rows) | 3 cities, 282 wards total (15 / 24 / 243), 4 seasonal scenes each (1,128 rows) | Exposes UI/PDF crowding on 243-ward Bengaluru; motivates searchable ward selectors & capped charts/labels |
| **Ward Metadata** | Synthetic `land_use_type` & `population_density` populated | Real `ward_code` & `ward_name`; `land_use_type` and `population_density` are `null` | Nullable in DB & UI already (`?? "—"`), though diagnostic explanations omit land-use context until enriched |
| **Missing Months** | Intentionally omitted (`2023-07`, `2024-08`, etc.) | Naturally sparse between cloud-free acquisitions (e.g., `2023-03`, `2024-03`, etc.) | Historical gap-detection UI & tests continue to work naturally without interpolation |
| **Hotspot Ratios** | ~5 of 12 wards `>= 38°C` | Pre-monsoon Indian daytime surface skin LST (`~10:30 AM` Landsat pass) reaches `39–43°C` mean (e.g., Pune 15/15, Bengaluru 240/243 `>= 38°C`) | Highlights why the surface-skin vs. air-temperature caveat and `priority_score` ranking remain essential |

### 3.4 Provenance Schema (`is_demonstration`) Recommendation
Retain the `is_demonstration` boolean across `City`, `EnvironmentalData`, `DatasetUpload`, and UI badges, setting `is_demonstration=False` for `real_world_data/` startup seeding. This avoids invasive DB/API breaking changes while preserving clear labeling if someone later uploads test/synthetic files via **Data Management**.
