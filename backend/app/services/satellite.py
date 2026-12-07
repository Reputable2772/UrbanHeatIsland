from app.config import get_settings
from app.schemas.schemas import SatelliteConnectorOut


def get_satellite_connectors() -> list[SatelliteConnectorOut]:
    """Return status and scientific roles of satellite ingestion connectors without fabricating live fetches."""
    cfg = get_settings()
    return [
        SatelliteConnectorOut(
            id="usgs-landsat",
            name="USGS Landsat 8 & 9 (Collection 2 Level-2)",
            provider="USGS EROS M2M API",
            provides_lst=True,
            provides_ndvi=True,
            configured=cfg.usgs_landsat_configured,
            status_message=(
                "Credentials configured for USGS Landsat Collection 2 thermal retrieval."
                if cfg.usgs_landsat_configured
                else "Not configured. Live Landsat scenes have NOT been fetched; configure USGS_EROS_USERNAME & USGS_EROS_TOKEN."
            ),
            setup_env_vars=["USGS_EROS_USERNAME", "USGS_EROS_TOKEN"],
            scientific_notes=(
                "Provides 100m native (30m resampled) thermal infrared Land Surface Temperature (ST_B10) "
                "and optical bands for NDVI."
            ),
        ),
        SatelliteConnectorOut(
            id="nasa-modis",
            name="NASA MODIS (MOD11A1 / MYD11A1)",
            provider="NASA Earthdata CMR",
            provides_lst=True,
            provides_ndvi=True,
            configured=cfg.nasa_modis_configured,
            status_message=(
                "NASA Earthdata token configured."
                if cfg.nasa_modis_configured
                else "Not configured. Live MODIS tiles have NOT been fetched; configure NASA_EARTHDATA_TOKEN."
            ),
            setup_env_vars=["NASA_EARTHDATA_TOKEN"],
            scientific_notes=(
                "Provides daily and 8-day 1km Land Surface Temperature (Terra/Aqua) suitable for city-wide temporal trends."
            ),
        ),
        SatelliteConnectorOut(
            id="copernicus-sentinel2",
            name="Copernicus Sentinel-2 (MSI Level-2A)",
            provider="Copernicus Data Space Ecosystem",
            provides_lst=False,
            provides_ndvi=True,
            configured=cfg.sentinel2_configured,
            status_message=(
                "Copernicus credentials configured for 10m NDVI & vegetation mapping."
                if cfg.sentinel2_configured
                else "Not configured. Live Sentinel-2 products have NOT been fetched; configure COPERNICUS_CLIENT_ID & COPERNICUS_CLIENT_SECRET."
            ),
            setup_env_vars=["COPERNICUS_CLIENT_ID", "COPERNICUS_CLIENT_SECRET"],
            scientific_notes=(
                "IMPORTANT: Sentinel-2 is optical/NIR only (10m B04/B08 for NDVI & vegetation coverage) and does NOT directly measure thermal LST."
            ),
        ),
        SatelliteConnectorOut(
            id="google-earth-engine",
            name="Google Earth Engine (Cloud Zonal Pipeline)",
            provider="Google Cloud / Earth Engine",
            provides_lst=True,
            provides_ndvi=True,
            configured=cfg.gee_configured,
            status_message=(
                "Service account JSON key detected."
                if cfg.gee_configured
                else "Not configured. Configure GEE_SERVICE_ACCOUNT & GEE_PRIVATE_KEY_PATH to run server-side GEE reductions."
            ),
            setup_env_vars=["GEE_SERVICE_ACCOUNT", "GEE_PRIVATE_KEY_PATH"],
            scientific_notes=(
                "Automates cloud masking and ward-level zonal statistics across Landsat 8/9, MODIS, and Sentinel-2."
            ),
        ),
    ]
