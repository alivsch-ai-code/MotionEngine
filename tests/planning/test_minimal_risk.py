"""Minimal risk maneuver layer (vdsim.planning.minimal_risk).

Reference values are derived, not fitted: constant deceleration a from v0 gives
t_stop = v0/a and s_stop = v0^2/(2a); the quintic lane change over T has
max |y''| = (10/sqrt(3)) * shift / T^2.
"""

import math

import numpy as np
import pytest

from vdsim.framework.types import EgoState, ObjectState
from vdsim.planning.minimal_risk import (
    CandidateKind,
    HealthStatus,
    MinimalRiskParams,
    MinimalRiskWorldModel,
    NoFeasibleFallbackError,
    SafetyMonitor,
    generate_candidates,
    main,
    plan_minimal_risk,
)

V80 = 80.0 / 3.6


def _triggered_world(**kwargs):
    kwargs.setdefault("health", HealthStatus(planner_ok=False))
    return MinimalRiskWorldModel(ego_speed_mps=V80, **kwargs)


def _by_kind(decision):
    return {e.candidate.kind: e for e in decision.evaluations}


def test_reference_case_shoulder_stop():
    decision = plan_minimal_risk(_triggered_world())
    assert decision.trigger_active and decision.invariant_satisfied
    chosen = decision.chosen
    assert chosen.candidate.kind is CandidateKind.SHOULDER_STOP
    assert chosen.stop_time == pytest.approx(V80 / 2.8, rel=1e-9)          # 7.9 s
    assert chosen.stop_distance == pytest.approx(V80 ** 2 / (2 * 2.8), rel=1e-9)  # 88 m
    assert chosen.max_lateral_acceleration == pytest.approx(
        10.0 / math.sqrt(3.0) * 3.6 / 36.0, rel=1e-9)                     # 0.58 m/s^2
    traj = decision.trajectory
    assert traj.v[0] == pytest.approx(V80) and traj.v[-1] == 0.0
    assert traj.t[-1] - traj.t[0] == pytest.approx(chosen.stop_time, abs=1e-9)
    assert traj.s[-1] == pytest.approx(chosen.stop_distance, rel=1e-9)
    # ISO 8855, y to the left: the right-hand shoulder is at d = -3.6 m
    assert traj.d[-1] == pytest.approx(-3.6) and traj.y[-1] == pytest.approx(-3.6)
    assert np.all(np.diff(traj.v) <= 1e-12)
    assert traj.metadata["candidate"] == "shoulder_stop"


def test_hard_filters_reject_nominal_and_too_hard_candidate():
    evals = _by_kind(plan_minimal_risk(_triggered_world()))
    assert not evals[CandidateKind.NOMINAL].feasible
    assert "no_mrc" in evals[CandidateKind.NOMINAL].reasons
    assert not evals[CandidateKind.HARD_SHOULDER_STOP].feasible
    assert "deceleration_above_limit" in evals[CandidateKind.HARD_SHOULDER_STOP].reasons
    assert evals[CandidateKind.IN_LANE_STOP].feasible
    # in-lane stop is feasible but loses on the risk-dominated cost
    assert evals[CandidateKind.IN_LANE_STOP].cost > evals[CandidateKind.SHOULDER_STOP].cost


def test_blocked_shoulder_falls_back_to_in_lane_stop():
    decision = plan_minimal_risk(_triggered_world(shoulder_free=False))
    evals = _by_kind(decision)
    assert "shoulder_blocked" in evals[CandidateKind.SHOULDER_STOP].reasons
    assert decision.chosen.candidate.kind is CandidateKind.IN_LANE_STOP
    assert decision.trajectory.d[-1] == 0.0


def test_no_feasible_fallback_is_reported_and_strict_raises():
    # deceleration above the 4.0 m/s^2 limit and a blocked shoulder: nothing is feasible
    world = _triggered_world(shoulder_free=False)
    params = MinimalRiskParams(deceleration=5.0)
    decision = plan_minimal_risk(world, params)
    assert not decision.invariant_satisfied
    assert decision.chosen is None and decision.trajectory is None
    with pytest.raises(NoFeasibleFallbackError):
        plan_minimal_risk(world, params, strict=True)


def test_healthy_system_drives_nominally_but_checks_invariant():
    decision = plan_minimal_risk(MinimalRiskWorldModel(ego_speed_mps=V80))
    assert not decision.trigger_active
    assert decision.invariant_satisfied          # an MRM would exist if needed
    assert decision.chosen.candidate.kind is CandidateKind.NOMINAL


def test_trigger_reasons_and_degraded_sensors():
    assert HealthStatus(planner_ok=False).trigger_reasons == ("planner_failed",)
    assert HealthStatus(localization_ok=False, actuators_ok=False).trigger_active
    degraded = HealthStatus(lidar=False)
    assert degraded.degraded and not degraded.trigger_active


def test_speed_and_deceleration_are_parameters_not_globals():
    # regression guard: stop time/distance must follow the world model, not a fixed 80 km/h
    world = MinimalRiskWorldModel(ego_speed_mps=130.0 / 3.6,
                                  health=HealthStatus(localization_ok=False))
    decision = plan_minimal_risk(world, MinimalRiskParams(deceleration=1.5))
    chosen = decision.chosen
    assert chosen.stop_time == pytest.approx((130.0 / 3.6) / 1.5, rel=1e-9)
    assert chosen.stop_distance == pytest.approx((130.0 / 3.6) ** 2 / 3.0, rel=1e-9)
    # the trajectory is not truncated at a fixed 8 s horizon
    assert decision.trajectory.t[-1] > 8.0
    assert decision.trajectory.v[-1] == 0.0


def test_lane_change_shortened_and_filtered_at_low_speed():
    # 30 km/h at 2.8 m/s^2 stops after ~3.0 s; a 6 s lane change cannot complete, and the
    # shortened one exceeds the lateral-acceleration limit, so the in-lane stop wins
    world = MinimalRiskWorldModel(ego_speed_mps=30.0 / 3.6,
                                  health=HealthStatus(planner_ok=False))
    decision = plan_minimal_risk(world)
    evals = _by_kind(decision)
    assert "lateral_acceleration_above_limit" in evals[CandidateKind.SHOULDER_STOP].reasons
    assert decision.chosen.candidate.kind is CandidateKind.IN_LANE_STOP


def test_object_on_shoulder_blocks_shoulder_candidate():
    # parked vehicle on the shoulder, where the lane change has (nearly) completed
    obstacle = ObjectState(id=1, x=70.0, y=-3.6, psi=0.0, length=4.5, width=1.8)
    decision = plan_minimal_risk(_triggered_world(objects=(obstacle,)))
    evals = _by_kind(decision)
    assert "collision" in evals[CandidateKind.SHOULDER_STOP].reasons
    assert decision.chosen.candidate.kind is CandidateKind.IN_LANE_STOP


def test_standstill_and_invalid_inputs():
    decision = plan_minimal_risk(MinimalRiskWorldModel(
        ego_speed_mps=0.0, health=HealthStatus(planner_ok=False)))
    assert decision.chosen.candidate.kind is CandidateKind.IN_LANE_STOP
    assert decision.trajectory.v[-1] == 0.0
    with pytest.raises(ValueError):
        MinimalRiskWorldModel(ego_speed_mps=-1.0)
    with pytest.raises(ValueError):
        MinimalRiskParams(deceleration=0.0)
    with pytest.raises(ValueError):
        MinimalRiskParams(shoulder_side=0)


def test_world_model_from_ego_state_and_candidate_generation():
    ego = EgoState(t=2.0, x=10.0, y=1.0, psi=0.0, vx=V80)
    world = MinimalRiskWorldModel.from_ego_state(ego, health=HealthStatus(planner_ok=False))
    decision = SafetyMonitor().decide(world)
    assert decision.trajectory.t[0] == 2.0
    assert decision.trajectory.x[0] == pytest.approx(10.0)
    assert decision.trajectory.y[-1] == pytest.approx(1.0 - 3.6)
    kinds = [c.kind for c in generate_candidates(world, MinimalRiskParams())]
    assert kinds == [CandidateKind.NOMINAL, CandidateKind.SHOULDER_STOP,
                     CandidateKind.IN_LANE_STOP, CandidateKind.HARD_SHOULDER_STOP]
    assert decision.to_dict()["chosen"] == "shoulder_stop"


def test_cli_reference_and_blocked_shoulder(capsys):
    assert main(["--speed-kmh", "80", "--deceleration", "2.8"]) == 0
    out = capsys.readouterr().out
    assert "shoulder stop" in out and "88 m" in out
    assert main(["--shoulder-blocked", "--deceleration", "5.0"]) == 2
    assert "No feasible fallback" in capsys.readouterr().out
