from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import ROOT_DIR
from app.models.models import City, Ward
from app.services.geospatial import (
    preview_csv_dataset,
    process_and_import_csv,
    process_and_import_geojson,
)

REAL_WORLD_DIR = ROOT_DIR / "real_world_data"

REAL_WORLD_CITIES: list[dict[str, str]] = [
    {
        "slug": "pune",
        "city_name": "Pune",
        "state": "Maharashtra",
        "country": "India",
        "description": (
            "Real-world administrative ward boundaries (DataMeet) with cloud-masked USGS Landsat 8/9 "
            "Collection 2 Level-2 surface temperature (ST_B10) and NDVI/vegetation metrics (2023–2025)."
        ),
    },
    {
        "slug": "mumbai",
        "city_name": "Mumbai",
        "state": "Maharashtra",
        "country": "India",
        "description": (
            "Real-world BMC ward boundaries (DataMeet) with cloud-masked USGS Landsat 8/9 "
            "Collection 2 Level-2 surface temperature (ST_B10) and NDVI/vegetation metrics (2023–2025)."
        ),
    },
    {
        "slug": "bengaluru",
        "city_name": "Bengaluru",
        "state": "Karnataka",
        "country": "India",
        "description": (
            "Real-world BBMP ward boundaries (DataMeet, 243 wards) with cloud-masked USGS Landsat 8/9 "
            "Collection 2 Level-2 surface temperature (ST_B10) and NDVI/vegetation metrics (2023–2025)."
        ),
    },
]

DATA_SOURCE_LABEL = "USGS Landsat 8/9 Collection 2 Level-2 (Planetary Computer STAC)"
SATELLITE_SENSOR_LABEL = "Landsat 8/9 OLI-TIRS"


def seed_real_world_cities(
    db: Session,
    reset: bool = False,
    city_slugs: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Idempotently seed real-world municipal boundaries and Landsat observations from real_world_data/."""
    targets = (
        [c for c in REAL_WORLD_CITIES if c["slug"] in set(city_slugs)]
        if city_slugs
        else REAL_WORLD_CITIES
    )
    if not targets:
        raise ValueError("No matching real-world cities configured for seeding.")

    seeded_summaries: list[dict[str, Any]] = []
    any_seeded = False
    total_wards = 0
    total_observations = 0

    for spec in targets:
        slug = spec["slug"]
        city_dir = REAL_WORLD_DIR / slug
        geojson_path = city_dir / f"{slug}_wards.geojson"
        csv_path = city_dir / f"{slug}_environmental_observations.csv"
        if not geojson_path.exists() or not csv_path.exists():
            raise FileNotFoundError(f"Missing real_world_data files for '{slug}' in {city_dir}")

        existing = db.query(City).filter(City.city_name == spec["city_name"]).first()
        if existing and not reset:
            ward_count = db.query(Ward).filter(Ward.city_id == existing.city_id).count()
            total_wards += ward_count
            seeded_summaries.append(
                {
                    "status": "already_exists",
                    "slug": slug,
                    "city_id": existing.city_id,
                    "city_name": existing.city_name,
                    "ward_count": ward_count,
                    "observation_count": 0,
                }
            )
            continue

        if existing and reset:
            db.delete(existing)
            db.commit()

        city = City(
            city_name=spec["city_name"],
            state=spec["state"],
            country=spec["country"],
            is_demonstration=False,
            description=spec["description"],
        )
        db.add(city)
        db.commit()
        db.refresh(city)

        gj_res = process_and_import_geojson(
            db=db,
            city=city,
            content=geojson_path.read_bytes(),
            filename=geojson_path.name,
            ward_name_property="ward_name",
            ward_code_property="ward_code",
            data_source="DataMeet Municipal Spatial Data",
            is_demonstration=False,
        )

        csv_bytes = csv_path.read_bytes()
        preview = preview_csv_dataset(csv_bytes, csv_path.name)
        mapping = {k: v for k, v in preview.suggested_mapping.items() if v}
        csv_res = process_and_import_csv(
            db=db,
            city=city,
            content=csv_bytes,
            filename=csv_path.name,
            column_mapping=mapping,
            data_source=DATA_SOURCE_LABEL,
            satellite_sensor=SATELLITE_SENSOR_LABEL,
            is_demonstration=False,
        )

        any_seeded = True
        total_wards += gj_res.valid_rows
        total_observations += csv_res.inserted_rows + csv_res.updated_rows
        seeded_summaries.append(
            {
                "status": "seeded",
                "slug": slug,
                "city_id": city.city_id,
                "city_name": city.city_name,
                "ward_count": gj_res.valid_rows,
                "observation_count": csv_res.inserted_rows + csv_res.updated_rows,
            }
        )

    first = seeded_summaries[0]
    return {
        "status": "seeded" if any_seeded else "already_exists",
        "city_count": len(seeded_summaries),
        "total_wards": total_wards,
        "total_observations": total_observations,
        "cities": seeded_summaries,
        "city_id": first["city_id"],
        "city_name": first["city_name"],
        "ward_count": first["ward_count"],
    }
