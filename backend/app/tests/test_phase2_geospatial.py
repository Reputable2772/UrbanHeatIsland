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


def test_seed_real_world_and_heatmap_layers():
    client = _make_test_client()
    try:
        res = client.post("/api/datasets/seed-default?city_slug=pune")
        assert res.status_code == 200
        body = res.json()
        assert body["ward_count"] == 15
        city_id = body["city_id"]

        hm = client.get(f"/api/heatmap/{city_id}")
        assert hm.status_code == 200
        hm_data = hm.json()
        assert hm_data["city"]["is_demonstration"] is False
        assert hm_data["ward_count"] == 15
        assert hm_data["hotspot_count"] >= 1
        assert len(hm_data["available_dates"]) == 4
        assert hm_data["feature_collection"]["type"] == "FeatureCollection"

        # Filter hotspots only
        hm_hot = client.get(f"/api/heatmap/{city_id}?hotspot_only=true")
        assert hm_hot.status_code == 200
        assert all(
            f["properties"]["hotspot_status"] is True
            for f in hm_hot.json()["feature_collection"]["features"]
        )

        # Ward detail endpoint
        first_ward_id = hm_data["feature_collection"]["features"][0]["properties"]["ward_id"]
        ward_res = client.get(f"/api/wards/{first_ward_id}")
        assert ward_res.status_code == 200
        assert len(ward_res.json()["history"]) == 4
    finally:
        app.dependency_overrides.clear()


def test_geojson_and_csv_validation_errors_and_import():
    client = _make_test_client()
    try:
        city_res = client.post(
            "/api/cities",
            json={
                "city_name": "Northhaven",
                "state": "Demo Province",
                "country": "Testland",
                "is_demonstration": False,
            },
        )
        assert city_res.status_code == 201
        city_id = city_res.json()["city_id"]

        # Upload GeoJSON with 1 valid polygon and 1 invalid/missing name feature
        geojson_payload = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"ward_name": "Harbor Ward", "ward_code": "NH-01"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[10.0, 10.0], [10.02, 10.0], [10.02, 10.02], [10.0, 10.02], [10.0, 10.0]]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {},
                    "geometry": None,
                },
            ],
        }
        gj_res = client.post(
            "/api/datasets/upload-geojson",
            data={"city_id": str(city_id)},
            files={"file": ("wards.geojson", json.dumps(geojson_payload).encode("utf-8"), "application/geo+json")},
        )
        assert gj_res.status_code == 200
        gj_body = gj_res.json()
        assert gj_body["valid_rows"] == 1
        assert gj_body["skipped_rows"] == 1
        assert len(gj_body["issues"]) == 1

        # CSV with 1 valid row, 1 duplicate row, 1 out-of-range NDVI, 1 unknown ward
        csv_text = (
            "ward_name,observation_date,average_lst,maximum_lst,minimum_lst,ndvi,vegetation_percentage\n"
            "Harbor Ward,2025-05-01,39.4,42.1,36.0,0.18,14.5\n"
            "Harbor Ward,2025-05-01,39.4,42.1,36.0,0.18,14.5\n"
            "Harbor Ward,2025-05-15,38.0,40.0,35.0,1.45,18.0\n"
            "Unknown Ward,2025-05-01,35.0,37.0,32.0,0.30,25.0\n"
        )
        preview_res = client.post(
            "/api/datasets/preview",
            files={"file": ("obs.csv", csv_text.encode("utf-8"), "text/csv")},
        )
        assert preview_res.status_code == 200
        assert preview_res.json()["row_count"] == 4
        assert preview_res.json()["suggested_mapping"]["average_lst"] == "average_lst"

        csv_res = client.post(
            "/api/datasets/upload",
            data={
                "city_id": str(city_id),
                "data_source": "Custom Field CSV",
                "is_demonstration": "false",
            },
            files={"file": ("obs.csv", csv_text.encode("utf-8"), "text/csv")},
        )
        assert csv_res.status_code == 200
        csv_body = csv_res.json()
        assert csv_body["valid_rows"] == 1
        assert csv_body["inserted_rows"] == 1
        assert csv_body["skipped_rows"] == 3
        assert len(csv_body["issues"]) == 3
    finally:
        app.dependency_overrides.clear()


def test_satellite_connectors_scientifically_accurate():
    client = _make_test_client()
    try:
        res = client.get("/api/datasets/satellite-connectors")
        assert res.status_code == 200
        connectors = {c["id"]: c for c in res.json()}
        assert connectors["copernicus-sentinel2"]["provides_lst"] is False
        assert connectors["copernicus-sentinel2"]["provides_ndvi"] is True
        assert connectors["usgs-landsat"]["provides_lst"] is True
    finally:
        app.dependency_overrides.clear()
