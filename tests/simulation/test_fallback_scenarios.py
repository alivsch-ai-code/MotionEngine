"""Minimal-risk scenario backend: presets, fault injection, metrics, export, determinism."""

import json

import pytest

from vdsim.simulation.fallback_scenarios import (
    FaultInjection,
    MinimalRiskScenario,
    ScenarioObject,
    get_scenario_preset,
    list_scenario_presets,
    run_minimal_risk_scenario,
    scenario_presets,
)

EXPECTED_PRESETS = {
    "reference_highway_80": ("shoulder_stop", True, True),
    "blocked_shoulder": ("in_lane_stop", True, True),
    "excessive_deceleration": (None, True, False),
    "high_speed_130": ("shoulder_stop", True, True),
    "object_on_shoulder": ("in_lane_stop", True, True),
    "planner_failure": ("shoulder_stop", True, True),
    "localization_failure": ("shoulder_stop", True, True),
    "sensor_degradation": ("nominal", False, True),
    "healthy_system": ("nominal", False, True),
}


def test_preset_catalog_is_complete_and_bilingual():
    presets = scenario_presets()
    assert [p.id for p in presets] == list(EXPECTED_PRESETS)
    for preset in presets:
        assert preset.title and preset.title_de
        assert preset.description and preset.description_de
    catalog = list_scenario_presets()
    assert [entry["id"] for entry in catalog] == list(EXPECTED_PRESETS)
    json.dumps(catalog)  # wire format must be JSON-serializable


@pytest.mark.parametrize("preset_id,expected", EXPECTED_PRESETS.items())
def test_preset_outcomes(preset_id, expected):
    chosen, trigger, invariant = expected
    result = run_minimal_risk_scenario(get_scenario_preset(preset_id))
    assert result.chosen == chosen
    assert result.trigger_active is trigger
    assert result.invariant_satisfied is invariant
    assert len(result.candidates) == 4
    for candidate in result.candidates:
        assert candidate["feasible"] == (candidate["reasons"] == [])


def test_reference_case_metrics():
    result = run_minimal_risk_scenario(get_scenario_preset("reference_highway_80"))
    metrics = result.metrics
    # 80 km/h at 2.8 m/s^2: t_stop = v/a, s_stop = v^2/(2a) (docs/planning/minimal_risk.md)
    assert metrics["time_to_standstill_s"] == pytest.approx(80 / 3.6 / 2.8)
    assert metrics["braking_distance_m"] == pytest.approx((80 / 3.6) ** 2 / (2 * 2.8))
    assert metrics["standstill_time_s"] == pytest.approx(1.0 + 80 / 3.6 / 2.8)
    assert metrics["max_deceleration_mps2"] == pytest.approx(2.8)
    # sampled normal acceleration v^2*kappa; the quintic d'' filter value is 0.577 m/s^2
    assert metrics["max_lateral_acceleration_mps2"] == pytest.approx(0.66, abs=0.01)
    assert {c["kind"]: c for c in result.candidates}["shoulder_stop"][
        "max_lateral_acceleration"] == pytest.approx(0.577, abs=0.01)
    assert metrics["final_speed_mps"] == 0.0
    assert metrics["final_y_m"] == pytest.approx(-3.6)  # right shoulder, y left (ISO 8855)
    assert metrics["reaches_mrc"] is True
    assert [segment["state"] for segment in result.state_timeline] == ["nominal", "mrm", "mrc"]
    kinds = {c["kind"]: c for c in result.candidates}
    assert kinds["nominal"]["reasons"] == ["no_mrc"]
    assert kinds["hard_shoulder_stop"]["reasons"] == ["deceleration_above_limit"]
    assert kinds["shoulder_stop"]["cost"] < kinds["in_lane_stop"]["cost"]


def test_trajectory_structure():
    result = run_minimal_risk_scenario(get_scenario_preset("reference_highway_80"))
    traj = result.trajectory
    assert set(traj) == {"t", "x", "y", "theta", "v", "a", "kappa", "ay", "s", "d", "state"}
    n = len(traj["t"])
    assert all(len(column) == n for column in traj.values())
    assert traj["t"] == sorted(traj["t"]) and len(set(traj["t"])) == n
    assert traj["state"][0] == "nominal" and traj["state"][-1] == "mrc"
    assert traj["v"][-1] == 0.0 and traj["d"][-1] == pytest.approx(-3.6)
    # lateral acceleration series is v^2 * kappa, bounded by the candidate's maximum
    assert max(abs(ay) for ay in traj["ay"]) <= result.metrics["max_lateral_acceleration_mps2"] + 0.05


def test_determinism_and_run_id():
    scenario = get_scenario_preset("high_speed_130")
    first = run_minimal_risk_scenario(scenario)
    second = run_minimal_risk_scenario(scenario)
    assert first.to_dict() == second.to_dict()
    assert first.run_id == second.run_id
    changed = run_minimal_risk_scenario(scenario.with_overrides(speed_kmh=131.0))
    assert changed.run_id != first.run_id


def test_fault_injection_mapping():
    assert FaultInjection(planner_ok=False).trigger_active
    assert FaultInjection(localization_ok=False).trigger_active
    assert FaultInjection(actuators_ok=False).trigger_active
    for sensor in ("camera", "lidar", "radar"):
        faults = FaultInjection(**{sensor: False})
        assert faults.degraded and not faults.trigger_active
    assert not FaultInjection().degraded
    result = run_minimal_risk_scenario(
        MinimalRiskScenario(faults=FaultInjection(actuators_ok=False)))
    assert result.trigger_reasons == ["actuators_failed"]
    assert result.chosen == "shoulder_stop"


def test_degraded_and_healthy_runs_do_not_trigger():
    degraded = run_minimal_risk_scenario(get_scenario_preset("sensor_degradation"))
    assert degraded.degraded and not degraded.trigger_active
    assert [s["state"] for s in degraded.state_timeline] == ["degraded"]
    assert set(degraded.trajectory["state"]) == {"degraded"}
    assert degraded.metrics["time_to_standstill_s"] is None
    healthy = run_minimal_risk_scenario(get_scenario_preset("healthy_system"))
    assert not healthy.degraded and healthy.chosen == "nominal"
    assert [s["state"] for s in healthy.state_timeline] == ["nominal"]


def test_no_feasible_fallback_is_reported_not_hidden():
    result = run_minimal_risk_scenario(get_scenario_preset("excessive_deceleration"))
    assert result.chosen is None and result.invariant_satisfied is False
    assert result.metrics["reaches_mrc"] is False
    assert result.metrics["braking_distance_m"] is None
    # the run ends at the trigger instant instead of emitting an unchecked maneuver
    assert result.trajectory["t"][-1] == pytest.approx(1.0)
    assert [s["state"] for s in result.state_timeline] == ["nominal", "mrm"]


def test_object_on_shoulder_rejects_shoulder_candidates():
    result = run_minimal_risk_scenario(get_scenario_preset("object_on_shoulder"))
    kinds = {c["kind"]: c for c in result.candidates}
    assert kinds["shoulder_stop"]["reasons"] == ["collision"]
    assert result.chosen == "in_lane_stop"
    assert result.world_model["objects"][0]["y"] == -3.6


def test_custom_parameters_and_validation():
    scenario = MinimalRiskScenario(speed_kmh=50.0, deceleration=2.0, shoulder_free=False)
    result = run_minimal_risk_scenario(scenario)
    assert result.chosen == "in_lane_stop"
    assert result.metrics["time_to_standstill_s"] == pytest.approx(50 / 3.6 / 2.0)
    with pytest.raises(ValueError, match="speed_kmh"):
        MinimalRiskScenario(speed_kmh=201.0)
    with pytest.raises(ValueError, match="deceleration"):
        MinimalRiskScenario(deceleration=0.0)
    with pytest.raises(ValueError, match="dt"):
        MinimalRiskScenario(dt=0.0)
    with pytest.raises(ValueError, match="shoulder_side"):
        MinimalRiskScenario(shoulder_side=0)
    with pytest.raises(ValueError, match="unknown scenario parameter"):
        scenario.with_overrides(nope=1.0)
    with pytest.raises(ValueError, match="unknown scenario preset"):
        get_scenario_preset("nope")
    with pytest.raises(ValueError, match="length/width"):
        ScenarioObject(length=0.0)


def test_uncertainty_inflates_collision_check():
    # object beside the shoulder path: clear without uncertainty, collision with it
    obj = ScenarioObject(id=1, x=100.0, y=-6.2)
    clear = run_minimal_risk_scenario(MinimalRiskScenario(objects=(obj,)))
    assert clear.chosen == "shoulder_stop"
    uncertain = run_minimal_risk_scenario(
        MinimalRiskScenario(objects=(obj,), ego_pos_sigma=1.5))
    kinds = {c["kind"]: c for c in uncertain.candidates}
    assert "collision" in kinds["shoulder_stop"]["reasons"]
    assert uncertain.world_model["uncertainties"]["ego_pos_sigma_m"] == 1.5


def test_csv_and_json_export(tmp_path):
    result = run_minimal_risk_scenario(get_scenario_preset("reference_highway_80"))
    lines = result.trajectory_csv().strip().splitlines()
    assert lines[0] == "t,x,y,theta,v,a,kappa,ay,s,d,state"
    assert len(lines) == result.metrics["sample_count"] + 1
    assert lines[-1].endswith(",mrc")
    csv_path = result.write_csv(tmp_path / "trajectory.csv")
    assert csv_path.read_text(encoding="utf-8") == result.trajectory_csv()
    parsed = json.loads(result.to_json())
    assert parsed["run_id"] == result.run_id
    assert parsed["chosen"] == "shoulder_stop"
    json_path = result.write_json(tmp_path / "result.json")
    assert json.loads(json_path.read_text(encoding="utf-8")) == parsed


def test_candidate_paths_come_from_the_backend():
    result = run_minimal_risk_scenario(get_scenario_preset("reference_highway_80"))
    kinds = {c["kind"]: c for c in result.candidates}
    for candidate in result.candidates:
        path = candidate["path"]
        assert set(path) == {"t", "x", "y"}
        assert len(path["t"]) == len(path["x"]) == len(path["y"]) > 1
        assert path["t"] == sorted(path["t"])
        # every candidate starts at the world-model ego pose at the trigger instant
        assert path["t"][0] == pytest.approx(1.0)
        assert path["x"][0] == pytest.approx(result.world_model["ego"]["x"])
        assert path["y"][0] == pytest.approx(0.0)
    # the chosen candidate's path ends where the driven trajectory ends (MRC on the shoulder)
    chosen_path = kinds["shoulder_stop"]["path"]
    assert chosen_path["t"][-1] == pytest.approx(result.trajectory["t"][-1])
    assert chosen_path["x"][-1] == pytest.approx(result.trajectory["x"][-1])
    assert chosen_path["y"][-1] == pytest.approx(-3.6)
    # rejected candidates carry their path too (in-lane stop ends in the lane, hard stop sooner)
    assert kinds["in_lane_stop"]["path"]["y"][-1] == pytest.approx(0.0)
    assert kinds["hard_shoulder_stop"]["path"]["t"][-1] < chosen_path["t"][-1]
    assert kinds["hard_shoulder_stop"]["path"]["y"][-1] == pytest.approx(-3.6)


def test_candidate_paths_are_decimated_for_fine_sample_periods():
    scenario = get_scenario_preset("reference_highway_80").with_overrides(dt=0.01)
    result = run_minimal_risk_scenario(scenario)
    for candidate in result.candidates:
        assert len(candidate["path"]["t"]) <= 201
    # decimation keeps the exact end point
    kinds = {c["kind"]: c for c in result.candidates}
    assert kinds["shoulder_stop"]["path"]["x"][-1] == pytest.approx(result.trajectory["x"][-1])
