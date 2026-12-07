from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import AIConversation, City
from app.schemas.schemas import CityCreate, CityOut, WardSummaryOut
from app.services.analytics import build_city_out, get_city_wards_summary

router = APIRouter(prefix="/api/cities", tags=["Cities"])


@router.get("", response_model=list[CityOut])
def list_cities(db: Session = Depends(get_db)):
    cities = db.query(City).order_by(City.city_name.asc()).all()
    return [build_city_out(db, city) for city in cities]


@router.post("", response_model=CityOut, status_code=201)
def create_city(payload: CityCreate, db: Session = Depends(get_db)):
    existing = db.query(City).filter(City.city_name == payload.city_name.strip()).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"City '{payload.city_name}' already exists")

    city = City(
        city_name=payload.city_name.strip(),
        state=payload.state.strip(),
        country=payload.country.strip(),
        is_demonstration=payload.is_demonstration,
        description=payload.description,
        center_lat=payload.center_lat,
        center_lon=payload.center_lon,
    )
    db.add(city)
    db.commit()
    db.refresh(city)
    return build_city_out(db, city)


@router.get("/{city_id}/wards", response_model=list[WardSummaryOut])
def list_city_wards(
    city_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")
    return get_city_wards_summary(db, city_id=city_id, start_date=start_date, end_date=end_date)


@router.delete("/{city_id}")
def delete_city(city_id: int, db: Session = Depends(get_db)):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")
    city_name = city.city_name
    db.query(AIConversation).filter(AIConversation.city_id == city_id).delete(synchronize_session=False)
    db.delete(city)
    db.commit()
    return {"deleted": True, "city_id": city_id, "city_name": city_name}
