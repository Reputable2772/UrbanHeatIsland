from datetime import date
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.models import City, EnvironmentalData, Ward
from app.services.analytics import classify_heat_category


def _compute_priority_score(avg_lst: float, veg_pct: float, ndvi: float) -> float:
    """Combine surface heat severity and vegetation deficit into a 0-100 prioritization score."""
    heat_component = max(0.0, (avg_lst - 30.0) * 3.8)
    veg_deficit = max(0.0, (30.0 - min(veg_pct, 30.0)) * 1.4)
    ndvi_deficit = max(0.0, (0.35 - min(ndvi, 0.35)) * 45.0)
    return round(min(100.0, heat_component + veg_deficit + ndvi_deficit), 2)


def _explain_hotspot_flag(
    ward: Ward,
    rec: EnvironmentalData,
    city_mean_lst: float,
    heat_cat: str,
    is_hotspot: bool,
    hot_threshold: float,
) -> list[str]:
    reasons: list[str] = []
    delta = rec.average_lst - city_mean_lst
    if is_hotspot:
        reasons.append(
            f"Mean Land Surface Temperature ({rec.average_lst:.2f}°C) exceeds the {hot_threshold:.1f}°C threshold "
            f"and is {delta:+.2f}°C vs. city mean ({city_mean_lst:.2f}°C)."
        )
    else:
        reasons.append(
            f"Mean LST ({rec.average_lst:.2f}°C, category '{heat_cat}') is below the {hot_threshold:.1f}°C hotspot threshold "
            f"({delta:+.2f}°C vs. city mean)."
        )
    if rec.maximum_lst >= hot_threshold + 4.0:
        reasons.append(f"Peak surface hotspots reach {rec.maximum_lst:.2f}°C (intra-ward range {rec.maximum_lst - rec.minimum_lst:.2f}°C).")
    if rec.vegetation_percentage < 15.0:
        reasons.append(
            f"Critically low vegetation coverage ({rec.vegetation_percentage:.1f}%, NDVI {rec.ndvi:.3f}) limits evaporative cooling."
        )
    elif rec.vegetation_percentage < 25.0:
        reasons.append(
            f"Moderate-low vegetation coverage ({rec.vegetation_percentage:.1f}%, NDVI {rec.ndvi:.3f}) offers partial cooling."
        )
    if ward.land_use_type:
        reasons.append(f"Dominant land use: {ward.land_use_type}.")
    return reasons


def identify_hotspots(
    db: Session,
    city_id: int,
    observation_date: Optional[date] = None,
    min_lst: Optional[float] = None,
    max_lst: Optional[float] = None,
    threshold_override: Optional[float] = None,
) -> dict[str, Any]:
    """Rank wards by surface temperature and prioritize heat hotspots combining LST + vegetation deficit."""
    cfg = get_settings()
    hot_threshold = threshold_override if threshold_override is not None else cfg.hotspot_high_threshold

    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        return {"error": f"City with id {city_id} not found"}

    wards = db.query(Ward).filter(Ward.city_id == city_id).all()
    if not wards:
        return {
            "city_id": city_id,
            "city_name": city.city_name,
            "is_demonstration": city.is_demonstration,
            "hotspots": [],
            "all_wards_ranked": [],
            "note": "No wards registered for this city.",
        }

    ward_map = {w.ward_id: w for w in wards}
    query = db.query(EnvironmentalData).filter(EnvironmentalData.ward_id.in_(list(ward_map.keys())))
    if observation_date:
        query = query.filter(EnvironmentalData.observation_date == observation_date)
    records = query.order_by(EnvironmentalData.observation_date.desc()).all()

    latest_by_ward: dict[int, EnvironmentalData] = {}
    for rec in records:
        if rec.ward_id not in latest_by_ward:
            latest_by_ward[rec.ward_id] = rec

    if not latest_by_ward:
        return {
            "city_id": city_id,
            "city_name": city.city_name,
            "is_demonstration": city.is_demonstration,
            "observation_date": observation_date.isoformat() if observation_date else None,
            "hotspots": [],
            "all_wards_ranked": [],
            "note": "No environmental observations found for the selected filter.",
        }

    city_mean_lst = sum(r.average_lst for r in latest_by_ward.values()) / len(latest_by_ward)
    ranked: list[dict[str, Any]] = []

    for wid, rec in latest_by_ward.items():
        if min_lst is not None and rec.average_lst < min_lst:
            continue
        if max_lst is not None and rec.average_lst > max_lst:
            continue

        ward = ward_map[wid]
        if threshold_override is not None:
            if rec.average_lst >= cfg.hotspot_extreme_threshold:
                heat_cat = "Extremely Hot"
            elif rec.average_lst >= hot_threshold:
                heat_cat = "Hot"
            elif rec.average_lst >= cfg.hotspot_moderate_threshold:
                heat_cat = "Moderately Warm"
            else:
                heat_cat = "Cool"
            is_hotspot = rec.average_lst >= hot_threshold
        else:
            heat_cat, is_hotspot = classify_heat_category(rec.average_lst, cfg)

        priority_score = _compute_priority_score(
            rec.average_lst, rec.vegetation_percentage, rec.ndvi
        )
        reasons = _explain_hotspot_flag(
            ward=ward,
            rec=rec,
            city_mean_lst=city_mean_lst,
            heat_cat=heat_cat,
            is_hotspot=is_hotspot,
            hot_threshold=hot_threshold,
        )

        ranked.append(
            {
                "ward_id": wid,
                "ward_code": ward.ward_code,
                "ward_name": ward.ward_name,
                "land_use_type": ward.land_use_type,
                "population_density": ward.population_density,
                "observation_date": rec.observation_date.isoformat(),
                "average_lst": round(rec.average_lst, 2),
                "maximum_lst": round(rec.maximum_lst, 2),
                "minimum_lst": round(rec.minimum_lst, 2),
                "vegetation_percentage": round(rec.vegetation_percentage, 2),
                "ndvi": round(rec.ndvi, 3),
                "heat_category": heat_cat,
                "hotspot_status": is_hotspot,
                "priority_score": priority_score,
                "delta_vs_city_mean": round(rec.average_lst - city_mean_lst, 2),
                "reasons": reasons,
                "data_source": rec.data_source,
                "is_demonstration": rec.is_demonstration,
            }
        )

    ranked.sort(key=lambda item: (item["average_lst"], item["priority_score"]), reverse=True)
    for idx, item in enumerate(ranked, start=1):
        item["temperature_rank"] = idx

    hotspots = [item for item in ranked if item["hotspot_status"]]

    return {
        "city_id": city_id,
        "city_name": city.city_name,
        "is_demonstration": city.is_demonstration,
        "observation_date": observation_date.isoformat()
        if observation_date
        else max(r.observation_date for r in latest_by_ward.values()).isoformat(),
        "hot_threshold_celsius": hot_threshold,
        "city_mean_lst": round(city_mean_lst, 2),
        "total_wards_evaluated": len(ranked),
        "hotspot_count": len(hotspots),
        "hotspots": hotspots,
        "all_wards_ranked": ranked,
        "scientific_caveat": (
            "Satellite Land Surface Temperature (LST) measures ground/roof surface skin temperature, "
            "which is typically higher than shaded pedestrian air temperature. Surface hotspot flags "
            "prioritize urban cooling interventions and do not by themselves measure human heat-stroke exposure."
        ),
    }
