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


def test_generate_and_download_city_and_ward_pdf_reports():
    client = _make_test_client()
    try:
        seed_res = client.post("/api/datasets/seed-default?city_slug=pune")
        assert seed_res.status_code == 200
        city_id = seed_res.json()["city_id"]
        wards = client.get(f"/api/cities/{city_id}/wards").json()

        # 1. City-wide PDF report
        gen_city = client.post(
            "/api/reports/generate",
            json={"city_id": city_id, "report_type": "city"},
        )
        assert gen_city.status_code == 200
        rep_city = gen_city.json()
        assert rep_city["report_type"] == "city"

        dl_city = client.get(rep_city["download_url"])
        assert dl_city.status_code == 200
        assert dl_city.headers["content-type"].startswith("application/pdf")
        assert dl_city.content[:5] == b"%PDF-"
        assert len(dl_city.content) > 10_000

        # 2. Multi-ward + date-filtered PDF report
        gen_multi = client.post(
            "/api/reports/generate",
            json={
                "city_id": city_id,
                "report_type": "multi_ward",
                "ward_ids": [wards[0]["ward_id"], wards[-1]["ward_id"]],
                "start_date": "2024-01-01",
                "end_date": "2025-12-31",
                "title": "Custom Ward Comparison Report",
            },
        )
        assert gen_multi.status_code == 200
        assert gen_multi.json()["title"] == "Custom Ward Comparison Report"

        dl_multi = client.get(gen_multi.json()["download_url"])
        assert dl_multi.status_code == 200
        assert dl_multi.content[:5] == b"%PDF-"

        # 3. List reports
        list_res = client.get(f"/api/reports?city_id={city_id}")
        assert list_res.status_code == 200
        assert len(list_res.json()) == 2
    finally:
        app.dependency_overrides.clear()
