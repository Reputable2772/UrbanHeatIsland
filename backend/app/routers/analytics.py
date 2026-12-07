from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import City
from app.services.analytics import (
    analyze_vegetation_temperature_relationship,
    calculate_temperature_variation,
    get_temperature_history,
    get_vegetation_statistics,
)
from app.services.hotspot import identify_hotspots

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Hotspots"])


@router.get("/{city_id}/hotspots")
def get_city_hotspots(
    city_id: int,
    observation_date: Optional[date] = Query(default=None),
    min_lst: Optional[float] = Query(default=None),
    max_lst: Optional[float] = Query(default=None),
    threshold: Optional[float] = Query(default=None),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")
    return identify_hotspots(
        db=db,
        city_id=city_id,
        observation_date=observation_date,
        min_lst=min_lst,
        max_lst=max_lst,
        threshold_override=threshold,
    )


@router.get("/{city_id}/vegetation-correlation")
def get_vegetation_correlation(
    city_id: int,
    insufficient_threshold: float = Query(default=15.0),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")
    relationship = analyze_vegetation_temperature_relationship(
        db=db, city_id=city_id, start_date=start_date, end_date=end_date
    )
    vegetation = get_vegetation_statistics(
        db=db,
        city_id=city_id,
        insufficient_threshold_pct=insufficient_threshold,
        start_date=start_date,
        end_date=end_date,
    )
    return {
        "city_id": city_id,
        "city_name": city.city_name,
        "is_demonstration": city.is_demonstration,
        "relationship": relationship,
        "vegetation_statistics": vegetation,
    }


@router.get("/{city_id}/history")
def get_city_multi_ward_history(
    city_id: int,
    ward_ids: Optional[str] = Query(default=None, description="Comma-separated ward IDs"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")

    parsed_ids: Optional[list[int]] = None
    if ward_ids:
        try:
            parsed_ids = [int(x.strip()) for x in ward_ids.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(status_code=422, detail="ward_ids must be comma-separated integers")

    return get_temperature_history(
        db=db,
        city_id=city_id,
        ward_ids=parsed_ids,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/{city_id}/variation")
def get_city_temperature_variation(
    city_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")
    return calculate_temperature_variation(
        db=db, city_id=city_id, start_date=start_date, end_date=end_date
    )
