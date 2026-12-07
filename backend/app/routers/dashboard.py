from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import City
from app.schemas.schemas import DashboardResponse
from app.services.analytics import get_city_dashboard

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/{city_id}", response_model=DashboardResponse)
def read_city_dashboard(
    city_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date cannot be after end_date")
    return get_city_dashboard(db, city=city, start_date=start_date, end_date=end_date)
