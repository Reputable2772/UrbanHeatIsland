import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.services.ai_analyst import execute_analytical_tool, run_ai_chat


def _make_test_db():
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


class _FakeOpenAIClient:
    """Simulates multi-turn OpenAI function-calling responses while inspecting real DB tool outputs."""

    def __init__(self):
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, model, messages, tools, tool_choice, temperature):
        self.calls.append(messages)
        last = messages[-1]

        # First call of turn 1: request identify_hotspots tool
        if last["role"] == "user" and "hotspots" in last["content"].lower():
            tc = SimpleNamespace(
                id="call_1",
                function=SimpleNamespace(name="identify_hotspots", arguments=json.dumps({})),
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))]
            )

        # Follow-up turn 2: verify previous turn exists in messages and call compare_wards
        if last["role"] == "user" and "compare" in last["content"].lower():
            assert any(m["role"] == "assistant" for m in messages), "Context history must be retained"
            tc = SimpleNamespace(
                id="call_2",
                function=SimpleNamespace(
                    name="compare_wards",
                    arguments=json.dumps(
                        {
                            "ward_names": [
                                "Admin Ward 06 Yerawda - Sangamwadi",
                                "Admin Ward 01 Aundh",
                            ]
                        }
                    ),
                ),
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))]
            )

        # Tool output returned: produce final grounded text referencing tool JSON
        if last["role"] == "tool":
            tool_data = json.loads(last["content"])
            if "hotspots" in tool_data:
                top = tool_data["hotspots"][0]
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content=f"Top hotspot is {top['ward_name']} at {top['average_lst']}°C.",
                                tool_calls=None,
                            )
                        )
                    ]
                )
            if "comparison_summary" in tool_data:
                cs = tool_data["comparison_summary"]
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content=f"Spread between {cs['hottest_ward']} and {cs['coolest_ward']} is {cs['temperature_difference_celsius']}°C.",
                                tool_calls=None,
                            )
                        )
                    ]
                )

        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Fallback", tool_calls=None))]
        )


def test_ai_status_and_missing_key_guard():
    client, _ = _make_test_db()
    try:
        seed_res = client.post("/api/datasets/seed-default?city_slug=pune")
        city_id = seed_res.json()["city_id"]

        st = client.get("/api/ai/status")
        assert st.status_code == 200
        assert len(st.json()["tools_available"]) == 8

        # Without OPENAI_API_KEY configured, /chat must honestly return 503 rather than faking an answer
        if not st.json()["configured"]:
            chat_res = client.post(
                "/api/ai/chat",
                json={
                    "session_id": "test-sess",
                    "city_id": city_id,
                    "question": "Which ward is hottest?",
                },
            )
            assert chat_res.status_code == 503

        # Structured deterministic recommendations endpoint works with real data
        analyze_res = client.post("/api/ai/analyze", json={"city_id": city_id})
        assert analyze_res.status_code == 200
        recs = analyze_res.json()["recommendations"]
        assert len(recs) >= 1
        assert all("suggested_action" in r and "priority_level" in r for r in recs)
    finally:
        app.dependency_overrides.clear()


def test_ai_tool_calling_loop_and_context_retention():
    client, SessionLocal = _make_test_db()
    try:
        seed_res = client.post("/api/datasets/seed-default?city_slug=pune")
        city_id = seed_res.json()["city_id"]

        db = SessionLocal()
        fake_client = _FakeOpenAIClient()

        # Turn 1: hotspots
        res1 = run_ai_chat(
            db=db,
            session_id="sess-ctx-1",
            user_question="Which wards are hotspots?",
            city_id=city_id,
            openai_client=fake_client,
        )
        assert "identify_hotspots" in res1["tools_used"]
        assert "Yerawda" in res1["ai_response"]

        # Turn 2: follow-up comparison retaining turn 1 context
        res2 = run_ai_chat(
            db=db,
            session_id="sess-ctx-1",
            user_question="Compare it with Admin Ward 01 Aundh.",
            city_id=city_id,
            openai_client=fake_client,
        )
        assert "compare_wards" in res2["tools_used"]
        assert "Aundh" in res2["ai_response"]

        # Verify unknown tools are blocked
        blocked = execute_analytical_tool(db, "drop_all_tables", {}, city_id)
        assert "not permitted" in blocked["error"]
        db.close()

        # History endpoint exposes persisted turns
        hist = client.get("/api/ai/history/sess-ctx-1")
        assert hist.status_code == 200
        assert len(hist.json()) == 2
    finally:
        app.dependency_overrides.clear()


class _FakeGeminiHTTPClient:
    """Simulates Gemini v1beta generateContent function calling + JSON synthesis."""

    def __init__(self):
        self.requests = []

    def post(self, url, json):
        self.requests.append((url, json))
        contents = json.get("contents", [])
        last = contents[-1]
        last_parts = last.get("parts", [])
        has_fn_response = any("functionResponse" in p for p in last_parts)

        if not has_fn_response:
            return SimpleNamespace(
                status_code=200,
                text="",
                json=lambda: {
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [{"functionCall": {"name": "identify_hotspots", "args": {}}}],
                            }
                        }
                    ]
                },
            )

        fn_resp = last_parts[0]["functionResponse"]["response"]["result"]
        top_ward = fn_resp["hotspots"][0]["ward_name"]
        return SimpleNamespace(
            status_code=200,
            text="",
            json=lambda: {
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"text": f"Gemini analysis confirms {top_ward} is the top hotspot."}],
                        }
                    }
                ]
            },
        )


def test_gemini_tool_loop_and_ai_core_endpoints(monkeypatch):
    client, SessionLocal = _make_test_db()
    try:
        seed_res = client.post("/api/datasets/seed-default?city_slug=pune")
        city_id = seed_res.json()["city_id"]
        wards = client.get(f"/api/cities/{city_id}/wards").json()
        ward_id = wards[0]["ward_id"]

        # 1. Verify Gemini function-calling driver + referenced_wards
        monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
        db = SessionLocal()
        res = run_ai_chat(
            db=db,
            session_id="sess-gemini-1",
            user_question="Which ward is hottest right now?",
            city_id=city_id,
            gemini_http_client=_FakeGeminiHTTPClient(),
        )
        assert res["provider"] == "Google Gemini"
        assert "identify_hotspots" in res["tools_used"]
        assert len(res["referenced_wards"]) >= 1
        assert "Gemini analysis confirms" in res["ai_response"]
        db.close()

        # 2. Verify AI-core endpoints work reliably (even without external network / unkeyed)
        monkeypatch.setenv("GEMINI_API_KEY", "")
        brief = client.get(f"/api/ai/briefing/{city_id}")
        assert brief.status_code == 200
        assert brief.json()["has_data"] is True
        assert len(brief.json()["key_findings"]) >= 1

        rx = client.post(f"/api/ai/ward-prescription/{ward_id}")
        assert rx.status_code == 200
        assert len(rx.json()["interventions"]) >= 1

        sim = client.post(
            "/api/ai/simulate-canopy",
            json={"city_id": city_id, "vegetation_increase_pct": 10.0, "include_ai_strategy": False},
        )
        assert sim.status_code == 200
        assert len(sim.json()["scenarios"]) >= 1
        assert sim.json()["scenarios"][0]["projected_lst"] <= sim.json()["scenarios"][0]["current_lst"]

        trends = client.post("/api/ai/explain-trends", json={"city_id": city_id})
        assert trends.status_code == 200
        assert trends.json()["has_data"] is True
    finally:
        app.dependency_overrides.clear()
