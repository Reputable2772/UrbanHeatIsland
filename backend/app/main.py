from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models.models import City
from app.routers import ai, analytics, cities, dashboard, datasets, heatmap, reports, system, wards
from app.services.seed_real_world import seed_real_world_cities

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Seed real-world municipal boundaries & USGS Landsat 8/9 observations on initial empty startup
    db = SessionLocal()
    try:
        if db.query(City).count() == 0:
            seed_real_world_cities(db, reset=False)
    finally:
        db.close()
    yield


app = FastAPI(
    title="UrbanHeat – AI-Powered Urban Heat Island Analysis API",
    description=(
        "REST API for satellite-derived Land Surface Temperature (LST), vegetation/NDVI analytics, "
        "hotspot prioritization, AI environmental analysis, and automated PDF reporting."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(cities.router)
app.include_router(dashboard.router)
app.include_router(heatmap.router)
app.include_router(datasets.router)
app.include_router(wards.router)
app.include_router(analytics.router)
app.include_router(ai.router)
app.include_router(reports.router)
