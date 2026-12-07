from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.models import City, EnvironmentalData, Ward
from app.services.analytics import (
    classify_heat_category,
    compare_wards,
    get_temperature_history,
    get_vegetation_statistics,
    get_ward_statistics,
)

router = APIRouter(tags=["Wards & Comparisons"])


class CompareWardsRequest(BaseModel):
    ward_ids: list[int] = Field(..., min_length=2)
    start_date: Optional[date] = None
    end_date: Optional[date] = None


@router.get("/api/wards/{ward_id}")
def get_ward_detail(
    ward_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    cfg = get_settings()
    ward = db.query(Ward).filter(Ward.ward_id == ward_id).first()
    if not ward:
        raise HTTPException(status_code=404, detail=f"Ward with id {ward_id} not found")

    city = db.query(City).filter(City.city_id == ward.city_id).first()
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id == ward_id)
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)
    records = query.order_by(EnvironmentalData.observation_date.asc()).all()

    latest = records[-1] if records else None
    heat_cat, is_hotspot = (
        classify_heat_category(latest.average_lst, cfg) if latest else ("No Data", False)
    )

    return {
        "ward_id": ward.ward_id,
        "city_id": ward.city_id,
        "city_name": city.city_name if city else None,
        "ward_code": ward.ward_code,
        "ward_name": ward.ward_name,
        "area_sq_km": ward.area_sq_km,
        "population_density": ward.population_density,
        "land_use_type": ward.land_use_type,
        "has_boundary": ward.ward_boundary is not None,
        "latest_observation": {
            "observation_date": latest.observation_date.isoformat(),
            "average_lst": round(latest.average_lst, 2),
            "maximum_lst": round(latest.maximum_lst, 2),
            "minimum_lst": round(latest.minimum_lst, 2),
            "ndvi": round(latest.ndvi, 3),
            "vegetation_percentage": round(latest.vegetation_percentage, 2),
            "heat_category": heat_cat,
            "hotspot_status": is_hotspot,
            "data_source": latest.data_source,
            "satellite_sensor": latest.satellite_sensor,
            "is_demonstration": latest.is_demonstration,
        }
        if latest
        else None,
        "history": [
            {
                "observation_date": r.observation_date.isoformat(),
                "average_lst": round(r.average_lst, 2),
                "maximum_lst": round(r.maximum_lst, 2),
                "minimum_lst": round(r.minimum_lst, 2),
                "ndvi": round(r.ndvi, 3),
                "vegetation_percentage": round(r.vegetation_percentage, 2),
                "data_source": r.data_source,
            }
            for r in records
        ],
    }


@router.get("/api/wards/{ward_id}/temperature")
def get_ward_temperature(
    ward_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    ward = db.query(Ward).filter(Ward.ward_id == ward_id).first()
    if not ward:
        raise HTTPException(status_code=404, detail=f"Ward with id {ward_id} not found")
    stats = get_ward_statistics(db, ward_id=ward_id, start_date=start_date, end_date=end_date)
    history = get_temperature_history(db, ward_id=ward_id, start_date=start_date, end_date=end_date)
    return {
        "ward_id": ward_id,
        "ward_name": ward.ward_name,
        "statistics": stats["wards"][0] if stats.get("wards") else None,
        "monthly_series": history.get("monthly_series", []),
        "yearly_series": history.get("yearly_series", []),
        "missing_months": history.get("missing_months", []),
    }


@router.get("/api/wards/{ward_id}/vegetation")
def get_ward_vegetation(
    ward_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    ward = db.query(Ward).filter(Ward.ward_id == ward_id).first()
    if not ward:
        raise HTTPException(status_code=404, detail=f"Ward with id {ward_id} not found")
    veg = get_vegetation_statistics(db, ward_id=ward_id, start_date=start_date, end_date=end_date)
    history = get_temperature_history(db, ward_id=ward_id, start_date=start_date, end_date=end_date)
    return {
        "ward_id": ward_id,
        "ward_name": ward.ward_name,
        "vegetation_summary": veg,
        "monthly_series": history.get("monthly_series", []),
        "yearly_series": history.get("yearly_series", []),
    }


@router.get("/api/wards/{ward_id}/history")
def get_ward_history(
    ward_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    ward = db.query(Ward).filter(Ward.ward_id == ward_id).first()
    if not ward:
        raise HTTPException(status_code=404, detail=f"Ward with id {ward_id} not found")
    return get_temperature_history(db, ward_id=ward_id, start_date=start_date, end_date=end_date)


@router.post("/api/compare-wards")
def post_compare_wards(payload: CompareWardsRequest, db: Session = Depends(get_db)):
    res = compare_wards(
        db,
        ward_ids=payload.ward_ids,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    if "error" in res and not res.get("wards"):
        raise HTTPException(status_code=404, detail=res["error"])
    return res
