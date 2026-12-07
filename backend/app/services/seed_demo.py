import csv
import json
import math
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import ROOT_DIR, get_settings
from app.models.models import (
    City,
    DatasetUpload,
    EnvironmentalData,
    HeatAnalysis,
    Ward,
)
from app.services.analytics import classify_heat_category

DEMO_CITY_NAME = "Veridia Metro (Synthetic Demo)"
DEMO_DIR = ROOT_DIR / "data" / "demo"

# 12 diverse synthetic wards arranged in a 4x3 contiguous metropolitan grid around (20.50, 78.50).
# Clearly fictional coordinates & names — never presented as Bengaluru or real measured telemetry.
DEMO_WARDS: list[dict[str, Any]] = [
    {
        "ward_code": "VRD-01",
        "ward_name": "Industrial Corridor West",
        "land_use_type": "Heavy Industrial & Warehousing",
        "population_density": 7800.0,
        "base_lst": 41.8,
        "veg_pct": 7.5,
        "ndvi": 0.11,
        "warming_slope": 0.45,
        "grid": (0, 2),
    },
    {
        "ward_code": "VRD-02",
        "ward_name": "Central Freight & Rail Yard",
        "land_use_type": "Logistics & Impervious Transit",
        "population_density": 9200.0,
        "base_lst": 40.9,
        "veg_pct": 9.2,
        "ndvi": 0.13,
        "warming_slope": 0.35,
        "grid": (1, 2),
    },
    {
        "ward_code": "VRD-03",
        "ward_name": "High-Density Commercial Core",
        "land_use_type": "Dense Commercial & Concrete",
        "population_density": 21400.0,
        "base_lst": 39.7,
        "veg_pct": 11.8,
        "ndvi": 0.16,
        "warming_slope": 0.40,
        "grid": (2, 2),
    },
    {
        "ward_code": "VRD-04",
        "ward_name": "Tech & Mixed Business District",
        "land_use_type": "Commercial Glass & Asphalt",
        "population_density": 14600.0,
        "base_lst": 37.8,
        "veg_pct": 17.5,
        "ndvi": 0.24,
        "warming_slope": 0.50,
        "grid": (3, 2),
    },
    {
        "ward_code": "VRD-05",
        "ward_name": "Old Market & Bazaar Ward",
        "land_use_type": "Historic Dense Mixed-Use",
        "population_density": 24500.0,
        "base_lst": 39.2,
        "veg_pct": 10.4,
        "ndvi": 0.14,
        "warming_slope": 0.30,
        "grid": (0, 1),
    },
    {
        "ward_code": "VRD-06",
        "ward_name": "Civic & Transit Junction",
        "land_use_type": "Urban Transit & Institutional",
        "population_density": 16800.0,
        "base_lst": 38.1,
        "veg_pct": 15.2,
        "ndvi": 0.21,
        "warming_slope": 0.25,
        "grid": (1, 1),
    },
    {
        "ward_code": "VRD-07",
        "ward_name": "Midtown Residential North",
        "land_use_type": "Medium-Density Residential",
        "population_density": 13100.0,
        "base_lst": 35.6,
        "veg_pct": 24.8,
        "ndvi": 0.32,
        "warming_slope": 0.20,
        "grid": (2, 1),
    },
    {
        "ward_code": "VRD-08",
        "ward_name": "Peri-Urban Expansion East",
        "land_use_type": "Rapidly Developing Peri-Urban",
        "population_density": 8400.0,
        "base_lst": 36.9,
        "veg_pct": 19.0,
        "ndvi": 0.25,
        "warming_slope": 0.65,
        "grid": (3, 1),
    },
    {
        "ward_code": "VRD-09",
        "ward_name": "Riverfront Promenade Ward",
        "land_use_type": "Waterfront & Mixed Residential",
        "population_density": 10200.0,
        "base_lst": 32.8,
        "veg_pct": 33.4,
        "ndvi": 0.42,
        "warming_slope": 0.10,
        "grid": (0, 0),
    },
    {
        "ward_code": "VRD-10",
        "ward_name": "Botanical Parklands",
        "land_use_type": "Urban Forest & Protected Park",
        "population_density": 3200.0,
        "base_lst": 30.4,
        "veg_pct": 54.0,
        "ndvi": 0.61,
        "warming_slope": 0.05,
        "grid": (1, 0),
    },
    {
        "ward_code": "VRD-11",
        "ward_name": "Lakeside Wetland Reserve",
        "land_use_type": "Wetland & Riparian Buffer",
        "population_density": 4100.0,
        "base_lst": 31.2,
        "veg_pct": 47.5,
        "ndvi": 0.55,
        "warming_slope": 0.08,
        "grid": (2, 0),
    },
    {
        "ward_code": "VRD-12",
        "ward_name": "Greenbelt Garden Suburb",
        "land_use_type": "Low-Density Leafy Residential",
        "population_density": 6900.0,
        "base_lst": 32.4,
        "veg_pct": 41.2,
        "ndvi": 0.49,
        "warming_slope": 0.12,
        "grid": (3, 0),
    },
]

# Multi-year monthly observations (intentionally skipping some months to represent satellite cloud-cover gaps)
DEMO_OBSERVATION_DATES: list[date] = [
    date(2023, 1, 15),
    date(2023, 3, 15),
    date(2023, 5, 15),
    date(2023, 9, 15),
    date(2023, 11, 15),
    date(2024, 1, 15),
    date(2024, 3, 15),
    date(2024, 5, 15),
    date(2024, 7, 15),
    date(2024, 11, 15),
    date(2025, 1, 15),
    date(2025, 3, 15),
    date(2025, 4, 15),
    date(2025, 5, 15),
]

# Seasonal LST offset (°C) and vegetation seasonal factor by month
MONTH_SEASONAL_PROFILE: dict[int, tuple[float, float]] = {
    1: (-6.2, 1.04),   # Cool dry winter
    3: (-1.4, 0.96),   # Warming spring
    4: (1.6, 0.91),    # Pre-summer peak
    5: (3.1, 0.88),    # Peak dry heat
    7: (-4.1, 1.09),   # Monsoon cloud/cooling
    9: (-3.2, 1.12),   # Lush post-monsoon
    11: (-4.8, 1.07),  # Mild autumn
}


def _build_ward_polygon(col: int, row: int) -> dict[str, Any]:
    """Create a realistic slightly irregular contiguous polygon around (20.50, 78.50)."""
    base_lon = 78.42 + col * 0.04
    base_lat = 20.44 + row * 0.04
    dlon = 0.04
    dlat = 0.04
    # Deterministic organic vertex perturbation on internal edges via small sine shift
    jitter_e = 0.0025 * math.sin((col + 1) * 1.7 + row)
    jitter_n = 0.0025 * math.cos(col + (row + 1) * 1.3)
    coords = [
        [round(base_lon, 5), round(base_lat, 5)],
        [round(base_lon + dlon * 0.5, 5), round(base_lat + jitter_n * 0.4, 5)],
        [round(base_lon + dlon, 5), round(base_lat, 5)],
        [round(base_lon + dlon + jitter_e * 0.4, 5), round(base_lat + dlat * 0.5, 5)],
        [round(base_lon + dlon, 5), round(base_lat + dlat, 5)],
        [round(base_lon + dlon * 0.5, 5), round(base_lat + dlat + jitter_n * 0.4, 5)],
        [round(base_lon, 5), round(base_lat + dlat, 5)],
        [round(base_lon + jitter_e * 0.4, 5), round(base_lat + dlat * 0.5, 5)],
        [round(base_lon, 5), round(base_lat, 5)],
    ]
    return {"type": "Polygon", "coordinates": [coords]}


def export_demo_files() -> tuple[Path, Path]:
    """Write inspectable synthetic GeoJSON and CSV files into data/demo/."""
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    geojson_path = DEMO_DIR / "veridia_wards.geojson"
    csv_path = DEMO_DIR / "veridia_environmental_observations.csv"

    features = []
    for w in DEMO_WARDS:
        col, row = w["grid"]
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "ward_code": w["ward_code"],
                    "ward_name": w["ward_name"],
                    "land_use_type": w["land_use_type"],
                    "population_density": w["population_density"],
                },
                "geometry": _build_ward_polygon(col, row),
            }
        )

    geojson_payload = {"type": "FeatureCollection", "features": features}
    geojson_path.write_text(json.dumps(geojson_payload, indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "ward_code",
                "ward_name",
                "observation_date",
                "average_lst",
                "maximum_lst",
                "minimum_lst",
                "ndvi",
                "vegetation_percentage",
                "data_source",
                "satellite_sensor",
                "is_demonstration",
            ]
        )
        for obs_date in DEMO_OBSERVATION_DATES:
            year_offset = obs_date.year - 2023
            temp_season, veg_factor = MONTH_SEASONAL_PROFILE[obs_date.month]
            for idx, w in enumerate(DEMO_WARDS):
                # Deterministic micro-variation per ward/date
                micro = 0.25 * math.sin((idx + 1) * 0.9 + obs_date.month)
                avg_lst = round(
                    w["base_lst"] + temp_season + (year_offset * w["warming_slope"]) + micro,
                    2,
                )
                max_lst = round(avg_lst + 3.2 + (0.6 if w["veg_pct"] < 15 else 0.1), 2)
                min_lst = round(avg_lst - 3.0 - (0.4 if w["veg_pct"] > 35 else 0.1), 2)
                veg_pct = round(
                    max(2.0, min(80.0, (w["veg_pct"] - year_offset * w["warming_slope"] * 1.1) * veg_factor)),
                    2,
                )
                ndvi = round(
                    max(0.03, min(0.85, (w["ndvi"] - year_offset * w["warming_slope"] * 0.012) * veg_factor)),
                    3,
                )
                writer.writerow(
                    [
                        w["ward_code"],
                        w["ward_name"],
                        obs_date.isoformat(),
                        avg_lst,
                        max_lst,
                        min_lst,
                        ndvi,
                        veg_pct,
                        "Synthetic Demonstration Dataset (Landsat/MODIS-style profile)",
                        "Synthetic Demo (Not Live Satellite)",
                        "true",
                    ]
                )

    return geojson_path, csv_path


def seed_demo_city(db: Session, reset: bool = False) -> dict[str, Any]:
    """Idempotently seed the clearly labelled synthetic demonstration city and its 12 wards."""
    cfg = get_settings()
    geojson_path, csv_path = export_demo_files()

    existing = db.query(City).filter(City.city_name == DEMO_CITY_NAME).first()
    if existing and not reset:
        return {
            "status": "already_exists",
            "city_id": existing.city_id,
            "city_name": existing.city_name,
            "ward_count": db.query(Ward).filter(Ward.city_id == existing.city_id).count(),
            "geojson_file": str(geojson_path),
            "csv_file": str(csv_path),
        }

    if existing and reset:
        db.delete(existing)
        db.flush()

    city = City(
        city_name=DEMO_CITY_NAME,
        state="Synthetic Metro Region",
        country="Demonstration Dataset",
        is_demonstration=True,
        description=(
            "Clearly labelled synthetic urban heat dataset with 12 diverse wards, GeoJSON boundaries, "
            "and 2023–2025 seasonal observations for demonstrating UHI analytics."
        ),
        center_lat=20.50,
        center_lon=78.50,
    )
    db.add(city)
    db.flush()

    ward_by_name: dict[str, Ward] = {}
    for w in DEMO_WARDS:
        col, row = w["grid"]
        poly = _build_ward_polygon(col, row)
        ward = Ward(
            city_id=city.city_id,
            ward_code=w["ward_code"],
            ward_name=w["ward_name"],
            area_sq_km=round(16.5 + (col % 2) * 1.4 + (row % 2) * 0.9, 2),
            population_density=w["population_density"],
            land_use_type=w["land_use_type"],
            ward_boundary=poly,
        )
        db.add(ward)
        db.flush()
        ward_by_name[w["ward_name"]] = ward

    inserted_obs = 0
    latest_date = max(DEMO_OBSERVATION_DATES)
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ward = ward_by_name[row["ward_name"]]
            obs_dt = date.fromisoformat(row["observation_date"])
            avg_lst = float(row["average_lst"])
            max_lst = float(row["maximum_lst"])
            min_lst = float(row["minimum_lst"])
            ndvi = float(row["ndvi"])
            veg_pct = float(row["vegetation_percentage"])

            env = EnvironmentalData(
                ward_id=ward.ward_id,
                observation_date=obs_dt,
                average_lst=avg_lst,
                maximum_lst=max_lst,
                minimum_lst=min_lst,
                ndvi=ndvi,
                vegetation_percentage=veg_pct,
                data_source=row["data_source"],
                satellite_sensor=row["satellite_sensor"],
                is_demonstration=True,
            )
            db.add(env)
            inserted_obs += 1

            if obs_dt == latest_date:
                heat_cat, is_hotspot = classify_heat_category(avg_lst, cfg)
                priority_score = round(
                    max(0.0, (avg_lst - 30.0) * 4.5 + (30.0 - min(veg_pct, 30.0)) * 1.4),
                    2,
                )
                db.add(
                    HeatAnalysis(
                        ward_id=ward.ward_id,
                        analysis_date=obs_dt,
                        heat_category=heat_cat,
                        hotspot_status=is_hotspot,
                        priority_score=priority_score,
                        supporting_metrics={
                            "average_lst": avg_lst,
                            "maximum_lst": max_lst,
                            "vegetation_percentage": veg_pct,
                            "ndvi": ndvi,
                            "is_demonstration": True,
                        },
                    )
                )

    db.add(
        DatasetUpload(
            city_id=city.city_id,
            filename="veridia_environmental_observations.csv",
            file_type="csv",
            data_source="Synthetic Demonstration Dataset (Landsat/MODIS-style profile)",
            is_demonstration=True,
            record_count=inserted_obs,
            validation_status="valid",
            validation_summary={
                "wards": len(ward_by_name),
                "observation_dates": len(DEMO_OBSERVATION_DATES),
                "missing_months_intentional": ["2023-07", "2023-08", "2024-08", "2024-09", "2025-02"],
            },
        )
    )
    db.commit()

    return {
        "status": "seeded",
        "city_id": city.city_id,
        "city_name": city.city_name,
        "ward_count": len(ward_by_name),
        "observation_count": inserted_obs,
        "geojson_file": str(geojson_path),
        "csv_file": str(csv_path),
    }
