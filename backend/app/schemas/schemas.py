from datetime import date, datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class CityCreate(BaseModel):
    city_name: str = Field(..., min_length=2, max_length=120)
    state: str = Field(..., min_length=2, max_length=120)
    country: str = Field(..., min_length=2, max_length=120)
    is_demonstration: bool = False
    description: Optional[str] = None
    center_lat: Optional[float] = None
    center_lon: Optional[float] = None


class CityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    city_id: int
    city_name: str
    state: str
    country: str
    is_demonstration: bool
    description: Optional[str] = None
    center_lat: Optional[float] = None
    center_lon: Optional[float] = None
    ward_count: int = 0
    observation_count: int = 0
    latest_observation_date: Optional[date] = None


class WardSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ward_id: int
    city_id: int
    ward_code: Optional[str] = None
    ward_name: str
    area_sq_km: Optional[float] = None
    population_density: Optional[float] = None
    land_use_type: Optional[str] = None
    has_boundary: bool = False
    latest_average_lst: Optional[float] = None
    latest_maximum_lst: Optional[float] = None
    latest_minimum_lst: Optional[float] = None
    latest_ndvi: Optional[float] = None
    latest_vegetation_percentage: Optional[float] = None
    heat_category: Optional[str] = None
    hotspot_status: Optional[bool] = None
    latest_observation_date: Optional[date] = None


class TemperatureBucket(BaseModel):
    range_label: str
    category: str
    ward_count: int


class HotspotBucket(BaseModel):
    category: str
    count: int
    color_token: str


class WardChartMetric(BaseModel):
    ward_id: int
    ward_name: str
    average_lst: float
    maximum_lst: float
    minimum_lst: float
    vegetation_percentage: float
    ndvi: float
    heat_category: str
    hotspot_status: bool


class HistoricalTrendPoint(BaseModel):
    period: str
    average_lst: float
    maximum_lst: float
    minimum_lst: float
    average_vegetation_percentage: float
    average_ndvi: float
    observation_count: int


class DashboardStats(BaseModel):
    average_lst: Optional[float] = None
    highest_lst: Optional[float] = None
    highest_lst_ward: Optional[str] = None
    lowest_lst: Optional[float] = None
    lowest_lst_ward: Optional[str] = None
    total_wards_analyzed: int = 0
    hotspot_count: int = 0
    average_vegetation_percentage: Optional[float] = None
    average_ndvi: Optional[float] = None
    latest_observation_date: Optional[date] = None
    earliest_observation_date: Optional[date] = None
    total_observations: int = 0


class DashboardResponse(BaseModel):
    city: CityOut
    has_data: bool
    data_provenance: list[str]
    date_filter_start: Optional[date] = None
    date_filter_end: Optional[date] = None
    stats: DashboardStats
    temperature_distribution: list[TemperatureBucket]
    hotspot_distribution: list[HotspotBucket]
    vegetation_chart: list[WardChartMetric]
    historical_trend: list[HistoricalTrendPoint]
    ward_ranking: list[WardChartMetric]
    environmental_insights: list[str]


class CredentialStatus(BaseModel):
    service: str
    configured: bool
    role: str
    notes: str


class SystemStatusResponse(BaseModel):
    status: str
    database_backend: str
    postgis_active: bool
    thresholds_celsius: dict[str, float]
    credentials: list[CredentialStatus]
    notifications: list[dict[str, Any]]


# --- Phase 2: Heatmap, Validation & Datasets ---

class HeatmapResponse(BaseModel):
    city: CityOut
    selected_date: Optional[date] = None
    available_dates: list[date]
    thresholds_celsius: dict[str, float]
    feature_collection: dict[str, Any]
    ward_count: int
    hotspot_count: int


class ValidationIssue(BaseModel):
    row_number: Optional[int] = None
    field: Optional[str] = None
    severity: str = "error"
    message: str


class DatasetPreviewResponse(BaseModel):
    filename: str
    file_type: str
    row_count: int
    columns: list[str]
    suggested_mapping: dict[str, Optional[str]]
    sample_rows: list[dict[str, Any]]
    issues: list[ValidationIssue]


class DatasetUploadResult(BaseModel):
    upload_id: Optional[int] = None
    filename: str
    file_type: str
    validation_status: str
    total_rows: int
    valid_rows: int
    inserted_rows: int
    updated_rows: int
    skipped_rows: int
    issues: list[ValidationIssue]
    message: str


class DatasetUploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    upload_id: int
    city_id: Optional[int] = None
    filename: str
    file_type: str
    data_source: str
    is_demonstration: bool
    record_count: int
    validation_status: str
    validation_summary: Optional[dict[str, Any]] = None
    uploaded_at: datetime


class SatelliteConnectorOut(BaseModel):
    id: str
    name: str
    provider: str
    provides_lst: bool
    provides_ndvi: bool
    configured: bool
    status_message: str
    setup_env_vars: list[str]
    scientific_notes: str
