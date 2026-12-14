"""POST /minimal-risk: the MRM layer over the REST service."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from vdsim.service.app import create_app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(api_key=""))


def test_minimal_risk_reference_case(client):
    r = client.post("/minimal-risk", json={"speed_kmh": 80, "deceleration": 2.8})
    assert r.status_code == 200
    body = r.json()
    assert body["chosen"] == "shoulder_stop"
    assert body["invariant_satisfied"] is True
    assert body["trajectory"]["v"][-1] == 0.0
    assert body["trajectory"]["d"][-1] == pytest.approx(-3.6)
    kinds = {c["kind"]: c for c in body["candidates"]}
    assert kinds["nominal"]["reasons"] == ["no_mrc"]
    assert "deceleration_above_limit" in kinds["hard_shoulder_stop"]["reasons"]


def test_minimal_risk_no_feasible_fallback(client):
    r = client.post("/minimal-risk",
                    json={"speed_kmh": 80, "deceleration": 5.0, "shoulder_free": False})
    assert r.status_code == 200
    body = r.json()
    assert body["chosen"] is None and body["trajectory"] is None
    assert body["invariant_satisfied"] is False


def test_minimal_risk_validation(client):
    assert client.post("/minimal-risk", json={"deceleration": 0}).status_code == 422
    assert client.post("/minimal-risk", json={"speed_kmh": -5}).status_code == 422
