from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import City, Report
from app.services.report_generator import generate_pdf_report

router = APIRouter(prefix="/api/reports", tags=["Reports"])


class GenerateReportRequest(BaseModel):
    city_id: int
    report_type: str = "city"  # "city" | "single_ward" | "multi_ward"
    ward_ids: Optional[list[int]] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    title: Optional[str] = None
    include_ai_narrative: bool = False


def _serialize_report(r: Report) -> dict:
    return {
        "report_id": r.report_id,
        "city_id": r.city_id,
        "generated_at": r.generated_at.isoformat() if r.generated_at else None,
        "report_type": r.report_type,
        "title": r.title,
        "parameters": r.parameters or {},
        "download_url": f"/api/reports/{r.report_id}/download",
    }


@router.get("")
def list_reports(city_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    query = db.query(Report)
    if city_id is not None:
        query = query.filter(Report.city_id == city_id)
    rows = query.order_by(Report.generated_at.desc(), Report.report_id.desc()).all()
    return [_serialize_report(r) for r in rows]


@router.post("/generate")
def create_report(payload: GenerateReportRequest, db: Session = Depends(get_db)):
    city = db.query(City).filter(City.city_id == payload.city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {payload.city_id} not found")

    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise HTTPException(status_code=422, detail="start_date cannot be after end_date")

    try:
        report = generate_pdf_report(
            db=db,
            city=city,
            report_type=payload.report_type,
            ward_ids=payload.ward_ids,
            start_date=payload.start_date,
            end_date=payload.end_date,
            custom_title=payload.title,
            include_ai_narrative=payload.include_ai_narrative,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return _serialize_report(report)


@router.get("/{report_id}/download")
def download_report_pdf(report_id: int, db: Session = Depends(get_db)):
    report = db.query(Report).filter(Report.report_id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report with id {report_id} not found")

    path = Path(report.report_location)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Generated PDF file is missing on disk")

    safe_filename = f"urbanheat_report_{report.report_id}.pdf"
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=safe_filename,
    )
