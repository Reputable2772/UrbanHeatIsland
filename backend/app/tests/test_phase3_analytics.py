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


def test_hotspots_vegetation_correlation_and_ward_endpoints():
    client = _make_test_client()
    try:
        seed_res = client.post("/api/datasets/seed-demo")
        assert seed_res.status_code == 200
        city_id = seed_res.json()["city_id"]

        # Hotspots endpoint
        hs_res = client.get(f"/api/analytics/{city_id}/hotspots")
        assert hs_res.status_code == 200
        hs_body = hs_res.json()
        assert hs_body["total_wards_evaluated"] == 12
        assert hs_body["hotspot_count"] >= 1
        assert "surface skin temperature" in hs_body["scientific_caveat"].lower()
        assert len(hs_body["hotspots"][0]["reasons"]) >= 1

        # Filter hotspots by min_lst
        hs_filtered = client.get(f"/api/analytics/{city_id}/hotspots?min_lst=43.0")
        assert hs_filtered.status_code == 200
        assert all(w["average_lst"] >= 43.0 for w in hs_filtered.json()["all_wards_ranked"])

        # Vegetation-temperature correlation
        corr_res = client.get(f"/api/analytics/{city_id}/vegetation-correlation")
        assert corr_res.status_code == 200
        corr_body = corr_res.json()
        assert corr_body["relationship"]["pearson_r_vegetation_lst"] < -0.8
        assert corr_body["vegetation_statistics"]["insufficient_vegetation_count"] >= 1

        # Variation endpoint
        var_res = client.get(f"/api/analytics/{city_id}/variation")
        assert var_res.status_code == 200
        assert var_res.json()["spatial_inter_ward_range_lst"] > 5.0

        # Multi-ward comparison
        wards = client.get(f"/api/cities/{city_id}/wards").json()
        w_hot = next(w for w in wards if "Industrial" in w["ward_name"])
        w_cool = next(w for w in wards if "Botanical" in w["ward_name"])

        cmp_res = client.post(
            "/api/compare-wards",
            json={"ward_ids": [w_hot["ward_id"], w_cool["ward_id"]]},
        )
        assert cmp_res.status_code == 200
        cmp_body = cmp_res.json()
        assert cmp_body["compared_count"] == 2
        assert cmp_body["comparison_summary"]["hottest_ward"] == w_hot["ward_name"]
        assert cmp_body["comparison_summary"]["coolest_ward"] == w_cool["ward_name"]
        assert cmp_body["comparison_summary"]["temperature_difference_celsius"] > 8.0

        # Ward temperature, vegetation, history endpoints + missing_months check
        t_res = client.get(f"/api/wards/{w_hot['ward_id']}/temperature")
        assert t_res.status_code == 200
        assert len(t_res.json()["yearly_series"]) == 3

        v_res = client.get(f"/api/wards/{w_hot['ward_id']}/vegetation")
        assert v_res.status_code == 200

        h_res = client.get(f"/api/wards/{w_hot['ward_id']}/history")
        assert h_res.status_code == 200
        assert "2024-08" in h_res.json()["missing_months"]

        multi_hist = client.get(
            f"/api/analytics/{city_id}/history?ward_ids={w_hot['ward_id']},{w_cool['ward_id']}"
        )
        assert multi_hist.status_code == 200
        assert len(multi_hist.json()["ward_summaries"]) == 2
        assert "2024-08" in multi_hist.json()["missing_months"]
    finally:
        app.dependency_overrides.clear()
