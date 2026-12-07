import io
import json
from datetime import date
from typing import Any, Optional

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.mask import mask as rasterio_mask
from shapely.geometry import mapping, shape
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.models import City, DatasetUpload, EnvironmentalData, HeatAnalysis, Ward
from app.schemas.schemas import (
    DatasetPreviewResponse,
    DatasetUploadResult,
    ValidationIssue,
)
from app.services.analytics import classify_heat_category

REQUIRED_CSV_FIELDS = [
    "ward_name",
    "observation_date",
    "average_lst",
    "maximum_lst",
    "minimum_lst",
    "ndvi",
    "vegetation_percentage",
]

FIELD_ALIASES: dict[str, list[str]] = {
    "ward_name": ["ward_name", "ward", "ward_id", "name", "region", "zone_name"],
    "observation_date": ["observation_date", "date", "obs_date", "acquired_date", "timestamp"],
    "average_lst": ["average_lst", "avg_lst", "mean_lst", "lst_mean", "lst", "mean_temp", "avg_temp"],
    "maximum_lst": ["maximum_lst", "max_lst", "lst_max", "max_temp"],
    "minimum_lst": ["minimum_lst", "min_lst", "lst_min", "min_temp"],
    "ndvi": ["ndvi", "mean_ndvi", "ndvi_avg", "ndvi_value"],
    "vegetation_percentage": [
        "vegetation_percentage",
        "vegetation_pct",
        "veg_pct",
        "green_cover",
        "vegetation_cover",
        "canopy_pct",
    ],
}


def auto_suggest_mapping(columns: list[str]) -> dict[str, Optional[str]]:
    lower_lookup = {col.strip().lower(): col for col in columns}
    suggested: dict[str, Optional[str]] = {}
    for target, aliases in FIELD_ALIASES.items():
        match = None
        for alias in aliases:
            if alias in lower_lookup:
                match = lower_lookup[alias]
                break
        suggested[target] = match
    return suggested


def preview_csv_dataset(content: bytes, filename: str) -> DatasetPreviewResponse:
    issues: list[ValidationIssue] = []
    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        return DatasetPreviewResponse(
            filename=filename,
            file_type="csv",
            row_count=0,
            columns=[],
            suggested_mapping={k: None for k in REQUIRED_CSV_FIELDS},
            sample_rows=[],
            issues=[ValidationIssue(severity="error", message=f"Failed to parse CSV: {exc}")],
        )

    columns = [str(c).strip() for c in df.columns]
    df.columns = columns
    suggested = auto_suggest_mapping(columns)
    for field, mapped in suggested.items():
        if mapped is None:
            issues.append(
                ValidationIssue(
                    field=field,
                    severity="warning",
                    message=f"Could not auto-detect column for '{field}'. Please map it manually.",
                )
            )

    sample = df.head(8).replace({np.nan: None}).to_dict(orient="records")
    return DatasetPreviewResponse(
        filename=filename,
        file_type="csv",
        row_count=int(len(df)),
        columns=columns,
        suggested_mapping=suggested,
        sample_rows=sample,
        issues=issues,
    )


def process_and_import_csv(
    db: Session,
    city: City,
    content: bytes,
    filename: str,
    column_mapping: dict[str, str],
    data_source: str,
    satellite_sensor: Optional[str] = None,
    is_demonstration: bool = False,
    dry_run: bool = False,
) -> DatasetUploadResult:
    cfg = get_settings()
    issues: list[ValidationIssue] = []

    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        return DatasetUploadResult(
            filename=filename,
            file_type="csv",
            validation_status="failed",
            total_rows=0,
            valid_rows=0,
            inserted_rows=0,
            updated_rows=0,
            skipped_rows=0,
            issues=[ValidationIssue(severity="error", message=f"Invalid CSV file: {exc}")],
            message="CSV parsing failed.",
        )

    df.columns = [str(c).strip() for c in df.columns]

    # Verify required mappings exist in CSV headers
    missing_maps = [
        req for req in REQUIRED_CSV_FIELDS
        if not column_mapping.get(req) or column_mapping[req] not in df.columns
    ]
    if missing_maps:
        for field in missing_maps:
            issues.append(
                ValidationIssue(
                    field=field,
                    severity="error",
                    message=f"Missing or unmapped required column '{field}'.",
                )
            )
        return DatasetUploadResult(
            filename=filename,
            file_type="csv",
            validation_status="failed",
            total_rows=int(len(df)),
            valid_rows=0,
            inserted_rows=0,
            updated_rows=0,
            skipped_rows=int(len(df)),
            issues=issues,
            message="Required column mappings are missing.",
        )

    wards = db.query(Ward).filter(Ward.city_id == city.city_id).all()
    ward_lookup: dict[str, Ward] = {}
    for w in wards:
        ward_lookup[w.ward_name.strip().lower()] = w
        if w.ward_code:
            ward_lookup[w.ward_code.strip().lower()] = w

    seen_keys: set[tuple[int, date]] = set()
    valid_records: list[dict[str, Any]] = []

    for idx, row in df.iterrows():
        row_num = int(idx) + 2  # 1-indexed + header
        row_errors = False

        raw_ward = row[column_mapping["ward_name"]]
        if pd.isna(raw_ward) or str(raw_ward).strip() == "":
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="ward_name",
                    message="Missing ward identifier.",
                )
            )
            continue

        ward_key = str(raw_ward).strip().lower()
        ward = ward_lookup.get(ward_key)
        if ward is None:
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="ward_name",
                    message=f"Ward '{raw_ward}' does not exist in city '{city.city_name}'. Upload ward GeoJSON first.",
                )
            )
            continue

        raw_date = row[column_mapping["observation_date"]]
        if pd.isna(raw_date):
            issues.append(
                ValidationIssue(row_number=row_num, field="observation_date", message="Missing observation date.")
            )
            continue
        try:
            parsed_date = pd.to_datetime(str(raw_date).strip(), errors="raise").date()
        except Exception:
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="observation_date",
                    message=f"Invalid observation_date '{raw_date}'. Expected YYYY-MM-DD.",
                )
            )
            continue

        dedup_key = (ward.ward_id, parsed_date)
        if dedup_key in seen_keys:
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="observation_date",
                    message=f"Duplicate record in upload for ward '{ward.ward_name}' on {parsed_date.isoformat()}.",
                )
            )
            continue
        seen_keys.add(dedup_key)

        numeric_values: dict[str, float] = {}
        for num_field in ["average_lst", "maximum_lst", "minimum_lst", "ndvi", "vegetation_percentage"]:
            val = row[column_mapping[num_field]]
            if pd.isna(val):
                issues.append(
                    ValidationIssue(row_number=row_num, field=num_field, message=f"Missing value for {num_field}.")
                )
                row_errors = True
                break
            try:
                numeric_values[num_field] = float(val)
            except (TypeError, ValueError):
                issues.append(
                    ValidationIssue(
                        row_number=row_num,
                        field=num_field,
                        message=f"Invalid numeric value '{val}' for {num_field}.",
                    )
                )
                row_errors = True
                break
        if row_errors:
            continue

        avg_lst = numeric_values["average_lst"]
        max_lst = numeric_values["maximum_lst"]
        min_lst = numeric_values["minimum_lst"]
        ndvi = numeric_values["ndvi"]
        veg_pct = numeric_values["vegetation_percentage"]

        if not (-50.0 <= min_lst <= avg_lst <= max_lst <= 80.0):
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="average_lst",
                    message=(
                        f"Temperature order/range invalid (min={min_lst}, avg={avg_lst}, max={max_lst}). "
                        "Expected -50 <= min <= avg <= max <= 80 °C."
                    ),
                )
            )
            continue

        if not (-1.0 <= ndvi <= 1.0):
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="ndvi",
                    message=f"NDVI value {ndvi} out of valid range [-1.0, 1.0].",
                )
            )
            continue

        if not (0.0 <= veg_pct <= 100.0):
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="vegetation_percentage",
                    message=f"Vegetation percentage {veg_pct} out of valid range [0, 100].",
                )
            )
            continue

        valid_records.append(
            {
                "ward": ward,
                "observation_date": parsed_date,
                "average_lst": avg_lst,
                "maximum_lst": max_lst,
                "minimum_lst": min_lst,
                "ndvi": ndvi,
                "vegetation_percentage": veg_pct,
            }
        )

    total_rows = int(len(df))
    skipped_rows = total_rows - len(valid_records)
    has_errors = len(issues) > 0

    if dry_run or len(valid_records) == 0:
        status = "failed" if len(valid_records) == 0 else ("validated_with_warnings" if has_errors else "valid")
        return DatasetUploadResult(
            filename=filename,
            file_type="csv",
            validation_status=status,
            total_rows=total_rows,
            valid_rows=len(valid_records),
            inserted_rows=0,
            updated_rows=0,
            skipped_rows=skipped_rows,
            issues=issues[:100],
            message=(
                "Dry-run validation complete."
                if dry_run
                else "No valid rows found; nothing was imported."
            ),
        )

    inserted = 0
    updated = 0
    for rec in valid_records:
        ward = rec["ward"]
        existing_obs = (
            db.query(EnvironmentalData)
            .filter(
                EnvironmentalData.ward_id == ward.ward_id,
                EnvironmentalData.observation_date == rec["observation_date"],
                EnvironmentalData.data_source == data_source,
            )
            .first()
        )
        if existing_obs:
            existing_obs.average_lst = rec["average_lst"]
            existing_obs.maximum_lst = rec["maximum_lst"]
            existing_obs.minimum_lst = rec["minimum_lst"]
            existing_obs.ndvi = rec["ndvi"]
            existing_obs.vegetation_percentage = rec["vegetation_percentage"]
            existing_obs.satellite_sensor = satellite_sensor
            existing_obs.is_demonstration = is_demonstration
            updated += 1
        else:
            db.add(
                EnvironmentalData(
                    ward_id=ward.ward_id,
                    observation_date=rec["observation_date"],
                    average_lst=rec["average_lst"],
                    maximum_lst=rec["maximum_lst"],
                    minimum_lst=rec["minimum_lst"],
                    ndvi=rec["ndvi"],
                    vegetation_percentage=rec["vegetation_percentage"],
                    data_source=data_source,
                    satellite_sensor=satellite_sensor,
                    is_demonstration=is_demonstration,
                )
            )
            inserted += 1

        heat_cat, is_hotspot = classify_heat_category(rec["average_lst"], cfg)
        priority = round(
            max(0.0, (rec["average_lst"] - 30.0) * 4.5 + (30.0 - min(rec["vegetation_percentage"], 30.0)) * 1.4),
            2,
        )
        existing_ha = (
            db.query(HeatAnalysis)
            .filter(
                HeatAnalysis.ward_id == ward.ward_id,
                HeatAnalysis.analysis_date == rec["observation_date"],
            )
            .first()
        )
        metrics_payload = {
            "average_lst": rec["average_lst"],
            "maximum_lst": rec["maximum_lst"],
            "vegetation_percentage": rec["vegetation_percentage"],
            "ndvi": rec["ndvi"],
            "data_source": data_source,
            "is_demonstration": is_demonstration,
        }
        if existing_ha:
            existing_ha.heat_category = heat_cat
            existing_ha.hotspot_status = is_hotspot
            existing_ha.priority_score = priority
            existing_ha.supporting_metrics = metrics_payload
        else:
            db.add(
                HeatAnalysis(
                    ward_id=ward.ward_id,
                    analysis_date=rec["observation_date"],
                    heat_category=heat_cat,
                    hotspot_status=is_hotspot,
                    priority_score=priority,
                    supporting_metrics=metrics_payload,
                )
            )

    status = "imported_with_warnings" if has_errors else "valid"
    upload_log = DatasetUpload(
        city_id=city.city_id,
        filename=filename,
        file_type="csv",
        data_source=data_source,
        is_demonstration=is_demonstration,
        record_count=inserted + updated,
        validation_status=status,
        validation_summary={
            "total_rows": total_rows,
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped_rows,
            "issue_count": len(issues),
        },
    )
    db.add(upload_log)
    db.commit()
    db.refresh(upload_log)

    return DatasetUploadResult(
        upload_id=upload_log.upload_id,
        filename=filename,
        file_type="csv",
        validation_status=status,
        total_rows=total_rows,
        valid_rows=len(valid_records),
        inserted_rows=inserted,
        updated_rows=updated,
        skipped_rows=skipped_rows,
        issues=issues[:100],
        message=f"Processed {len(valid_records)} valid record(s) ({inserted} inserted, {updated} updated, {skipped_rows} skipped).",
    )


def process_and_import_geojson(
    db: Session,
    city: City,
    content: bytes,
    filename: str,
    ward_name_property: str = "ward_name",
    ward_code_property: str = "ward_code",
    data_source: str = "Uploaded Municipal GeoJSON",
    is_demonstration: bool = False,
) -> DatasetUploadResult:
    issues: list[ValidationIssue] = []

    try:
        raw = json.loads(content.decode("utf-8"))
    except Exception as exc:
        return DatasetUploadResult(
            filename=filename,
            file_type="geojson",
            validation_status="failed",
            total_rows=0,
            valid_rows=0,
            inserted_rows=0,
            updated_rows=0,
            skipped_rows=0,
            issues=[ValidationIssue(severity="error", message=f"Invalid JSON/GeoJSON: {exc}")],
            message="GeoJSON parsing failed.",
        )

    features = raw.get("features")
    if raw.get("type") != "FeatureCollection" or not isinstance(features, list):
        return DatasetUploadResult(
            filename=filename,
            file_type="geojson",
            validation_status="failed",
            total_rows=0,
            valid_rows=0,
            inserted_rows=0,
            updated_rows=0,
            skipped_rows=0,
            issues=[ValidationIssue(severity="error", message="GeoJSON must be a FeatureCollection with a features list.")],
            message="Invalid GeoJSON structure.",
        )

    valid_features: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for idx, feat in enumerate(features):
        row_num = idx + 1
        props = feat.get("properties") or {}
        geom_json = feat.get("geometry")

        ward_name = props.get(ward_name_property) or props.get("name") or props.get("WARD_NAME")
        if not ward_name or str(ward_name).strip() == "":
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field=ward_name_property,
                    message=f"Feature #{row_num} missing ward identifier property '{ward_name_property}'.",
                )
            )
            continue

        norm_name = str(ward_name).strip()
        if norm_name.lower() in seen_names:
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field=ward_name_property,
                    message=f"Duplicate ward '{norm_name}' in GeoJSON.",
                )
            )
            continue
        seen_names.add(norm_name.lower())

        if not geom_json:
            issues.append(
                ValidationIssue(row_number=row_num, field="geometry", message=f"Ward '{norm_name}' has null geometry.")
            )
            continue

        try:
            geom = shape(geom_json)
        except Exception as exc:
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="geometry",
                    message=f"Ward '{norm_name}' geometry cannot be parsed: {exc}",
                )
            )
            continue

        if geom.is_empty or not geom.is_valid:
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="geometry",
                    message=f"Ward '{norm_name}' has an empty or topologically invalid geometry.",
                )
            )
            continue

        if geom.geom_type not in ("Polygon", "MultiPolygon"):
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="geometry",
                    message=f"Ward '{norm_name}' must be Polygon or MultiPolygon (got {geom.geom_type}).",
                )
            )
            continue

        minx, miny, maxx, maxy = geom.bounds
        if not (-180.0 <= minx <= maxx <= 180.0 and -90.0 <= miny <= maxy <= 90.0):
            issues.append(
                ValidationIssue(
                    row_number=row_num,
                    field="geometry",
                    message=f"Ward '{norm_name}' coordinates outside valid WGS84 lon/lat bounds.",
                )
            )
            continue

        valid_features.append(
            {
                "ward_name": norm_name,
                "ward_code": str(props.get(ward_code_property)).strip() if props.get(ward_code_property) else None,
                "land_use_type": str(props.get("land_use_type")).strip() if props.get("land_use_type") else None,
                "population_density": float(props["population_density"]) if props.get("population_density") is not None else None,
                "geom": geom,
                "geometry": mapping(geom),
                "centroid": geom.centroid,
            }
        )

    total = len(features)
    skipped = total - len(valid_features)
    if not valid_features:
        return DatasetUploadResult(
            filename=filename,
            file_type="geojson",
            validation_status="failed",
            total_rows=total,
            valid_rows=0,
            inserted_rows=0,
            updated_rows=0,
            skipped_rows=skipped,
            issues=issues[:100],
            message="No valid ward polygon features found in GeoJSON.",
        )

    # Vectorize equal-area projection across all features once instead of per-feature GeoDataFrames
    areas_sq_m = gpd.GeoSeries([vf["geom"] for vf in valid_features], crs="EPSG:4326").to_crs("EPSG:6933").area
    for vf, area_m2 in zip(valid_features, areas_sq_m):
        vf["area_sq_km"] = round(float(area_m2) / 1_000_000.0, 3)

    inserted = 0
    updated = 0
    centroids_lat = []
    centroids_lon = []

    for vf in valid_features:
        centroids_lon.append(vf["centroid"].x)
        centroids_lat.append(vf["centroid"].y)
        existing = (
            db.query(Ward)
            .filter(Ward.city_id == city.city_id, Ward.ward_name == vf["ward_name"])
            .first()
        )
        if existing:
            existing.ward_boundary = vf["geometry"]
            existing.area_sq_km = vf["area_sq_km"]
            if vf["ward_code"]:
                existing.ward_code = vf["ward_code"]
            if vf["land_use_type"]:
                existing.land_use_type = vf["land_use_type"]
            if vf["population_density"] is not None:
                existing.population_density = vf["population_density"]
            updated += 1
        else:
            db.add(
                Ward(
                    city_id=city.city_id,
                    ward_code=vf["ward_code"],
                    ward_name=vf["ward_name"],
                    area_sq_km=vf["area_sq_km"],
                    land_use_type=vf["land_use_type"],
                    population_density=vf["population_density"],
                    ward_boundary=vf["geometry"],
                )
            )
            inserted += 1

    if (city.center_lat is None or city.center_lon is None) and centroids_lat:
        city.center_lat = round(float(np.mean(centroids_lat)), 5)
        city.center_lon = round(float(np.mean(centroids_lon)), 5)

    status = "imported_with_warnings" if issues else "valid"
    upload_log = DatasetUpload(
        city_id=city.city_id,
        filename=filename,
        file_type="geojson",
        data_source=data_source,
        is_demonstration=is_demonstration,
        record_count=inserted + updated,
        validation_status=status,
        validation_summary={
            "total_features": total,
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped,
            "issue_count": len(issues),
        },
    )
    db.add(upload_log)
    db.commit()
    db.refresh(upload_log)

    return DatasetUploadResult(
        upload_id=upload_log.upload_id,
        filename=filename,
        file_type="geojson",
        validation_status=status,
        total_rows=total,
        valid_rows=len(valid_features),
        inserted_rows=inserted,
        updated_rows=updated,
        skipped_rows=skipped,
        issues=issues[:100],
        message=f"Imported {len(valid_features)} ward boundary polygon(s) ({inserted} created, {updated} updated).",
    )


def compute_zonal_raster_stats(raster_path: str, ward_geojson: dict[str, Any]) -> dict[str, float]:
    """Compute zonal mean/max/min from a GeoTIFF raster (e.g., Landsat ST_B10 or NDVI) over a ward polygon."""
    geom = [shape(ward_geojson)]
    with rasterio.open(raster_path) as src:
        out_image, _ = rasterio_mask(src, geom, crop=True, nodata=src.nodata)
        band = out_image[0].astype(float)
        if src.nodata is not None:
            band = np.where(band == src.nodata, np.nan, band)
        valid = band[~np.isnan(band)]
        if valid.size == 0:
            raise ValueError("No valid raster pixels intersect the provided ward polygon.")
        return {
            "mean": float(np.mean(valid)),
            "max": float(np.max(valid)),
            "min": float(np.min(valid)),
            "pixel_count": int(valid.size),
        }
