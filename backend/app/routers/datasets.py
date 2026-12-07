import json
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import City, DatasetUpload
from app.schemas.schemas import (
    DatasetPreviewResponse,
    DatasetUploadOut,
    DatasetUploadResult,
    SatelliteConnectorOut,
)
from app.services.geospatial import (
    preview_csv_dataset,
    process_and_import_csv,
    process_and_import_geojson,
)
from app.services.satellite import get_satellite_connectors
from app.services.seed_real_world import seed_real_world_cities

router = APIRouter(prefix="/api/datasets", tags=["Datasets & Ingestion"])


@router.get("", response_model=list[DatasetUploadOut])
def list_dataset_uploads(city_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    query = db.query(DatasetUpload)
    if city_id is not None:
        query = query.filter(DatasetUpload.city_id == city_id)
    return query.order_by(DatasetUpload.uploaded_at.desc()).all()


@router.get("/satellite-connectors", response_model=list[SatelliteConnectorOut])
def list_satellite_connectors():
    return get_satellite_connectors()


@router.get("/template-csv", response_class=PlainTextResponse)
def download_csv_template():
    return (
        "ward_name,observation_date,average_lst,maximum_lst,minimum_lst,ndvi,vegetation_percentage\n"
        "Admin Ward 06 Yerawda - Sangamwadi,2025-03-26,44.69,61.41,31.34,0.166,18.49\n"
        "Ward T,2025-03-25,36.22,50.84,26.27,0.340,62.32\n"
    )


@router.post("/seed-default")
def seed_default_real_world_datasets(
    reset: bool = Query(default=False),
    city_slug: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    slugs = [city_slug] if city_slug else None
    return seed_real_world_cities(db, reset=reset, city_slugs=slugs)


@router.post("/preview", response_model=DatasetPreviewResponse)
async def preview_csv_upload(file: UploadFile = File(...)):
    content = await file.read()
    return preview_csv_dataset(content, file.filename or "dataset.csv")


@router.post("/upload", response_model=DatasetUploadResult)
async def upload_csv_dataset(
    city_id: int = Form(...),
    data_source: str = Form("Uploaded CSV Dataset"),
    satellite_sensor: Optional[str] = Form(None),
    is_demonstration: bool = Form(False),
    dry_run: bool = Form(False),
    column_mapping: Optional[str] = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")

    content = await file.read()
    filename = file.filename or "upload.csv"

    if column_mapping:
        try:
            mapping_dict = json.loads(column_mapping)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid column_mapping JSON: {exc}")
    else:
        preview = preview_csv_dataset(content, filename)
        mapping_dict = {k: v for k, v in preview.suggested_mapping.items() if v}

    return process_and_import_csv(
        db=db,
        city=city,
        content=content,
        filename=filename,
        column_mapping=mapping_dict,
        data_source=data_source,
        satellite_sensor=satellite_sensor,
        is_demonstration=is_demonstration,
        dry_run=dry_run,
    )


@router.post("/upload-geojson", response_model=DatasetUploadResult)
async def upload_geojson_boundaries(
    city_id: int = Form(...),
    ward_name_property: str = Form("ward_name"),
    ward_code_property: str = Form("ward_code"),
    data_source: str = Form("Uploaded Municipal GeoJSON"),
    is_demonstration: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {city_id} not found")

    content = await file.read()
    return process_and_import_geojson(
        db=db,
        city=city,
        content=content,
        filename=file.filename or "wards.geojson",
        ward_name_property=ward_name_property,
        ward_code_property=ward_code_property,
        data_source=data_source,
        is_demonstration=is_demonstration,
    )
