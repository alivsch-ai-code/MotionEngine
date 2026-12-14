"""Minimal-risk maneuver (MRM) planning: the system-level fallback layer.

The Werling planner already has a *candidate* fallback (selection.py, Werling 2011, 5.3):
if no candidate satisfies every restriction, it follows the trajectory that stays collision
free the longest. This module adds the layer above it that automated-driving systems need
when the driving task itself can no longer be performed (SAE J3016 "DDT fallback"): a
minimal risk maneuver that brings the vehicle to a minimal risk condition (MRC), i.e. a
stable stopped state, preferably on the shoulder instead of in the live lane.

Pipeline, mirroring sensors -> world model -> candidates -> safety monitor -> trajectory:

    HealthStatus + ego state + objects   (MinimalRiskWorldModel)
        -> candidate generation          (nominal / shoulder stop / in-lane stop / hard stop)
        -> hard filters + cost           (CandidateEvaluation)
        -> SafetyMonitor decision        (MinimalRiskDecision, PlannedTrajectory)

The safety monitor enforces the invariant that a feasible MRM exists from the current
state. If the DDT fallback is triggered and no candidate passes the hard filters, the
decision reports ``invariant_satisfied=False`` (or raises with ``strict=True``) instead of
silently emitting an unchecked trajectory: the correct reaction then is to adapt the
behavior earlier (slow down, increase headway, do not enter the situation).

Conventions follow vdsim/core/conventions.py (ISO 8855, SI units, y to the left), so the
shoulder on the right-hand side is a *negative* lateral shift. The lateral motion reuses
the quintic polynomials of polynomials.py; the longitudinal motion is constant deceleration
to standstill. The default deceleration limit of 4.0 m/s^2 is the target value for the MRM
in UN Regulation No. 157 (ALKS); it is a parameter, not a claim of compliance.

Reference case (tests/planning/test_minimal_risk.py): 80 km/h, 2.8 m/s^2, free shoulder
-> shoulder stop, standstill after 7.9 s and 88 m, max. lateral acceleration 0.58 m/s^2.

CLI: ``python -m vdsim.planning.minimal_risk --speed-kmh 80 --deceleration 2.8``
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import numpy as np

from ..framework.types import EgoState, PlannedTrajectory
from .polynomials import polyval, quintic_coefficients

# max |y''| of the quintic 10s^3 - 15s^4 + 6s^5 (s = t/T) is (10/sqrt(3)) * shift / T^2
_QUINTIC_MAX_DDY = 10.0 / math.sqrt(3.0)


class CandidateKind(str, Enum):
    NOMINAL = "nominal"
    SHOULDER_STOP = "shoulder_stop"
    IN_LANE_STOP = "in_lane_stop"
    HARD_SHOULDER_STOP = "hard_shoulder_stop"


class NoFeasibleFallbackError(RuntimeError):
    """Raised in strict mode when a triggered DDT fallback has no feasible MRM."""


@dataclass(frozen=True)
class HealthStatus:
    """Subsystem health flags feeding the DDT-fallback trigger.

    A failed planner, localization or actuator path triggers the fallback; a single
    degraded sensor only marks the system as degraded (the remaining sensors may still
    support the driving task).
    """

    camera: bool = True
    lidar: bool = True
    radar: bool = True
    localization_ok: bool = True
    planner_ok: bool = True
    actuators_ok: bool = True

    @property
    def trigger_reasons(self) -> tuple[str, ...]:
        reasons = []
        if not self.planner_ok:
            reasons.append("planner_failed")
        if not self.localization_ok:
            reasons.append("localization_failed")
        if not self.actuators_ok:
            reasons.append("actuators_failed")
        return tuple(reasons)

    @property
    def trigger_active(self) -> bool:
        return bool(self.trigger_reasons)

    @property
    def degraded(self) -> bool:
        return not (self.camera and self.lidar and self.radar)


@dataclass(frozen=True)
class MinimalRiskWorldModel:
    """World model snapshot for one MRM planning cycle.

    ``objects`` holds ObjectState-like items (x, y, psi, length, width, id) in the world
    frame; they are treated as static obstacles for the (short) maneuver. Uncertainties
    inflate the collision check (``ego_pos_sigma``) instead of being silently dropped.
    """

    ego_speed_mps: float
    shoulder_free: bool = True
    health: HealthStatus = field(default_factory=HealthStatus)
    objects: tuple = ()
    ego_x: float = 0.0
    ego_y: float = 0.0
    ego_psi: float = 0.0
    t: float = 0.0
    ego_pos_sigma: float = 0.0
    ego_speed_sigma: float = 0.0

    def __post_init__(self):
        if not math.isfinite(self.ego_speed_mps) or self.ego_speed_mps < 0.0:
            raise ValueError(f"ego_speed_mps must be finite and >= 0, got {self.ego_speed_mps}")
        for name in ("ego_pos_sigma", "ego_speed_sigma"):
            if getattr(self, name) < 0.0:
                raise ValueError(f"{name} must be >= 0, got {getattr(self, name)}")

    @property
    def trigger_active(self) -> bool:
        return self.health.trigger_active

    @classmethod
    def from_ego_state(cls, ego: EgoState, shoulder_free=True, health=None, objects=(), **kwargs):
        return cls(ego_speed_mps=float(ego.vx), shoulder_free=shoulder_free,
                   health=health or HealthStatus(), objects=tuple(objects),
                   ego_x=float(ego.x), ego_y=float(ego.y), ego_psi=float(ego.psi),
                   t=float(ego.t), **kwargs)


@dataclass(frozen=True)
class MinimalRiskParams:
    deceleration: float = 2.8            # m/s^2, magnitude, for the regular MRM candidates
    max_deceleration: float = 4.0        # m/s^2, hard limit (UN R157 MRM target value)
    hard_deceleration_offset: float = 2.2  # the "too hard" candidate brakes this much harder
    lane_width: float = 3.6              # m, lateral shift lane center -> shoulder center
    shoulder_side: int = -1              # -1: shoulder right (y left, ISO 8855); +1: left
    lane_change_time: float = 6.0        # s, nominal duration of the quintic lane change
    max_lateral_acceleration: float = 1.5  # m/s^2, hard limit
    dt: float = 0.1                      # s, trajectory sample period
    nominal_horizon: float = 8.0         # s, sample horizon of the nominal candidate
    nominal_deceleration: float = 0.1    # m/s^2, gentle slowdown of the nominal candidate
    ego_radius: float = 1.0              # m, circle approximation of the ego footprint
    in_lane_risk: float = 10.0           # cost of stopping in the live lane (dominates)
    deceleration_weight: float = 0.5
    lateral_acceleration_weight: float = 2.0

    def __post_init__(self):
        for name in ("deceleration", "max_deceleration", "lane_width", "lane_change_time",
                     "max_lateral_acceleration", "dt", "nominal_horizon", "ego_radius"):
            if getattr(self, name) <= 0.0:
                raise ValueError(f"{name} must be > 0, got {getattr(self, name)}")
        if self.shoulder_side not in (-1, 1):
            raise ValueError(f"shoulder_side must be -1 or +1, got {self.shoulder_side}")
        if self.hard_deceleration_offset < 0.0 or self.nominal_deceleration < 0.0:
            raise ValueError("deceleration offsets must be >= 0")


@dataclass(frozen=True)
class MinimalRiskCandidate:
    name: str
    kind: CandidateKind
    deceleration: float        # m/s^2, magnitude
    lateral_shift: float       # m, signed (ISO 8855: negative = to the right)
    reaches_mrc: bool
    lane_change_time: float    # s, effective duration (shortened if the stop comes sooner)

    def stop_time(self, v0: float) -> float:
        return v0 / self.deceleration if self.deceleration > 0.0 else math.inf

    def stop_distance(self, v0: float) -> float:
        return v0 * v0 / (2.0 * self.deceleration) if self.deceleration > 0.0 else math.inf

    @property
    def max_lateral_acceleration(self) -> float:
        if self.lateral_shift == 0.0 or self.lane_change_time <= 0.0:
            return 0.0
        return _QUINTIC_MAX_DDY * abs(self.lateral_shift) / self.lane_change_time ** 2

    @property
    def is_fallback(self) -> bool:
        return self.kind is not CandidateKind.NOMINAL


@dataclass(frozen=True)
class CandidateEvaluation:
    candidate: MinimalRiskCandidate
    feasible: bool
    reasons: tuple[str, ...]   # machine-readable hard-filter violations, empty if feasible
    cost: float
    stop_time: float
    stop_distance: float
    max_lateral_acceleration: float

    def to_dict(self) -> dict:
        return {"name": self.candidate.name, "kind": self.candidate.kind.value,
                "feasible": self.feasible, "reasons": list(self.reasons), "cost": self.cost,
                "deceleration": self.candidate.deceleration,
                "lateral_shift": self.candidate.lateral_shift,
                "stop_time": self.stop_time, "stop_distance": self.stop_distance,
                "max_lateral_acceleration": self.max_lateral_acceleration}


@dataclass(frozen=True)
class MinimalRiskDecision:
    trigger_active: bool
    trigger_reasons: tuple[str, ...]
    invariant_satisfied: bool          # a feasible MRM exists from the current state
    evaluations: tuple[CandidateEvaluation, ...]
    chosen: CandidateEvaluation | None
    trajectory: PlannedTrajectory | None

    def to_dict(self) -> dict:
        return {"trigger_active": self.trigger_active,
                "trigger_reasons": list(self.trigger_reasons),
                "invariant_satisfied": self.invariant_satisfied,
                "chosen": self.chosen.candidate.kind.value if self.chosen else None,
                "candidates": [e.to_dict() for e in self.evaluations]}


def _effective_lane_change_time(v0: float, deceleration: float, params: MinimalRiskParams) -> float:
    # The lane change must be finished before standstill; if the stop comes sooner than
    # the nominal duration, shorten it (the lateral-acceleration filter then decides
    # whether the faster lane change is still acceptable).
    if deceleration <= 0.0:
        return params.lane_change_time
    return min(params.lane_change_time, 0.9 * v0 / deceleration)


def generate_candidates(world: MinimalRiskWorldModel, params: MinimalRiskParams) -> list[MinimalRiskCandidate]:
    v0 = world.ego_speed_mps
    shift = params.shoulder_side * params.lane_width
    hard = params.deceleration + params.hard_deceleration_offset
    return [
        MinimalRiskCandidate("Nominal: keep lane, continue", CandidateKind.NOMINAL,
                             params.nominal_deceleration, 0.0, False, 0.0),
        MinimalRiskCandidate(f"Fallback A: shoulder stop, -{params.deceleration:.1f} m/s^2",
                             CandidateKind.SHOULDER_STOP, params.deceleration, shift, True,
                             _effective_lane_change_time(v0, params.deceleration, params)),
        MinimalRiskCandidate(f"Fallback B: in-lane stop, -{params.deceleration:.1f} m/s^2",
                             CandidateKind.IN_LANE_STOP, params.deceleration, 0.0, True, 0.0),
        MinimalRiskCandidate(f"Fallback C: shoulder stop, -{hard:.1f} m/s^2 (too hard)",
                             CandidateKind.HARD_SHOULDER_STOP, hard, shift, True,
                             _effective_lane_change_time(v0, hard, params)),
    ]


def _sample_local(candidate: MinimalRiskCandidate, v0: float, params: MinimalRiskParams) -> dict:
    """Local (s, d) samples: constant deceleration, quintic lateral shift."""
    stop = candidate.stop_time(v0)
    horizon = params.nominal_horizon if candidate.kind is CandidateKind.NOMINAL else stop
    horizon = max(horizon, 0.0)
    n = int(math.ceil(horizon / params.dt)) if horizon > 0.0 else 0
    t = np.arange(n + 1) * params.dt
    if n > 0:
        t[-1] = horizon                      # land exactly on standstill / horizon
    t_brake = np.minimum(t, stop) if math.isfinite(stop) else t
    v = np.maximum(v0 - candidate.deceleration * t, 0.0)
    s = v0 * t_brake - 0.5 * candidate.deceleration * t_brake ** 2
    if candidate.lateral_shift != 0.0 and candidate.lane_change_time > 0.0:
        coeffs = quintic_coefficients(0.0, 0.0, 0.0, candidate.lateral_shift, 0.0, 0.0,
                                      candidate.lane_change_time)
        d, d_d, d_dd, _ = polyval(np.atleast_2d(coeffs),
                                  np.minimum(t, candidate.lane_change_time))
        d, d_d, d_dd = d[0], d_d[0], d_dd[0]
        d_d = np.where(t < candidate.lane_change_time, d_d, 0.0)
        d_dd = np.where(t < candidate.lane_change_time, d_dd, 0.0)
    else:
        d = np.zeros_like(t)
        d_d = np.zeros_like(t)
        d_dd = np.zeros_like(t)
    return {"t": t, "s": s, "d": d, "d_d": d_d, "d_dd": d_dd, "v": v}


def _collision_free(world: MinimalRiskWorldModel, params: MinimalRiskParams,
                    x: np.ndarray, y: np.ndarray) -> bool:
    # Static objects as oriented rectangles, ego as a circle inflated by the
    # localization uncertainty. Conservative, but honest about what it checks.
    inflate = params.ego_radius + world.ego_pos_sigma
    for obj in world.objects:
        psi = float(getattr(obj, "psi", 0.0))
        dx, dy = x - float(obj.x), y - float(obj.y)
        local_x = math.cos(psi) * dx + math.sin(psi) * dy
        local_y = -math.sin(psi) * dx + math.cos(psi) * dy
        if np.any((np.abs(local_x) <= 0.5 * float(obj.length) + inflate)
                  & (np.abs(local_y) <= 0.5 * float(obj.width) + inflate)):
            return False
    return True


def _world_xy(world: MinimalRiskWorldModel, samples: dict) -> tuple[np.ndarray, np.ndarray]:
    c, s = math.cos(world.ego_psi), math.sin(world.ego_psi)
    return (world.ego_x + c * samples["s"] - s * samples["d"],
            world.ego_y + s * samples["s"] + c * samples["d"])


def evaluate_candidate(candidate: MinimalRiskCandidate, world: MinimalRiskWorldModel,
                       params: MinimalRiskParams) -> CandidateEvaluation:
    v0 = world.ego_speed_mps
    reasons = []
    if candidate.deceleration > params.max_deceleration:
        reasons.append("deceleration_above_limit")
    if candidate.lateral_shift != 0.0 and not world.shoulder_free:
        reasons.append("shoulder_blocked")
    if candidate.max_lateral_acceleration > params.max_lateral_acceleration:
        reasons.append("lateral_acceleration_above_limit")
    if candidate.lateral_shift != 0.0 and candidate.lane_change_time <= 0.0:
        reasons.append("lane_change_incomplete")
    if world.trigger_active and not candidate.reaches_mrc:
        reasons.append("no_mrc")
    samples = _sample_local(candidate, v0, params)
    x, y = _world_xy(world, samples)
    if not _collision_free(world, params, x, y):
        reasons.append("collision")
    risk = params.in_lane_risk if candidate.lateral_shift == 0.0 else 0.0
    cost = (risk + params.deceleration_weight * candidate.deceleration
            + params.lateral_acceleration_weight * candidate.max_lateral_acceleration)
    return CandidateEvaluation(candidate, not reasons, tuple(reasons), cost,
                               candidate.stop_time(v0), candidate.stop_distance(v0),
                               candidate.max_lateral_acceleration)


def build_trajectory(candidate: MinimalRiskCandidate, world: MinimalRiskWorldModel,
                     params: MinimalRiskParams) -> PlannedTrajectory:
    """Sampled trajectory (t, x, y, theta, kappa, dkappa, v, a, s, d) of a candidate."""
    samples = _sample_local(candidate, world.ego_speed_mps, params)
    x, y = _world_xy(world, samples)
    v, d_d, d_dd = samples["v"], samples["d_d"], samples["d_dd"]
    theta = world.ego_psi + np.arctan2(d_d, np.maximum(v, 1e-9))
    theta = np.where(v > 1e-9, theta, world.ego_psi)
    # signed curvature of (s(t), d(t)): kappa = (s' d'' - d' s'') / (s'^2 + d'^2)^(3/2)
    speed2 = v ** 2 + d_d ** 2
    kappa = np.where(speed2 > 1e-12,
                     (v * d_dd + candidate.deceleration * d_d) / np.maximum(speed2, 1e-12) ** 1.5,
                     0.0)
    arc = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))]) if len(x) > 1 else np.zeros(1)
    dkappa = np.gradient(kappa, arc) if len(x) > 2 and arc[-1] > 0.0 else np.zeros_like(kappa)
    a = np.where(v > 0.0, -candidate.deceleration, 0.0)
    return PlannedTrajectory(
        t=world.t + samples["t"], x=x, y=y, theta=theta, kappa=kappa, dkappa=dkappa,
        v=v, a=a, s=samples["s"], d=samples["d"], valid=True,
        longitudinal_mode="minimal_risk" if candidate.is_fallback else "velocity",
        metadata={"mode_label": "MRM" if candidate.is_fallback else "Nominal",
                  "candidate": candidate.kind.value, "candidate_name": candidate.name,
                  "reaches_mrc": candidate.reaches_mrc,
                  "trigger_reasons": list(world.health.trigger_reasons)})


class SafetyMonitor:
    """Selects the MRM candidate and checks the fallback invariant.

    With an active trigger the cheapest feasible fallback wins. Without a trigger the
    nominal candidate is chosen, but the invariant (a feasible MRM exists) is still
    evaluated and reported, so the caller can adapt the behavior before it is violated.
    """

    def __init__(self, params: MinimalRiskParams | None = None):
        self.params = params or MinimalRiskParams()

    def decide(self, world: MinimalRiskWorldModel, strict: bool = False) -> MinimalRiskDecision:
        evaluations = tuple(evaluate_candidate(c, world, self.params)
                            for c in generate_candidates(world, self.params))
        feasible_fallbacks = [e for e in evaluations if e.feasible and e.candidate.is_fallback]
        invariant = bool(feasible_fallbacks)
        chosen = None
        if world.trigger_active:
            chosen = min(feasible_fallbacks, key=lambda e: e.cost) if feasible_fallbacks else None
            if chosen is None and strict:
                raise NoFeasibleFallbackError(
                    "DDT fallback triggered but no feasible minimal risk maneuver: "
                    + "; ".join(f"{e.candidate.name}: {', '.join(e.reasons)}" for e in evaluations))
        else:
            nominal = next(e for e in evaluations if e.candidate.kind is CandidateKind.NOMINAL)
            if nominal.feasible:
                chosen = nominal
            elif feasible_fallbacks:
                chosen = min(feasible_fallbacks, key=lambda e: e.cost)
        trajectory = build_trajectory(chosen.candidate, world, self.params) if chosen else None
        return MinimalRiskDecision(world.trigger_active, world.health.trigger_reasons,
                                   invariant, evaluations, chosen, trajectory)


def plan_minimal_risk(world: MinimalRiskWorldModel, params: MinimalRiskParams | None = None,
                      strict: bool = False) -> MinimalRiskDecision:
    return SafetyMonitor(params).decide(world, strict=strict)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Minimal risk maneuver (fallback path) demo")
    parser.add_argument("--speed-kmh", type=float, default=80.0)
    parser.add_argument("--deceleration", type=float, default=2.8, help="m/s^2, magnitude")
    parser.add_argument("--shoulder-blocked", action="store_true")
    parser.add_argument("--no-trigger", action="store_true",
                        help="healthy system: nominal driving, invariant check only")
    parser.add_argument("--csv", type=Path, default=None, help="write trajectory support points")
    args = parser.parse_args(argv)
    if args.speed_kmh < 0.0 or args.deceleration <= 0.0:
        parser.error("--speed-kmh must be >= 0 and --deceleration > 0")
    health = HealthStatus() if args.no_trigger else HealthStatus(planner_ok=False)
    world = MinimalRiskWorldModel(ego_speed_mps=args.speed_kmh / 3.6,
                                  shoulder_free=not args.shoulder_blocked, health=health)
    decision = plan_minimal_risk(world, MinimalRiskParams(deceleration=args.deceleration))
    print(f"World model: v={args.speed_kmh:.0f} km/h, shoulder free={world.shoulder_free}, "
          f"trigger={decision.trigger_active} {list(decision.trigger_reasons)}")
    for e in decision.evaluations:
        mark = "ok " if e.feasible else "REJECTED"
        print(f"  [{mark}] {e.candidate.name:48s} cost={e.cost:5.2f} "
              f"max. lat. accel.={e.max_lateral_acceleration:.2f} m/s^2 "
              f"({', '.join(e.reasons) if e.reasons else 'feasible'})")
    if decision.chosen is None:
        print("No feasible fallback - adapt behavior earlier (slow down, more headway).")
        return 2
    chosen = decision.chosen
    print(f"Chosen: {chosen.candidate.name}")
    if chosen.candidate.is_fallback:
        print(f"Standstill after {chosen.stop_time:.1f} s, braking distance "
              f"{chosen.stop_distance:.0f} m, max. lateral acceleration "
              f"{chosen.max_lateral_acceleration:.2f} m/s^2")
    if args.csv and decision.trajectory is not None:
        traj = decision.trajectory
        with open(args.csv, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["t", "x", "y", "theta", "kappa", "dkappa", "v", "a", "s", "d"])
            for i in range(len(traj)):
                writer.writerow([round(float(getattr(traj, name)[i]), 6)
                                 for name in ("t", "x", "y", "theta", "kappa", "dkappa",
                                              "v", "a", "s", "d")])
        print(f"CSV: {args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
