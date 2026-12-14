"""Minimal-risk scenario endpoints: preset catalog and deterministic runs."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from vdsim.service.app import create_app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(api_key=""))


def test_list_scenarios(client):
    r = client.get("/minimal-risk/scenarios")
    assert r.status_code == 200
    scenarios = r.json()["scenarios"]
    ids = [s["id"] for s in scenarios]
    assert ids == ["reference_highway_80", "blocked_shoulder", "excessive_deceleration",
                   "high_speed_130", "object_on_shoulder", "planner_failure",
                   "localization_failure", "sensor_degradation", "healthy_system"]
    reference = scenarios[0]
    assert reference["speed_kmh"] == 80.0
    assert reference["faults"]["planner_ok"] is False
    assert reference["title_de"] and reference["description_de"]


def test_run_preset(client):
    r = client.post("/minimal-risk/scenarios/run", json={"preset": "blocked_shoulder"})
    assert r.status_code == 200
    body = r.json()
    assert body["chosen"] == "in_lane_stop"
    assert body["trigger_active"] is True
    assert body["invariant_satisfied"] is True
    assert [s["state"] for s in body["state_timeline"]] == ["nominal", "mrm", "mrc"]
    assert body["metrics"]["braking_distance_m"] == pytest.approx(88.18, abs=0.01)
    assert body["trajectory"]["v"][-1] == 0.0
    assert body["trajectory"]["state"][-1] == "mrc"
    kinds = {c["kind"]: c for c in body["candidates"]}
    assert kinds["shoulder_stop"]["reasons"] == ["shoulder_blocked"]
    # candidate paths are delivered by the backend (t, x, y in the world frame)
    for candidate in body["candidates"]:
        assert set(candidate["path"]) == {"t", "x", "y"}
        assert len(candidate["path"]["x"]) > 1
    assert kinds["in_lane_stop"]["path"]["x"][-1] == pytest.approx(body["trajectory"]["x"][-1])


def test_run_is_deterministic(client):
    payload = {"preset": "high_speed_130"}
    first = client.post("/minimal-risk/scenarios/run", json=payload).json()
    second = client.post("/minimal-risk/scenarios/run", json=payload).json()
    assert first == second
    assert first["run_id"]


def test_run_custom_parameters_and_fault_injection(client):
    r = client.post("/minimal-risk/scenarios/run", json={
        "preset": "custom", "speed_kmh": 60, "deceleration": 2.0,
        "faults": {"localization_ok": False}, "ego_pos_sigma": 0.5,
        "objects": [{"id": 7, "type": "car", "x": 80, "y": -3.6}]})
    assert r.status_code == 200
    body = r.json()
    assert body["trigger_reasons"] == ["localization_failed"]
    assert body["chosen"] == "in_lane_stop"  # object blocks the shoulder stop
    assert body["world_model"]["objects"][0]["id"] == 7
    assert body["world_model"]["uncertainties"]["ego_pos_sigma_m"] == 0.5


def test_run_preset_with_overrides(client):
    r = client.post("/minimal-risk/scenarios/run",
                    json={"preset": "healthy_system", "faults": {"camera": False}})
    assert r.status_code == 200
    body = r.json()
    assert body["degraded"] is True and body["trigger_active"] is False
    assert body["chosen"] == "nominal"


def test_run_validation(client):
    assert client.post("/minimal-risk/scenarios/run",
                       json={"preset": "nope"}).status_code == 422
    assert client.post("/minimal-risk/scenarios/run",
                       json={"speed_kmh": -5}).status_code == 422
    assert client.post("/minimal-risk/scenarios/run",
                       json={"deceleration": 0}).status_code == 422
    assert client.post("/minimal-risk/scenarios/run",
                       json={"shoulder_side": 0}).status_code == 422
    assert client.post("/minimal-risk/scenarios/run",
                       json={"unknown_field": 1}).status_code == 422


def test_existing_minimal_risk_endpoint_unchanged(client):
    r = client.post("/minimal-risk", json={"speed_kmh": 80, "deceleration": 2.8})
    assert r.status_code == 200
    assert r.json()["chosen"] == "shoulder_stop"
