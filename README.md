# UrbanHeat – AI-Powered Urban Heat Island Analysis

UrbanHeat is an environmental intelligence and spatial decision-support platform designed for urban planners, environmental researchers, and municipal administrators. It answers three core questions using satellite-derived Land Surface Temperature (LST), vegetation/NDVI metrics, and ward-level geospatial boundaries:

1. **WHERE** is the city experiencing the most surface heat?
2. **WHY** are those wards hotter (vegetation deficit, NDVI, land-use composition, temporal warming)?
3. **WHAT** targeted interventions can mitigate urban heat?

---

## Technology Stack

* **Frontend**: React 18, Vite, TypeScript, Tailwind CSS, custom shadcn/ui components, Recharts, React Leaflet
* **Backend**: Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.x, GeoAlchemy2
* **Database**: PostgreSQL 16 + PostGIS 3.4 (`docker-compose.yml`), with configurable local SQLite + Shapely/GeoJSON fallback mode
* **Geospatial & Data Processing**: Pandas, NumPy, GeoPandas, Shapely, Rasterio
* **AI Analyst**: OpenAI Chat Completions with strict tool/function calling over verified backend analytical functions (zero raw SQL)
* **PDF Reporting**: ReportLab + Matplotlib (`Agg`) with embedded choropleth maps, comparison charts, and historical trajectories

---

## Quick Start

### 1. Configure Environment Variables
Copy `.env.example` to `.env` in the workspace root:

```powershell
Copy-Item .env.example .env
```

Edit `.env` to add credentials as needed:
* `DATABASE_URL`:
  * **PostgreSQL + PostGIS (recommended for production)**: `postgresql+psycopg2://urbanheat:urbanheat@localhost:5432/urbanheat`
  * **Local fallback (default if omitted)**: `sqlite:///./backend/urbanheat.db`
* `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL` (required for live natural-language Q&A in the AI Environmental Analyst; supports OpenAI Cloud or local **Ollama** via `OPENAI_BASE_URL=http://localhost:11434/v1` and e.g. `OPENAI_MODEL=llama3.2:latest`)
* Optional Satellite Credentials:
  * `NASA_EARTHDATA_TOKEN` (MODIS MOD11A1/MYD11A1 LST)
  * `USGS_EROS_USERNAME` & `USGS_EROS_TOKEN` (Landsat 8/9 Collection 2 thermal `ST_B10`)
  * `COPERNICUS_CLIENT_ID` & `COPERNICUS_CLIENT_SECRET` (Sentinel-2 optical NDVI only — does **not** provide thermal LST)
  * `GEE_SERVICE_ACCOUNT` & `GEE_PRIVATE_KEY_PATH` (Google Earth Engine zonal reductions)

### 2. Optional: Start PostgreSQL + PostGIS via Docker
```powershell
docker compose up -d
```

### 3. Run with Nix Flake DevShell (Recommended on Linux / NixOS)
```bash
# Run the Backend API
nix develop --command uvicorn app.main:app --app-dir backend --reload --port 8000
```
* OpenAPI interactive docs: `http://127.0.0.1:8000/docs`
* On first startup with an empty database, the backend automatically seeds real-world municipal boundaries (Data{Meet}) and cloud-masked USGS Landsat 8/9 Collection 2 Level-2 observations (`2023–2025`) from `real_world_data/` for **Bengaluru** (243 wards), **Mumbai** (24 wards), and **Pune** (15 wards).

### 4. Run the Frontend App
```bash
nix develop --command npm --prefix frontend run dev
```
* Open `http://localhost:5173` (Vite proxies `/api` to `http://127.0.0.1:8000`).

---

## Key Modules & API Endpoints

| Sidebar Module | Key Backend Endpoints | Capabilities |
|---|---|---|
| **Overview** | `GET /api/cities`, `GET /api/dashboard/{city_id}` | Dynamic city KPIs, temperature & hotspot charts, vegetation bars, historical trend, ward rankings, insights |
| **Heat Map** | `GET /api/heatmap/{city_id}`, `GET /api/wards/{ward_id}` | Interactive Leaflet GeoJSON map, LST/Vegetation/NDVI/Hotspot layers, clickable ward drawer |
| **Ward Analysis** | `POST /api/compare-wards`, `GET /api/analytics/{city_id}/hotspots`, `/vegetation-correlation` | Priority hotspot ranking, side-by-side multi-ward comparison, Pearson correlation & cooling slope |
| **Historical Trends** | `GET /api/wards/{ward_id}/history`, `GET /api/analytics/{city_id}/history` | Monthly/yearly LST & vegetation trajectories + explicit missing calendar period detection |
| **AI Environmental Analyst** | `POST /api/ai/chat`, `POST /api/ai/analyze`, `GET /api/ai/history/{session_id}` | OpenAI tool-calling analyst with session memory across 8 whitelisted backend tools |
| **Reports** | `POST /api/reports/generate`, `GET /api/reports`, `GET /api/reports/{id}/download` | 10-section PDF briefs with embedded map, charts, hotspot tables & tailored mitigation plans |
| **Data Management** | `POST /api/datasets/preview`, `/upload`, `/upload-geojson`, `/seed-default` | CSV preview & column mapping, topology/type/duplicate validation, provenance tracking |
| **Settings** | `GET /api/settings/status` | Database backend status, LST thresholds, and credential readiness |

---

## Scientific & Data Integrity Notes

1. **Data Provenance**: Default cities (**Bengaluru**, **Mumbai**, **Pune**) are loaded from `real_world_data/` using Data{Meet} municipal boundaries and USGS Landsat 8/9 Collection 2 Level-2 (`ST_B10` & `SR_B4`/`SR_B5`) with `is_demonstration=false`; any optional demonstration uploads remain clearly tagged via `is_demonstration=true`.
2. **Satellite Sensor Capabilities**: USGS Landsat 8/9 (`ST_B10`) and NASA MODIS provide thermal Land Surface Temperature (LST); Copernicus Sentinel-2 provides 10m optical bands (`B04`/`B08`) for NDVI and vegetation coverage **only** and does not measure thermal LST.
3. **Surface Temperature vs. Human Heat Exposure**: Satellite LST measures ground/roof surface skin temperature rather than shaded pedestrian air temperature; hotspot flags prioritize cooling interventions and should not be interpreted alone as human heat-exposure risk.
4. **Missing Historical Periods**: Historical gaps (e.g., cloud-obscured months) are explicitly detected and reported without interpolation or invented values.

---

## Verification & Testing

Run the full backend test suite (Phases 1–6):
```bash
nix develop --command pytest backend/app/tests -v
```

Run the frontend TypeScript check and production build:
```bash
nix develop --command npm --prefix frontend run build
```
