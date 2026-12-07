import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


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
    return TestClient(app)


def test_full_custom_city_end_to_end_workflow():
    """Verify full municipal workflow: create city -> upload GeoJSON -> upload CSV -> dashboard -> heatmap -> hotspots -> compare -> history -> AI analyze -> PDF."""
    client = _make_test_client()
    try:
        # 1. Create custom city
        city_res = client.post(
            "/api/cities",
            json={
                "city_name": "Solstice Valley",
                "state": "Demo Basin",
                "country": "Test Republic",
                "is_demonstration": False,
                "description": "Integration test municipal upload",
            },
        )
        assert city_res.status_code == 201
        city_id = city_res.json()["city_id"]

        # 2. Upload GeoJSON ward boundaries (2 wards)
        geojson_payload = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "ward_name": "Foundry District",
                        "ward_code": "SV-01",
                        "land_use_type": "Industrial",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[77.10, 12.10], [77.14, 12.10], [77.14, 12.14], [77.10, 12.14], [77.10, 12.10]]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {
                        "ward_name": "Cedar Reserve",
                        "ward_code": "SV-02",
                        "land_use_type": "Urban Forest",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[77.14, 12.10], [77.18, 12.10], [77.18, 12.14], [77.14, 12.14], [77.14, 12.10]]],
                    },
                },
            ],
        }
        gj_res = client.post(
            "/api/datasets/upload-geojson",
            data={"city_id": str(city_id)},
            files={"file": ("sv_wards.geojson", json.dumps(geojson_payload).encode("utf-8"), "application/geo+json")},
        )
        assert gj_res.status_code == 200
        assert gj_res.json()["valid_rows"] == 2

        # 3. Preview & Upload CSV observations across 2 dates (leaving intentional gap)
        csv_data = (
            "ward_name,observation_date,average_lst,maximum_lst,minimum_lst,ndvi,vegetation_percentage\n"
            "Foundry District,2025-01-15,36.2,39.1,33.0,0.12,9.0\n"
            "Cedar Reserve,2025-01-15,28.8,31.0,26.1,0.56,51.0\n"
            "Foundry District,2025-05-15,43.4,47.0,39.5,0.09,7.5\n"
            "Cedar Reserve,2025-05-15,31.6,34.2,28.9,0.52,48.0\n"
        )
        preview = client.post(
            "/api/datasets/preview",
            files={"file": ("sv_obs.csv", csv_data.encode("utf-8"), "text/csv")},
        )
        assert preview.status_code == 200
        assert preview.json()["row_count"] == 4

        upload = client.post(
            "/api/datasets/upload",
            data={
                "city_id": str(city_id),
                "data_source": "Landsat 9 ST_B10 + Sentinel-2 NDVI",
                "satellite_sensor": "Landsat-9 / Sentinel-2",
                "is_demonstration": "false",
            },
            files={"file": ("sv_obs.csv", csv_data.encode("utf-8"), "text/csv")},
        )
        assert upload.status_code == 200
        assert upload.json()["inserted_rows"] == 4

        # 4. Dashboard KPIs & Heatmap
        dash = client.get(f"/api/dashboard/{city_id}").json()
        assert dash["has_data"] is True
        assert dash["stats"]["average_lst"] == 37.5
        assert dash["stats"]["hotspot_count"] == 1
        assert dash["city"]["is_demonstration"] is False

        hm = client.get(f"/api/heatmap/{city_id}").json()
        assert hm["ward_count"] == 2
        assert hm["hotspot_count"] == 1

        # 5. Hotspots, Correlation, Compare & History with missing months
        hs = client.get(f"/api/analytics/{city_id}/hotspots").json()
        assert hs["hotspots"][0]["ward_name"] == "Foundry District"

        wards = client.get(f"/api/cities/{city_id}/wards").json()
        cmp_res = client.post(
            "/api/compare-wards",
            json={"ward_ids": [wards[0]["ward_id"], wards[1]["ward_id"]]},
        ).json()
        assert cmp_res["comparison_summary"]["temperature_difference_celsius"] == 11.8

        hist = client.get(f"/api/analytics/{city_id}/history").json()
        assert hist["missing_months"] == ["2025-02", "2025-03", "2025-04"]

        # 6. Structured AI Analysis & PDF Report generation
        ai_an = client.post("/api/ai/analyze", json={"city_id": city_id}).json()
        assert len(ai_an["recommendations"]) == 2

        rep = client.post(
            "/api/reports/generate",
            json={"city_id": city_id, "report_type": "city"},
        ).json()
        pdf = client.get(rep["download_url"])
        assert pdf.status_code == 200
        assert pdf.content[:5] == b"%PDF-"
    finally:
        app.dependency_overrides.clear()
