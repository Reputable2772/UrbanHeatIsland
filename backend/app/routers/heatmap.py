from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.models import City, EnvironmentalData, Ward
from app.schemas.schemas import HeatmapResponse
from app.services.analytics import build_city_out, classify_heat_category

router = APIRouter(prefix="/api/heatmap", tags=["Heat Map"])


@router.get("/{city_id}", response_model=HeatmapResponse)
def get_city_heatmap(
    city_id: int,
    observation_date: Optional[date] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    year: Optional[int] = Query(default=None),
    ward_id: Optional[int] = Query(default=None),
    hotspot_only: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    cfg = get_settings()
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")

    wards = db.query(Ward).filter(Ward.city_id == city_id).order_by(Ward.ward_name.asc()).all()
    ward_ids = [w.ward_id for w in wards]
    if not ward_ids:
        return HeatmapResponse(
            city=build_city_out(db, city),
            selected_date=None,
            available_dates=[],
            thresholds_celsius={
                "moderately_warm": cfg.hotspot_moderate_threshold,
                "hot": cfg.hotspot_high_threshold,
                "extremely_hot": cfg.hotspot_extreme_threshold,
            },
            feature_collection={"type": "FeatureCollection", "features": []},
            ward_count=0,
            hotspot_count=0,
        )

    all_dates_rows = (
        db.query(EnvironmentalData.observation_date)
        .filter(EnvironmentalData.ward_id.in_(ward_ids))
        .distinct()
        .order_by(EnvironmentalData.observation_date.desc())
        .all()
    )
    available_dates = [r[0] for r in all_dates_rows]

    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(ward_ids))
    if observation_date:
        query = query.filter(EnvironmentalData.observation_date == observation_date)
    else:
        if year is not None:
            query = query.filter(
                EnvironmentalData.observation_date >= date(year, 1, 1),
                EnvironmentalData.observation_date <= date(year, 12, 31),
            )
        if start_date:
            query = query.filter(EnvironmentalData.observation_date >= start_date)
        if end_date:
            query = query.filter(EnvironmentalData.observation_date <= end_date)

    records = query.order_by(EnvironmentalData.observation_date.desc()).all()

    latest_by_ward: dict[int, EnvironmentalData] = {}
    for rec in records:
        if rec.ward_id not in latest_by_ward:
            latest_by_ward[rec.ward_id] = rec

    features: list[dict[str, Any]] = []
    hotspot_count = 0
    selected_dt = observation_date

    for ward in wards:
        if ward_id is not None and ward.ward_id != ward_id:
            continue
        if ward.ward_boundary is None:
            continue

        rec = latest_by_ward.get(ward.ward_id)
        if rec is not None:
            heat_cat, is_hotspot = classify_heat_category(rec.average_lst, cfg)
            if selected_dt is None or rec.observation_date > selected_dt:
                selected_dt = rec.observation_date
        else:
            heat_cat, is_hotspot = "No Data", False

        if hotspot_only and not is_hotspot:
            continue

        if is_hotspot:
            hotspot_count += 1

        features.append(
            {
                "type": "Feature",
                "id": ward.ward_id,
                "properties": {
                    "ward_id": ward.ward_id,
                    "ward_code": ward.ward_code,
                    "ward_name": ward.ward_name,
                    "land_use_type": ward.land_use_type,
                    "area_sq_km": ward.area_sq_km,
                    "population_density": ward.population_density,
                    "average_lst": round(rec.average_lst, 2) if rec else None,
                    "maximum_lst": round(rec.maximum_lst, 2) if rec else None,
                    "minimum_lst": round(rec.minimum_lst, 2) if rec else None,
                    "ndvi": round(rec.ndvi, 3) if rec else None,
                    "vegetation_percentage": round(rec.vegetation_percentage, 2) if rec else None,
                    "heat_category": heat_cat,
                    "hotspot_status": is_hotspot,
                    "observation_date": rec.observation_date.isoformat() if rec else None,
                    "data_source": rec.data_source if rec else None,
                    "satellite_sensor": rec.satellite_sensor if rec else None,
                    "is_demonstration": rec.is_demonstration if rec else city.is_demonstration,
                },
                "geometry": ward.ward_boundary,
            }
        )

    return HeatmapResponse(
        city=build_city_out(db, city),
        selected_date=selected_dt,
        available_dates=available_dates,
        thresholds_celsius={
            "moderately_warm": cfg.hotspot_moderate_threshold,
            "hot": cfg.hotspot_high_threshold,
            "extremely_hot": cfg.hotspot_extreme_threshold,
        },
        feature_collection={"type": "FeatureCollection", "features": features},
        ward_count=len(features),
        hotspot_count=hotspot_count,
    )
