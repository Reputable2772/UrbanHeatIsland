# Real-World UrbanHeat Datasets

This folder contains **real, non-synthetic municipal ward boundaries and satellite-derived environmental observations** for three Indian cities, formatted and validated for direct upload into **UrbanHeat** via the **Data Management** page.

## Data Provenance & Methodology

1. **Municipal Ward Boundaries (`*_wards.geojson`)**
   * **Source**: [Data{Meet} Municipal Spatial Data](https://github.com/datameet/Municipal_Spatial_Data) (CC BY 4.0)
     * **Pune**: `Pune/pune-admin-wards_2017.geojson` (15 administrative wards)
     * **Mumbai**: `Mumbai/BMC_Wards.geojson` (24 BMC administrative wards)
     * **Bengaluru**: `Bangalore/BBMP.geojson` (243 BBMP wards)
   * Geometries were normalized to valid WGS84 (`EPSG:4326`) `Polygon`/`MultiPolygon` features with unique `ward_name` and `ward_code` properties.

2. **Population Density (`population_density`)**
   * **Source**: [WorldPop 2020 1 km India Population Density](https://hub.worldpop.org/geodata/summary?id=41746) (`ind_pd_2020_1km.tif`, people per $\text{km}^2$, CC BY 4.0).
   * Computed via zonal mean over each ward polygon (`all_touched=True` across valid non-nodata pixels).

3. **Dominant Land Cover (`land_use_type`)**
   * **Source**: [ESA WorldCover 10m 2021 v200](https://esa-worldcover.org/) (`esa-worldcover` via Microsoft Planetary Computer STAC, CC BY 4.0).
   * Computed per ward polygon from the top 1–2 land-cover classes (e.g., `Built-Up`, `Tree Cover`, `Grassland`, `Cropland`, `Water`).

4. **Satellite Land Surface Temperature & Vegetation (`*_environmental_observations.csv`)**
   * **Source**: USGS **Landsat 8 & Landsat 9 Collection 2 Level-2** (`landsat-c2-l2`), queried via the [Microsoft Planetary Computer STAC API](https://planetarycomputer.microsoft.com/api/stac/v1) using cloud-free (< 1% scene cloud cover) full-coverage acquisitions from **2023–2025** (winter and pre-monsoon summer passes).
   * **Cloud & Quality Masking**: Masked using `QA_PIXEL` bits 0–4 (excluding Fill, Dilated Cloud, Cirrus, Cloud, and Cloud Shadow).
   * **Land Surface Temperature (LST)**: Computed from 30m thermal band `lwir11` (`ST_B10`) via official Collection 2 Level-2 scaling:
     $$\text{LST (°C)} = (\text{DN} \times 0.00341802 + 149.0) - 273.15$$
   * **NDVI & Vegetation Coverage**: Computed from surface reflectance `red` (`SR_B4`) and `nir08` (`SR_B5`) using scale `2.75e-5` and offset `-0.2`:
     $$\text{NDVI} = \frac{\text{NIR} - \text{Red}}{\text{NIR} + \text{Red}}$$
     `vegetation_percentage` represents the percentage of clear pixels per ward with $\text{NDVI} \ge 0.20$.
   * All rows are marked `is_demonstration=false`.

---

## Included Cities & Verified Statistics

| City | Wards | Scenes (2023–2025) | CSV Rows | Latest Mean LST | Veg–LST Correlation |
|---|---:|---|---:|---:|---|
| **Pune** (`real_world_data/pune/`) | 15 | `2023-02-17`, `2023-04-22`, `2024-02-20`, `2025-03-26` | 60 | 42.93°C | $r = -0.447$ ($-0.45^\circ\text{C} / +10\%$ veg) |
| **Mumbai** (`real_world_data/mumbai/`) | 24 | `2023-02-24`, `2023-04-21`, `2024-02-19`, `2025-03-25` | 96 | 39.89°C | $r = -0.652$ ($-0.56^\circ\text{C} / +10\%$ veg) |
| **Bengaluru** (`real_world_data/bengaluru/`) | 243 | `2023-01-11`, `2023-04-17`, `2024-02-07`, `2025-03-29` | 972 | 40.21°C | $r = -0.443$ ($-0.32^\circ\text{C} / +10\%$ veg) |

Full scene IDs and cloud cover percentages are recorded in [manifest.json](manifest.json).

---

## How to Load into UrbanHeat

1. Open **Data Management** in the web UI (`http://localhost:5173`).
2. Under **Create City**, add e.g. `Mumbai`, `Maharashtra`, `India` (leave *Demonstration* unchecked).
3. Under **Upload Ward GeoJSON**, select the new city and upload `real_world_data/mumbai/mumbai_wards.geojson` (ward name property: `ward_name`, ward code property: `ward_code`).
4. Under **Upload Environmental CSV**, select `real_world_data/mumbai/mumbai_environmental_observations.csv` (the required columns auto-map; uncheck *Demonstration* and import).
