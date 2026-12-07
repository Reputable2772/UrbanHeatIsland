from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.models import City, EnvironmentalData
from app.schemas.schemas import CredentialStatus, SystemStatusResponse

router = APIRouter(prefix="/api", tags=["System"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@router.get("/settings/status", response_model=SystemStatusResponse)
def get_system_status(db: Session = Depends(get_db)):
    settings = get_settings()
    postgis_active = False
    if settings.is_postgres:
        try:
            ver = db.execute(text("SELECT PostGIS_Version()")).scalar()
            postgis_active = bool(ver)
        except Exception:
            postgis_active = False

    credentials = [
        CredentialStatus(
            service=settings.llm_provider_label,
            configured=settings.openai_configured,
            role="AI Environmental Analyst (function-calling & report narrative)",
            notes=f"Model configured: {settings.openai_model}"
            + (f" via {settings.openai_base_url}" if settings.openai_base_url else "")
            if settings.openai_configured
            else "Set OPENAI_API_KEY or OPENAI_BASE_URL (e.g. Ollama) in .env.",
        ),
        CredentialStatus(
            service="NASA Earthdata (MODIS)",
            configured=settings.nasa_modis_configured,
            role="MOD11A1 / MYD11A1 daily & 8-day Land Surface Temperature",
            notes="Token configured."
            if settings.nasa_modis_configured
            else "Optional: set NASA_EARTHDATA_TOKEN in .env for MODIS ingestion.",
        ),
        CredentialStatus(
            service="USGS EROS (Landsat 8/9)",
            configured=settings.usgs_landsat_configured,
            role="Collection 2 Level-2 thermal surface temperature (ST_B10)",
            notes="Credentials configured."
            if settings.usgs_landsat_configured
            else "Optional: set USGS_EROS_USERNAME & USGS_EROS_TOKEN in .env for Landsat LST retrieval.",
        ),
        CredentialStatus(
            service="Copernicus Data Space (Sentinel-2)",
            configured=settings.sentinel2_configured,
            role="10m optical bands (B04/B08) for NDVI & vegetation analysis (non-thermal)",
            notes="Credentials configured. Note: Sentinel-2 does not provide thermal LST."
            if settings.sentinel2_configured
            else "Optional: set COPERNICUS_CLIENT_ID & COPERNICUS_CLIENT_SECRET in .env. Note: Sentinel-2 provides NDVI/vegetation only, not thermal LST.",
        ),
        CredentialStatus(
            service="Google Earth Engine",
            configured=settings.gee_configured,
            role="Cloud raster reduction for MODIS, Landsat 8/9 & Sentinel-2",
            notes="Service account key found."
            if settings.gee_configured
            else "Optional: set GEE_SERVICE_ACCOUNT & GEE_PRIVATE_KEY_PATH in .env.",
        ),
    ]

    city_count = db.query(City).count()
    obs_count = db.query(EnvironmentalData).count()
    notifications = []
    if city_count == 0 or obs_count == 0:
        notifications.append(
            {
                "id": "no-data",
                "severity": "info",
                "title": "No environmental datasets loaded",
                "message": "Database initialized. Use Data Management to upload GeoJSON/CSV files or load the default real-world cities.",
            }
        )
    if not settings.openai_configured:
        notifications.append(
            {
                "id": "openai-missing",
                "severity": "warning",
                "title": "LLM provider not configured",
                "message": "Set OPENAI_API_KEY or OPENAI_BASE_URL (e.g. Ollama) in .env before using the AI Environmental Analyst.",
            }
        )
    if not settings.is_postgres:
        notifications.append(
            {
                "id": "sqlite-mode",
                "severity": "info",
                "title": "Running in local SQLite spatial fallback mode",
                "message": "Set DATABASE_URL to PostgreSQL + PostGIS (see docker-compose.yml) for production spatial queries.",
            }
        )

    return SystemStatusResponse(
        status="operational",
        database_backend="PostgreSQL + PostGIS" if settings.is_postgres else "SQLite (GeoJSON/Shapely local mode)",
        postgis_active=postgis_active,
        thresholds_celsius={
            "moderately_warm": settings.hotspot_moderate_threshold,
            "hot": settings.hotspot_high_threshold,
            "extremely_hot": settings.hotspot_extreme_threshold,
        },
        credentials=credentials,
        notifications=notifications,
    )
