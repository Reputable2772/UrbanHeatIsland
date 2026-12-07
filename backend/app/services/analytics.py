from collections import defaultdict
from datetime import date
from typing import Any, Optional

import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.models import City, EnvironmentalData, Ward
from app.schemas.schemas import (
    CityOut,
    DashboardResponse,
    DashboardStats,
    HistoricalTrendPoint,
    HotspotBucket,
    TemperatureBucket,
    WardChartMetric,
    WardSummaryOut,
)


def classify_heat_category(avg_lst: float, settings: Optional[Settings] = None) -> tuple[str, bool]:
    """Classify surface temperature (LST) into heat categories and hotspot flag."""
    cfg = settings or get_settings()
    if avg_lst >= cfg.hotspot_extreme_threshold:
        return "Extremely Hot", True
    if avg_lst >= cfg.hotspot_high_threshold:
        return "Hot", True
    if avg_lst >= cfg.hotspot_moderate_threshold:
        return "Moderately Warm", False
    return "Cool", False


def build_city_out(db: Session, city: City) -> CityOut:
    ward_count = db.query(func.count(Ward.ward_id)).filter(Ward.city_id == city.city_id).scalar() or 0
    obs_agg = (
        db.query(
            func.count(EnvironmentalData.record_id),
            func.max(EnvironmentalData.observation_date),
        )
        .join(Ward, EnvironmentalData.ward_id == Ward.ward_id)
        .filter(Ward.city_id == city.city_id)
        .one()
    )
    return CityOut(
        city_id=city.city_id,
        city_name=city.city_name,
        state=city.state,
        country=city.country,
        is_demonstration=city.is_demonstration,
        description=city.description,
        center_lat=city.center_lat,
        center_lon=city.center_lon,
        ward_count=int(ward_count),
        observation_count=int(obs_agg[0] or 0),
        latest_observation_date=obs_agg[1],
    )


def get_city_wards_summary(
    db: Session,
    city_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> list[WardSummaryOut]:
    cfg = get_settings()
    wards = (
        db.query(Ward)
        .filter(Ward.city_id == city_id)
        .order_by(Ward.ward_name.asc())
        .all()
    )
    if not wards:
        return []

    ward_ids = [w.ward_id for w in wards]
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(ward_ids))
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)
    records = query.order_by(EnvironmentalData.observation_date.desc()).all()

    latest_by_ward: dict[int, EnvironmentalData] = {}
    for rec in records:
        if rec.ward_id not in latest_by_ward:
            latest_by_ward[rec.ward_id] = rec

    results: list[WardSummaryOut] = []
    for ward in wards:
        rec = latest_by_ward.get(ward.ward_id)
        heat_category: Optional[str] = None
        hotspot_status: Optional[bool] = None
        if rec is not None:
            heat_category, hotspot_status = classify_heat_category(rec.average_lst, cfg)

        results.append(
            WardSummaryOut(
                ward_id=ward.ward_id,
                city_id=ward.city_id,
                ward_code=ward.ward_code,
                ward_name=ward.ward_name,
                area_sq_km=ward.area_sq_km,
                population_density=ward.population_density,
                land_use_type=ward.land_use_type,
                has_boundary=ward.ward_boundary is not None,
                latest_average_lst=round(rec.average_lst, 2) if rec else None,
                latest_maximum_lst=round(rec.maximum_lst, 2) if rec else None,
                latest_minimum_lst=round(rec.minimum_lst, 2) if rec else None,
                latest_ndvi=round(rec.ndvi, 3) if rec else None,
                latest_vegetation_percentage=round(rec.vegetation_percentage, 2) if rec else None,
                heat_category=heat_category,
                hotspot_status=hotspot_status,
                latest_observation_date=rec.observation_date if rec else None,
            )
        )
    return results


def get_city_dashboard(
    db: Session,
    city: City,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> DashboardResponse:
    cfg = get_settings()
    city_out = build_city_out(db, city)

    wards = db.query(Ward).filter(Ward.city_id == city.city_id).all()
    ward_map = {w.ward_id: w for w in wards}

    if not wards:
        return DashboardResponse(
            city=city_out,
            has_data=False,
            data_provenance=[],
            date_filter_start=start_date,
            date_filter_end=end_date,
            stats=DashboardStats(),
            temperature_distribution=[],
            hotspot_distribution=[],
            vegetation_chart=[],
            historical_trend=[],
            ward_ranking=[],
            environmental_insights=[
                "No wards or environmental datasets are currently stored for this city. "
                "Upload ward GeoJSON boundaries and CSV observations in Data Management, or load the synthetic demonstration dataset in Phase 2."
            ],
        )

    query = (
        db.query(EnvironmentalData)
        .filter(EnvironmentalData.ward_id.in_(list(ward_map.keys())))
    )
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)

    records = query.order_by(EnvironmentalData.observation_date.asc()).all()
    if not records:
        return DashboardResponse(
            city=city_out,
            has_data=False,
            data_provenance=[],
            date_filter_start=start_date,
            date_filter_end=end_date,
            stats=DashboardStats(),
            temperature_distribution=[],
            hotspot_distribution=[],
            vegetation_chart=[],
            historical_trend=[],
            ward_ranking=[],
            environmental_insights=[
                "No environmental observations match the selected date range."
            ],
        )

    provenance = sorted({rec.data_source for rec in records})

    # Latest observation per ward within the selected window drives snapshot metrics
    latest_by_ward: dict[int, EnvironmentalData] = {}
    for rec in records:
        prev = latest_by_ward.get(rec.ward_id)
        if prev is None or rec.observation_date >= prev.observation_date:
            latest_by_ward[rec.ward_id] = rec

    ward_metrics: list[WardChartMetric] = []
    category_counts = {
        "Cool": 0,
        "Moderately Warm": 0,
        "Hot": 0,
        "Extremely Hot": 0,
    }
    for wid, rec in latest_by_ward.items():
        ward = ward_map[wid]
        cat, is_hotspot = classify_heat_category(rec.average_lst, cfg)
        category_counts[cat] += 1
        ward_metrics.append(
            WardChartMetric(
                ward_id=wid,
                ward_name=ward.ward_name,
                average_lst=round(rec.average_lst, 2),
                maximum_lst=round(rec.maximum_lst, 2),
                minimum_lst=round(rec.minimum_lst, 2),
                vegetation_percentage=round(rec.vegetation_percentage, 2),
                ndvi=round(rec.ndvi, 3),
                heat_category=cat,
                hotspot_status=is_hotspot,
            )
        )

    ward_ranking = sorted(ward_metrics, key=lambda m: m.average_lst, reverse=True)
    vegetation_chart = sorted(ward_metrics, key=lambda m: m.vegetation_percentage, reverse=True)

    # Overall statistics from selected records / latest ward snapshot
    avg_lst = sum(m.average_lst for m in ward_metrics) / len(ward_metrics)
    avg_veg = sum(m.vegetation_percentage for m in ward_metrics) / len(ward_metrics)
    avg_ndvi = sum(m.ndvi for m in ward_metrics) / len(ward_metrics)
    hotspot_count = sum(1 for m in ward_metrics if m.hotspot_status)

    highest_rec = max(records, key=lambda r: r.maximum_lst)
    lowest_rec = min(records, key=lambda r: r.minimum_lst)
    latest_obs_date = max(r.observation_date for r in records)
    earliest_obs_date = min(r.observation_date for r in records)

    stats = DashboardStats(
        average_lst=round(avg_lst, 2),
        highest_lst=round(highest_rec.maximum_lst, 2),
        highest_lst_ward=ward_map[highest_rec.ward_id].ward_name,
        lowest_lst=round(lowest_rec.minimum_lst, 2),
        lowest_lst_ward=ward_map[lowest_rec.ward_id].ward_name,
        total_wards_analyzed=len(ward_metrics),
        hotspot_count=hotspot_count,
        average_vegetation_percentage=round(avg_veg, 2),
        average_ndvi=round(avg_ndvi, 3),
        latest_observation_date=latest_obs_date,
        earliest_observation_date=earliest_obs_date,
        total_observations=len(records),
    )

    temp_distribution = [
        TemperatureBucket(
            range_label=f"< {cfg.hotspot_moderate_threshold:.0f}°C",
            category="Cool",
            ward_count=category_counts["Cool"],
        ),
        TemperatureBucket(
            range_label=f"{cfg.hotspot_moderate_threshold:.0f}–{cfg.hotspot_high_threshold:.0f}°C",
            category="Moderately Warm",
            ward_count=category_counts["Moderately Warm"],
        ),
        TemperatureBucket(
            range_label=f"{cfg.hotspot_high_threshold:.0f}–{cfg.hotspot_extreme_threshold:.0f}°C",
            category="Hot",
            ward_count=category_counts["Hot"],
        ),
        TemperatureBucket(
            range_label=f">= {cfg.hotspot_extreme_threshold:.0f}°C",
            category="Extremely Hot",
            ward_count=category_counts["Extremely Hot"],
        ),
    ]

    hotspot_distribution = [
        HotspotBucket(category="Cool", count=category_counts["Cool"], color_token="green"),
        HotspotBucket(category="Moderately Warm", count=category_counts["Moderately Warm"], color_token="amber"),
        HotspotBucket(category="Hot", count=category_counts["Hot"], color_token="orange"),
        HotspotBucket(category="Extremely Hot", count=category_counts["Extremely Hot"], color_token="red"),
    ]

    # Monthly historical trend aggregated from actual records
    monthly: dict[str, list[EnvironmentalData]] = defaultdict(list)
    for rec in records:
        monthly[rec.observation_date.strftime("%Y-%m")].append(rec)

    historical_trend: list[HistoricalTrendPoint] = []
    for period in sorted(monthly.keys()):
        bucket = monthly[period]
        historical_trend.append(
            HistoricalTrendPoint(
                period=period,
                average_lst=round(sum(r.average_lst for r in bucket) / len(bucket), 2),
                maximum_lst=round(max(r.maximum_lst for r in bucket), 2),
                minimum_lst=round(min(r.minimum_lst for r in bucket), 2),
                average_vegetation_percentage=round(
                    sum(r.vegetation_percentage for r in bucket) / len(bucket), 2
                ),
                average_ndvi=round(sum(r.ndvi for r in bucket) / len(bucket), 3),
                observation_count=len(bucket),
            )
        )

    # Data-driven insights grounded strictly in retrieved values
    hottest = ward_ranking[0]
    coolest = ward_ranking[-1]
    spread = round(hottest.average_lst - coolest.average_lst, 2)
    low_veg_wards = [w for w in ward_metrics if w.vegetation_percentage < 15.0]

    insights = [
        f"Latest ward snapshot ({latest_obs_date.isoformat()}) shows a city-wide mean Land Surface Temperature (LST) of {stats.average_lst:.2f}°C across {stats.total_wards_analyzed} analyzed wards.",
        f"{hottest.ward_name} recorded the highest ward-level mean LST ({hottest.average_lst:.2f}°C, vegetation {hottest.vegetation_percentage:.1f}%), whereas {coolest.ward_name} recorded the lowest ({coolest.average_lst:.2f}°C, vegetation {coolest.vegetation_percentage:.1f}%), an intra-urban surface temperature spread of {spread:.2f}°C.",
        f"{hotspot_count} of {stats.total_wards_analyzed} wards exceed the {cfg.hotspot_high_threshold:.1f}°C hotspot threshold; note that satellite LST measures surface skin temperature rather than direct human air-temperature heat exposure.",
    ]
    if low_veg_wards:
        names = ", ".join(w.ward_name for w in sorted(low_veg_wards, key=lambda x: x.vegetation_percentage)[:4])
        insights.append(
            f"{len(low_veg_wards)} ward(s) fall below 15% vegetation coverage (including {names}), indicating limited vegetative cooling capacity."
        )
    if city.is_demonstration:
        insights.append(
            "Provenance notice: These values belong to a clearly labelled synthetic demonstration dataset and do not represent measured real-world city telemetry."
        )

    return DashboardResponse(
        city=city_out,
        has_data=True,
        data_provenance=provenance,
        date_filter_start=start_date,
        date_filter_end=end_date,
        stats=stats,
        temperature_distribution=temp_distribution,
        hotspot_distribution=hotspot_distribution,
        vegetation_chart=vegetation_chart,
        historical_trend=historical_trend,
        ward_ranking=ward_ranking,
        environmental_insights=insights,
    )



def _resolve_wards(
    db: Session,
    city_id: Optional[int] = None,
    ward_ids: Optional[list[int]] = None,
    ward_names: Optional[list[str]] = None,
) -> list[Ward]:
    query = db.query(Ward)
    if city_id is not None:
        query = query.filter(Ward.city_id == city_id)
    if ward_ids:
        query = query.filter(Ward.ward_id.in_(ward_ids))
    wards = query.order_by(Ward.ward_name.asc()).all()
    if ward_names:
        targets = [n.strip().lower() for n in ward_names if n.strip()]
        matched: list[Ward] = []
        for w in wards:
            wn = w.ward_name.lower()
            wc = (w.ward_code or "").lower()
            if any(t == wn or t == wc or t in wn for t in targets):
                matched.append(w)
        return matched
    return wards


def _list_missing_months(observed_dates: list[date]) -> list[str]:
    """Identify calendar months (YYYY-MM) with zero observations between earliest and latest record."""
    if len(observed_dates) < 2:
        return []
    earliest = min(observed_dates)
    latest = max(observed_dates)
    observed_ym = {(d.year, d.month) for d in observed_dates}
    missing: list[str] = []
    year, month = earliest.year, earliest.month
    while (year, month) <= (latest.year, latest.month):
        if (year, month) not in observed_ym:
            missing.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            month = 1
            year += 1
    return missing


def get_ward_statistics(
    db: Session,
    ward_id: Optional[int] = None,
    city_id: Optional[int] = None,
    ward_name: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Retrieve comprehensive environmental statistics for a single ward or all wards in a city."""
    cfg = get_settings()
    wards = _resolve_wards(
        db,
        city_id=city_id,
        ward_ids=[ward_id] if ward_id is not None else None,
        ward_names=[ward_name] if ward_name else None,
    )
    if not wards:
        return {"error": "No matching ward(s) found."}

    target_ids = [w.ward_id for w in wards]
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(target_ids))
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)
    records = query.order_by(EnvironmentalData.observation_date.asc()).all()

    by_ward: dict[int, list[EnvironmentalData]] = defaultdict(list)
    for rec in records:
        by_ward[rec.ward_id].append(rec)

    city_lookup = {
        c.city_id: c
        for c in db.query(City).filter(City.city_id.in_({w.city_id for w in wards})).all()
    }

    ward_stats: list[dict[str, Any]] = []
    for ward in wards:
        recs = by_ward.get(ward.ward_id, [])
        city = city_lookup.get(ward.city_id)
        if not recs:
            ward_stats.append(
                {
                    "ward_id": ward.ward_id,
                    "ward_code": ward.ward_code,
                    "ward_name": ward.ward_name,
                    "city_name": city.city_name if city else None,
                    "is_demonstration": city.is_demonstration if city else False,
                    "observation_count": 0,
                    "note": "No environmental observations recorded in the requested window.",
                }
            )
            continue

        latest = recs[-1]
        heat_cat, is_hotspot = classify_heat_category(latest.average_lst, cfg)
        avg_lst_mean = float(np.mean([r.average_lst for r in recs]))
        veg_mean = float(np.mean([r.vegetation_percentage for r in recs]))
        ndvi_mean = float(np.mean([r.ndvi for r in recs]))
        missing_months = _list_missing_months([r.observation_date for r in recs])

        ward_stats.append(
            {
                "ward_id": ward.ward_id,
                "ward_code": ward.ward_code,
                "ward_name": ward.ward_name,
                "city_id": ward.city_id,
                "city_name": city.city_name if city else None,
                "is_demonstration": latest.is_demonstration,
                "land_use_type": ward.land_use_type,
                "area_sq_km": ward.area_sq_km,
                "population_density": ward.population_density,
                "observation_count": len(recs),
                "earliest_observation_date": recs[0].observation_date.isoformat(),
                "latest_observation_date": latest.observation_date.isoformat(),
                "latest_average_lst": round(latest.average_lst, 2),
                "latest_maximum_lst": round(latest.maximum_lst, 2),
                "latest_minimum_lst": round(latest.minimum_lst, 2),
                "latest_vegetation_percentage": round(latest.vegetation_percentage, 2),
                "latest_ndvi": round(latest.ndvi, 3),
                "historical_mean_lst": round(avg_lst_mean, 2),
                "historical_peak_lst": round(max(r.maximum_lst for r in recs), 2),
                "historical_lowest_lst": round(min(r.minimum_lst for r in recs), 2),
                "historical_mean_vegetation_percentage": round(veg_mean, 2),
                "historical_mean_ndvi": round(ndvi_mean, 3),
                "heat_category": heat_cat,
                "hotspot_status": is_hotspot,
                "missing_calendar_months": missing_months,
                "data_sources": sorted({r.data_source for r in recs}),
            }
        )

    return {
        "count": len(ward_stats),
        "wards": ward_stats,
    }


def compare_wards(
    db: Session,
    ward_ids: Optional[list[int]] = None,
    city_id: Optional[int] = None,
    ward_names: Optional[list[str]] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Compare temperature, vegetation, NDVI, and hotspot status across two or more wards."""
    stats_payload = get_ward_statistics(
        db=db,
        city_id=city_id,
        start_date=start_date,
        end_date=end_date,
    ) if (not ward_ids and not ward_names) else None

    if stats_payload is None:
        wards = _resolve_wards(db, city_id=city_id, ward_ids=ward_ids, ward_names=ward_names)
        if not wards:
            return {"error": "No matching wards found to compare."}
        collected = []
        for w in wards:
            res = get_ward_statistics(db, ward_id=w.ward_id, start_date=start_date, end_date=end_date)
            if res.get("wards"):
                collected.append(res["wards"][0])
    else:
        collected = stats_payload.get("wards", [])

    with_data = [w for w in collected if w.get("observation_count", 0) > 0]
    if not with_data:
        return {"wards": collected, "error": "None of the selected wards have observation data."}

    hottest = max(with_data, key=lambda w: w["latest_average_lst"])
    coolest = min(with_data, key=lambda w: w["latest_average_lst"])
    greenest = max(with_data, key=lambda w: w["latest_vegetation_percentage"])
    least_green = min(with_data, key=lambda w: w["latest_vegetation_percentage"])

    return {
        "compared_count": len(with_data),
        "date_filter_start": start_date.isoformat() if start_date else None,
        "date_filter_end": end_date.isoformat() if end_date else None,
        "wards": with_data,
        "comparison_summary": {
            "hottest_ward": hottest["ward_name"],
            "hottest_latest_lst": hottest["latest_average_lst"],
            "coolest_ward": coolest["ward_name"],
            "coolest_latest_lst": coolest["latest_average_lst"],
            "temperature_difference_celsius": round(
                hottest["latest_average_lst"] - coolest["latest_average_lst"], 2
            ),
            "highest_vegetation_ward": greenest["ward_name"],
            "highest_vegetation_pct": greenest["latest_vegetation_percentage"],
            "lowest_vegetation_ward": least_green["ward_name"],
            "lowest_vegetation_pct": least_green["latest_vegetation_percentage"],
            "vegetation_gap_pct": round(
                greenest["latest_vegetation_percentage"] - least_green["latest_vegetation_percentage"],
                2,
            ),
        },
    }


def get_temperature_history(
    db: Session,
    city_id: Optional[int] = None,
    ward_id: Optional[int] = None,
    ward_ids: Optional[list[int]] = None,
    ward_name: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Compute monthly and yearly temperature & vegetation history plus explicit missing calendar periods."""
    selected_ids = list(ward_ids) if ward_ids else ([ward_id] if ward_id is not None else None)
    wards = _resolve_wards(
        db,
        city_id=city_id,
        ward_ids=selected_ids,
        ward_names=[ward_name] if ward_name else None,
    )
    if not wards:
        return {"error": "No matching wards found for historical analysis."}

    ward_map = {w.ward_id: w for w in wards}
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(list(ward_map.keys())))
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)
    records = query.order_by(EnvironmentalData.observation_date.asc()).all()

    if not records:
        return {
            "wards": [{"ward_id": w.ward_id, "ward_name": w.ward_name} for w in wards],
            "has_data": False,
            "monthly_series": [],
            "yearly_series": [],
            "ward_series": [],
            "missing_months": [],
            "note": "No historical observations exist for the selected wards and date range.",
        }

    monthly_buckets: dict[str, list[EnvironmentalData]] = defaultdict(list)
    yearly_buckets: dict[int, list[EnvironmentalData]] = defaultdict(list)
    by_ward_records: dict[int, list[EnvironmentalData]] = defaultdict(list)

    for rec in records:
        monthly_buckets[rec.observation_date.strftime("%Y-%m")].append(rec)
        yearly_buckets[rec.observation_date.year].append(rec)
        by_ward_records[rec.ward_id].append(rec)

    monthly_series = []
    for period in sorted(monthly_buckets.keys()):
        b = monthly_buckets[period]
        monthly_series.append(
            {
                "period": period,
                "average_lst": round(sum(r.average_lst for r in b) / len(b), 2),
                "maximum_lst": round(max(r.maximum_lst for r in b), 2),
                "minimum_lst": round(min(r.minimum_lst for r in b), 2),
                "average_vegetation_percentage": round(
                    sum(r.vegetation_percentage for r in b) / len(b), 2
                ),
                "average_ndvi": round(sum(r.ndvi for r in b) / len(b), 3),
                "observation_count": len(b),
            }
        )

    yearly_series = []
    for yr in sorted(yearly_buckets.keys()):
        b = yearly_buckets[yr]
        yearly_series.append(
            {
                "year": yr,
                "average_lst": round(sum(r.average_lst for r in b) / len(b), 2),
                "maximum_lst": round(max(r.maximum_lst for r in b), 2),
                "minimum_lst": round(min(r.minimum_lst for r in b), 2),
                "average_vegetation_percentage": round(
                    sum(r.vegetation_percentage for r in b) / len(b), 2
                ),
                "average_ndvi": round(sum(r.ndvi for r in b) / len(b), 3),
                "observation_count": len(b),
                "months_observed": sorted({r.observation_date.strftime("%Y-%m") for r in b}),
            }
        )

    # Multi-ward comparison rows aligned by observation date
    all_dates = sorted({r.observation_date for r in records})
    date_ward_lookup: dict[tuple[date, int], EnvironmentalData] = {
        (r.observation_date, r.ward_id): r for r in records
    }
    ward_comparison_timeline = []
    for dt in all_dates:
        row: dict[str, Any] = {"observation_date": dt.isoformat(), "period": dt.strftime("%Y-%m")}
        for w in wards:
            rec = date_ward_lookup.get((dt, w.ward_id))
            if rec:
                row[f"lst_{w.ward_id}"] = round(rec.average_lst, 2)
                row[f"veg_{w.ward_id}"] = round(rec.vegetation_percentage, 2)
                row[f"ndvi_{w.ward_id}"] = round(rec.ndvi, 3)
        ward_comparison_timeline.append(row)

    ward_summaries = []
    for w in wards:
        w_recs = by_ward_records.get(w.ward_id, [])
        if not w_recs:
            continue
        first_rec = w_recs[0]
        last_rec = w_recs[-1]
        ward_summaries.append(
            {
                "ward_id": w.ward_id,
                "ward_name": w.ward_name,
                "observation_count": len(w_recs),
                "earliest_date": first_rec.observation_date.isoformat(),
                "latest_date": last_rec.observation_date.isoformat(),
                "earliest_lst": round(first_rec.average_lst, 2),
                "latest_lst": round(last_rec.average_lst, 2),
                "lst_change": round(last_rec.average_lst - first_rec.average_lst, 2),
                "earliest_vegetation_pct": round(first_rec.vegetation_percentage, 2),
                "latest_vegetation_pct": round(last_rec.vegetation_percentage, 2),
                "vegetation_change_pct": round(
                    last_rec.vegetation_percentage - first_rec.vegetation_percentage, 2
                ),
            }
        )

    missing_months = _list_missing_months(all_dates)

    return {
        "has_data": True,
        "wards": [{"ward_id": w.ward_id, "ward_name": w.ward_name} for w in wards],
        "earliest_observation_date": all_dates[0].isoformat(),
        "latest_observation_date": all_dates[-1].isoformat(),
        "total_observations": len(records),
        "monthly_series": monthly_series,
        "yearly_series": yearly_series,
        "ward_comparison_timeline": ward_comparison_timeline,
        "ward_summaries": ward_summaries,
        "missing_months": missing_months,
        "missing_periods_note": (
            f"{len(missing_months)} calendar month(s) have no recorded observations between "
            f"{all_dates[0].strftime('%Y-%m')} and {all_dates[-1].strftime('%Y-%m')}; missing periods are never interpolated."
            if missing_months
            else "All calendar months in the observed range have at least one observation."
        ),
    }


def get_vegetation_statistics(
    db: Session,
    city_id: Optional[int] = None,
    ward_id: Optional[int] = None,
    insufficient_threshold_pct: float = 15.0,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Analyze ward vegetation coverage, NDVI distribution, and flag vegetation-deficit wards."""
    wards = _resolve_wards(
        db,
        city_id=city_id,
        ward_ids=[ward_id] if ward_id is not None else None,
    )
    if not wards:
        return {"error": "No matching wards found."}

    ward_map = {w.ward_id: w for w in wards}
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(list(ward_map.keys())))
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)
    records = query.order_by(EnvironmentalData.observation_date.desc()).all()

    latest_by_ward: dict[int, EnvironmentalData] = {}
    for rec in records:
        if rec.ward_id not in latest_by_ward:
            latest_by_ward[rec.ward_id] = rec

    if not latest_by_ward:
        return {"error": "No vegetation/NDVI observations available."}

    rows = []
    for wid, rec in latest_by_ward.items():
        w = ward_map[wid]
        insufficient = rec.vegetation_percentage < insufficient_threshold_pct
        rows.append(
            {
                "ward_id": wid,
                "ward_name": w.ward_name,
                "land_use_type": w.land_use_type,
                "observation_date": rec.observation_date.isoformat(),
                "vegetation_percentage": round(rec.vegetation_percentage, 2),
                "ndvi": round(rec.ndvi, 3),
                "average_lst": round(rec.average_lst, 2),
                "insufficient_vegetation": insufficient,
            }
        )

    rows.sort(key=lambda r: r["vegetation_percentage"])
    veg_vals = [r["vegetation_percentage"] for r in rows]
    ndvi_vals = [r["ndvi"] for r in rows]
    deficient = [r for r in rows if r["insufficient_vegetation"]]

    return {
        "ward_count": len(rows),
        "insufficient_threshold_pct": insufficient_threshold_pct,
        "mean_vegetation_percentage": round(float(np.mean(veg_vals)), 2),
        "mean_ndvi": round(float(np.mean(ndvi_vals)), 3),
        "lowest_vegetation_ward": rows[0],
        "highest_vegetation_ward": rows[-1],
        "insufficient_vegetation_count": len(deficient),
        "insufficient_vegetation_wards": deficient,
        "wards": rows,
    }


def calculate_temperature_variation(
    db: Session,
    city_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Compute spatial temperature variation across wards and temporal variation across dates."""
    wards = db.query(Ward).filter(Ward.city_id == city_id).all()
    if not wards:
        return {"error": f"No wards found for city id {city_id}."}

    ward_map = {w.ward_id: w for w in wards}
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(list(ward_map.keys())))
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)
    records = query.order_by(EnvironmentalData.observation_date.asc()).all()

    if not records:
        return {"error": "No temperature observations found."}

    latest_by_ward: dict[int, EnvironmentalData] = {}
    by_ward: dict[int, list[EnvironmentalData]] = defaultdict(list)
    for rec in records:
        latest_by_ward[rec.ward_id] = rec
        by_ward[rec.ward_id].append(rec)

    latest_lsts = [r.average_lst for r in latest_by_ward.values()]
    spatial_std = float(np.std(latest_lsts, ddof=0)) if len(latest_lsts) > 1 else 0.0
    spatial_range = max(latest_lsts) - min(latest_lsts)

    ward_variations = []
    for wid, recs in by_ward.items():
        avg_vals = [r.average_lst for r in recs]
        diurnal_spreads = [r.maximum_lst - r.minimum_lst for r in recs]
        ward_variations.append(
            {
                "ward_id": wid,
                "ward_name": ward_map[wid].ward_name,
                "temporal_std_lst": round(float(np.std(avg_vals, ddof=0)), 2) if len(avg_vals) > 1 else 0.0,
                "temporal_min_mean_lst": round(min(avg_vals), 2),
                "temporal_max_mean_lst": round(max(avg_vals), 2),
                "mean_intra_ward_spread": round(float(np.mean(diurnal_spreads)), 2),
            }
        )
    ward_variations.sort(key=lambda x: x["temporal_std_lst"], reverse=True)

    return {
        "city_id": city_id,
        "spatial_mean_lst": round(float(np.mean(latest_lsts)), 2),
        "spatial_std_dev_lst": round(spatial_std, 2),
        "spatial_inter_ward_range_lst": round(spatial_range, 2),
        "ward_variations": ward_variations,
    }


def analyze_vegetation_temperature_relationship(
    db: Session,
    city_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Quantify correlation and linear cooling slope between vegetation/NDVI and surface temperature."""
    wards = db.query(Ward).filter(Ward.city_id == city_id).all()
    if not wards:
        return {"error": f"No wards found for city id {city_id}."}

    ward_map = {w.ward_id: w for w in wards}
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(list(ward_map.keys())))
    if start_date:
        query = query.filter(EnvironmentalData.observation_date >= start_date)
    if end_date:
        query = query.filter(EnvironmentalData.observation_date <= end_date)
    records = query.order_by(EnvironmentalData.observation_date.desc()).all()

    latest_by_ward: dict[int, EnvironmentalData] = {}
    for rec in records:
        if rec.ward_id not in latest_by_ward:
            latest_by_ward[rec.ward_id] = rec

    if len(latest_by_ward) < 2:
        return {"error": "At least 2 wards with observations are required to compute correlation."}

    points = []
    veg_arr = []
    ndvi_arr = []
    lst_arr = []
    for wid, rec in latest_by_ward.items():
        veg_arr.append(rec.vegetation_percentage)
        ndvi_arr.append(rec.ndvi)
        lst_arr.append(rec.average_lst)
        points.append(
            {
                "ward_id": wid,
                "ward_name": ward_map[wid].ward_name,
                "vegetation_percentage": round(rec.vegetation_percentage, 2),
                "ndvi": round(rec.ndvi, 3),
                "average_lst": round(rec.average_lst, 2),
                "maximum_lst": round(rec.maximum_lst, 2),
            }
        )

    x_veg = np.array(veg_arr, dtype=float)
    x_ndvi = np.array(ndvi_arr, dtype=float)
    y_lst = np.array(lst_arr, dtype=float)

    veg_corr = float(np.corrcoef(x_veg, y_lst)[0, 1]) if np.std(x_veg) > 0 and np.std(y_lst) > 0 else 0.0
    ndvi_corr = float(np.corrcoef(x_ndvi, y_lst)[0, 1]) if np.std(x_ndvi) > 0 and np.std(y_lst) > 0 else 0.0

    slope_veg, intercept_veg = (
        np.polyfit(x_veg, y_lst, 1) if np.std(x_veg) > 0 else (0.0, float(np.mean(y_lst)))
    )
    cooling_per_10pct = float(slope_veg * 10.0)

    interpretation = (
        f"Pearson r = {veg_corr:.3f} (R² = {veg_corr**2:.3f}) between vegetation percentage and mean LST across {len(points)} wards; "
        f"linear trend indicates {cooling_per_10pct:+.2f}°C surface temperature difference per +10% vegetation coverage."
    )

    return {
        "city_id": city_id,
        "sample_size_wards": len(points),
        "pearson_r_vegetation_lst": round(veg_corr, 4),
        "r_squared_vegetation_lst": round(veg_corr ** 2, 4),
        "pearson_r_ndvi_lst": round(ndvi_corr, 4),
        "slope_lst_per_1pct_veg": round(float(slope_veg), 4),
        "estimated_lst_change_per_10pct_veg": round(cooling_per_10pct, 2),
        "intercept_lst": round(float(intercept_veg), 2),
        "interpretation": interpretation,
        "scatter_points": sorted(points, key=lambda p: p["vegetation_percentage"]),
    }
