from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models.models import City, EnvironmentalData, Ward


def _make_test_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestingSessionLocal


def test_health_and_status():
    client, _ = _make_test_client()
    try:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}

        status_res = client.get("/api/settings/status")
        assert status_res.status_code == 200
        body = status_res.json()
        assert body["status"] == "operational"
        assert len(body["credentials"]) == 5
    finally:
        app.dependency_overrides.clear()


def test_dashboard_computes_real_statistics():
    client, SessionLocal = _make_test_client()
    try:
        db = SessionLocal()
        city = City(
            city_name="Test Metro",
            state="Test State",
            country="Test Country",
            is_demonstration=True,
        )
        db.add(city)
        db.flush()

        w1 = Ward(
            city_id=city.city_id,
            ward_code="W01",
            ward_name="Ward Alpha",
            ward_boundary={
                "type": "Polygon",
                "coordinates": [[[0.0, 0.0], [0.01, 0.0], [0.01, 0.01], [0.0, 0.01], [0.0, 0.0]]],
            },
        )
        w2 = Ward(city_id=city.city_id, ward_code="W02", ward_name="Ward Beta")
        db.add_all([w1, w2])
        db.flush()

        db.add_all(
            [
                EnvironmentalData(
                    ward_id=w1.ward_id,
                    observation_date=date(2025, 4, 15),
                    average_lst=40.5,
                    maximum_lst=44.2,
                    minimum_lst=36.0,
                    ndvi=0.14,
                    vegetation_percentage=11.0,
                    data_source="Synthetic Test",
                    satellite_sensor="Synthetic",
                    is_demonstration=True,
                ),
                EnvironmentalData(
                    ward_id=w2.ward_id,
                    observation_date=date(2025, 4, 15),
                    average_lst=32.5,
                    maximum_lst=35.0,
                    minimum_lst=29.5,
                    ndvi=0.45,
                    vegetation_percentage=39.0,
                    data_source="Synthetic Test",
                    satellite_sensor="Synthetic",
                    is_demonstration=True,
                ),
            ]
        )
        db.commit()
        city_id = city.city_id
        db.close()

        cities_res = client.get("/api/cities")
        assert cities_res.status_code == 200
        assert len(cities_res.json()) == 1
        assert cities_res.json()[0]["ward_count"] == 2

        dash_res = client.get(f"/api/dashboard/{city_id}")
        assert dash_res.status_code == 200
        dash = dash_res.json()
        assert dash["has_data"] is True
        assert dash["stats"]["average_lst"] == 36.5
        assert dash["stats"]["highest_lst"] == 44.2
        assert dash["stats"]["lowest_lst"] == 29.5
        assert dash["stats"]["hotspot_count"] == 1
        assert dash["stats"]["total_wards_analyzed"] == 2
        assert dash["ward_ranking"][0]["ward_name"] == "Ward Alpha"
    finally:
        app.dependency_overrides.clear()
