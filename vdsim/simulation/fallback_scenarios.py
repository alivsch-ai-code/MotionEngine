"""Deterministic minimal-risk (DDT fallback) scenario runs for simulation and the REST service.

This module is the scenario layer above :mod:`vdsim.planning.minimal_risk`: it does not plan
anything itself, it packages the planning layer into reproducible simulation runs that a
frontend (or a test, or a script) can drive without re-implementing the setup:

    MinimalRiskScenario (preset or custom parameters, fault injection via health flags,
                         world-model objects and uncertainties)
        -> run_minimal_risk_scenario()
        -> MinimalRiskRunResult (decision, candidates with rejection reasons and costs,
                                 state timeline Nominal/Degraded/MRM/MRC, metrics,
                                 sampled trajectory, CSV/JSON export)

A run drives nominally (constant speed, straight road, ISO 8855: x forward, y left, so the
right shoulder is at negative y) until ``trigger_time_s``; at that moment the health flags of
the scenario take effect and :func:`vdsim.planning.minimal_risk.plan_minimal_risk` plans from
the ego state reached by then. Without an active trigger (healthy system, or a single
degraded sensor) the nominal candidate is followed for its horizon and the safety monitor
still reports whether a feasible MRM would exist. If the trigger is active but no candidate
passes the hard filters, the run ends at the trigger instant with
``invariant_satisfied=False`` and no maneuver trajectory: emitting an unchecked trajectory
would hide exactly the situation the invariant is meant to surface.

Runs are pure functions of the scenario: no randomness, no wall clock, no I/O. The same
scenario always yields the same result, including the ``run_id`` (a hash of the canonical
scenario description), so results can be compared and regression-tested byte for byte.

It lives in ``vdsim/simulation`` (not ``vdsim/planning``) because it is a simulation/scenario
concern -- time series, metrics, export -- built on the planning layer, and because the
repository's mypy gate (AGENTS.md) covers ``vdsim/simulation`` and ``vdsim/service``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from dataclasses import asdict, dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Any

from ..framework.types import ObjectState
from ..planning.minimal_risk import (
    CandidateEvaluation,
    HealthStatus,
    MinimalRiskParams,
    MinimalRiskWorldModel,
    build_trajectory,
    plan_minimal_risk,
)

__all__ = [
    "FaultInjection",
    "MinimalRiskRunResult",
    "MinimalRiskScenario",
    "ScenarioObject",
    "SystemState",
    "get_scenario_preset",
    "list_scenario_presets",
    "run_minimal_risk_scenario",
    "scenario_presets",
]


class SystemState(str, Enum):
    """System-level state of a fallback run, as shown in the state timeline."""

    NOMINAL = "nominal"      # driving task performed, no fault
    DEGRADED = "degraded"    # a sensor is degraded, driving task still performed
    MRM = "mrm"              # minimal risk maneuver running (or triggered, none feasible)
    MRC = "mrc"              # minimal risk condition reached: stable standstill


@dataclass(frozen=True)
class FaultInjection:
    """Injected subsystem faults, mapped onto the planning layer's ``HealthStatus``.

    ``True`` means healthy. A failed planner, localization or actuator path triggers the
    DDT fallback; a failed camera/lidar/radar only degrades the system (see
    :class:`vdsim.planning.minimal_risk.HealthStatus`).
    """

    camera: bool = True
    lidar: bool = True
    radar: bool = True
    localization_ok: bool = True
    planner_ok: bool = True
    actuators_ok: bool = True

    def to_health_status(self) -> HealthStatus:
        return HealthStatus(camera=self.camera, lidar=self.lidar, radar=self.radar,
                            localization_ok=self.localization_ok, planner_ok=self.planner_ok,
                            actuators_ok=self.actuators_ok)

    @property
    def trigger_active(self) -> bool:
        return self.to_health_status().trigger_active

    @property
    def degraded(self) -> bool:
        return self.to_health_status().degraded


@dataclass(frozen=True)
class ScenarioObject:
    """A static world-model object (world frame, ISO 8855, SI units)."""

    id: int = 1
    type: str = "static"
    x: float = 0.0
    y: float = 0.0
    psi: float = 0.0
    length: float = 4.5
    width: float = 1.8

    def __post_init__(self) -> None:
        for name in ("x", "y", "psi", "length", "width"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"object {name} must be finite, got {getattr(self, name)}")
        if self.length <= 0.0 or self.width <= 0.0:
            raise ValueError(f"object length/width must be > 0, got {self.length}/{self.width}")

    def to_object_state(self) -> ObjectState:
        return ObjectState(id=self.id, type=self.type, x=self.x, y=self.y, psi=self.psi,
                           length=self.length, width=self.width)


# validated parameter ranges: (min, max, min_is_exclusive)
_RANGES: dict[str, tuple[float, float, bool]] = {
    "speed_kmh": (0.0, 200.0, False),
    "deceleration": (0.0, 10.0, True),
    "max_deceleration": (0.0, 10.0, True),
    "lane_width": (0.0, 6.0, True),
    "lane_change_time": (0.0, 20.0, True),
    "max_lateral_acceleration": (0.0, 5.0, True),
    "dt": (0.01, 1.0, False),
    "trigger_time_s": (0.0, 30.0, False),
    "ego_pos_sigma": (0.0, 5.0, False),
    "ego_speed_sigma": (0.0, 5.0, False),
}


@dataclass(frozen=True)
class MinimalRiskScenario:
    """One reproducible fallback scenario: parameters, fault injection, world model.

    Defaults are the reference case (80 km/h, planner failure after 1 s, free shoulder,
    2.8 m/s^2). Titles/descriptions are bilingual (English/German) because the web app is;
    the machine-readable fields stay language-neutral.
    """

    id: str = "custom"
    title: str = "Custom scenario"
    title_de: str = "Eigenes Szenario"
    description: str = ""
    description_de: str = ""
    speed_kmh: float = 80.0
    deceleration: float = 2.8           # m/s^2, magnitude, regular MRM candidates
    max_deceleration: float = 4.0       # m/s^2, hard limit (UN R157 MRM target value)
    lane_width: float = 3.6             # m, lateral shift lane center -> shoulder center
    shoulder_free: bool = True
    shoulder_side: int = -1             # -1: right shoulder (y left, ISO 8855); +1: left
    lane_change_time: float = 6.0       # s, nominal duration of the quintic lane change
    max_lateral_acceleration: float = 1.5  # m/s^2, hard limit
    dt: float = 0.1                     # s, trajectory sample period
    trigger_time_s: float = 1.0         # s of nominal driving before the faults take effect
    faults: FaultInjection = field(default_factory=lambda: FaultInjection(planner_ok=False))
    objects: tuple[ScenarioObject, ...] = ()
    ego_pos_sigma: float = 0.0          # m, localization uncertainty (inflates collision check)
    ego_speed_sigma: float = 0.0        # m/s, speed uncertainty (reported, not yet propagated)

    def __post_init__(self) -> None:
        for name, (low, high, exclusive) in _RANGES.items():
            value = float(getattr(self, name))
            if not math.isfinite(value) or value > high or (value <= low if exclusive else value < low):
                bound = f"({low}, {high}]" if exclusive else f"[{low}, {high}]"
                raise ValueError(f"{name} must be in {bound}, got {value}")
        if self.shoulder_side not in (-1, 1):
            raise ValueError(f"shoulder_side must be -1 or +1, got {self.shoulder_side}")

    @property
    def speed_mps(self) -> float:
        return self.speed_kmh / 3.6

    def with_overrides(self, **overrides: Any) -> MinimalRiskScenario:
        """Copy with validated parameter overrides; unknown keys are an error, not ignored."""
        unknown = sorted(set(overrides) - set(asdict(self)))
        if unknown:
            raise ValueError(f"unknown scenario parameter(s): {', '.join(unknown)}")
        return replace(self, **overrides)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def _params(self) -> MinimalRiskParams:
        return MinimalRiskParams(deceleration=self.deceleration,
                                 max_deceleration=self.max_deceleration,
                                 lane_width=self.lane_width, shoulder_side=self.shoulder_side,
                                 lane_change_time=self.lane_change_time,
                                 max_lateral_acceleration=self.max_lateral_acceleration, dt=self.dt)


def _preset(**kwargs: Any) -> MinimalRiskScenario:
    return MinimalRiskScenario(**kwargs)


_PRESETS: tuple[MinimalRiskScenario, ...] = (
    _preset(
        id="reference_highway_80",
        title="Reference: highway, 80 km/h, planner failure",
        title_de="Referenz: Autobahn, 80 km/h, Planer-Ausfall",
        description="Planner fails at 80 km/h; free shoulder. The reference case of the MRM "
                    "layer: shoulder stop at 2.8 m/s^2, standstill after 7.9 s and 88 m.",
        description_de="Planer fällt bei 80 km/h aus; Standstreifen frei. Referenzfall der "
                       "MRM-Schicht: Halt auf dem Standstreifen mit 2,8 m/s², Stillstand "
                       "nach 7,9 s und 88 m.",
    ),
    _preset(
        id="blocked_shoulder",
        title="Blocked shoulder",
        title_de="Blockierter Standstreifen",
        description="Planner fails at 80 km/h and the shoulder is not available, so the "
                    "shoulder candidates are rejected and the vehicle stops in its lane.",
        description_de="Planer fällt bei 80 km/h aus und der Standstreifen ist nicht "
                       "verfügbar; die Standstreifen-Kandidaten werden verworfen und das "
                       "Fahrzeug hält in der Spur.",
        shoulder_free=False,
    ),
    _preset(
        id="excessive_deceleration",
        title="Deceleration above the limit",
        title_de="Zu harte Verzögerung",
        description="The requested MRM deceleration (5.0 m/s^2) exceeds the 4.0 m/s^2 hard "
                    "limit, so every fallback candidate is rejected and the invariant is "
                    "violated: the behavior would have had to adapt earlier.",
        description_de="Die geforderte MRM-Verzögerung (5,0 m/s²) überschreitet den harten "
                       "Grenzwert von 4,0 m/s²; alle Fallback-Kandidaten werden verworfen "
                       "und die Invariante ist verletzt: Das Verhalten hätte früher "
                       "angepasst werden müssen.",
        deceleration=5.0,
    ),
    _preset(
        id="high_speed_130",
        title="High speed: 130 km/h",
        title_de="Hohe Geschwindigkeit: 130 km/h",
        description="Planner fails at 130 km/h; free shoulder. Same deceleration, much "
                    "longer braking distance: the speed, not the maneuver, dominates.",
        description_de="Planer fällt bei 130 km/h aus; Standstreifen frei. Gleiche "
                       "Verzögerung, deutlich längerer Bremsweg: Die Geschwindigkeit, nicht "
                       "das Manöver, dominiert.",
        speed_kmh=130.0,
    ),
    _preset(
        id="object_on_shoulder",
        title="Object on the shoulder",
        title_de="Objekt auf dem Standstreifen",
        description="The shoulder is formally free, but a stopped vehicle stands on it. The "
                    "world model's collision check rejects the shoulder candidates and the "
                    "vehicle stops in its lane.",
        description_de="Der Standstreifen ist formal frei, aber ein stehendes Fahrzeug steht "
                       "darauf. Die Kollisionsprüfung des Weltmodells verwirft die "
                       "Standstreifen-Kandidaten und das Fahrzeug hält in der Spur.",
        objects=(ScenarioObject(id=1, type="car", x=95.0, y=-3.6),),
    ),
    _preset(
        id="planner_failure",
        title="Planner failure at 100 km/h",
        title_de="Planer-Ausfall bei 100 km/h",
        description="The motion planner fails at 100 km/h; localization and actuators are "
                    "healthy, so the MRM layer plans the shoulder stop itself.",
        description_de="Der Bewegungsplaner fällt bei 100 km/h aus; Lokalisierung und "
                       "Aktoren sind gesund, also plant die MRM-Schicht den Halt auf dem "
                       "Standstreifen selbst.",
        speed_kmh=100.0,
    ),
    _preset(
        id="localization_failure",
        title="Localization failure",
        title_de="Lokalisierungs-Ausfall",
        description="Localization fails at 80 km/h with 0.5 m position uncertainty, which "
                    "inflates the collision check; the shoulder stop stays feasible.",
        description_de="Die Lokalisierung fällt bei 80 km/h aus, mit 0,5 m "
                       "Positionsunsicherheit, die die Kollisionsprüfung aufbläht; der Halt "
                       "auf dem Standstreifen bleibt machbar.",
        faults=FaultInjection(localization_ok=False),
        ego_pos_sigma=0.5,
    ),
    _preset(
        id="sensor_degradation",
        title="Sensor degradation (degraded mode)",
        title_de="Sensor-Degradation (Degraded Mode)",
        description="The camera fails but lidar and radar remain: no DDT fallback trigger, "
                    "the system drives on in degraded mode while the monitor keeps checking "
                    "that a feasible MRM exists.",
        description_de="Die Kamera fällt aus, Lidar und Radar bleiben: kein DDT-Fallback-"
                       "Trigger, das System fährt im Degraded Mode weiter, während der "
                       "Monitor weiter prüft, ob ein machbares MRM existiert.",
        faults=FaultInjection(camera=False),
    ),
    _preset(
        id="healthy_system",
        title="Healthy system (no trigger)",
        title_de="Gesundes System (kein Trigger)",
        description="No fault at all: nominal driving, and the safety monitor only reports "
                    "that a feasible fallback would exist if it were needed.",
        description_de="Kein Fehler: Nominalfahrt, und der Safety Monitor meldet nur, dass "
                       "ein machbarer Fallback existieren würde, falls er gebraucht würde.",
        faults=FaultInjection(),
    ),
)


def scenario_presets() -> tuple[MinimalRiskScenario, ...]:
    """All built-in scenario presets, in presentation order."""
    return _PRESETS


def get_scenario_preset(preset_id: str) -> MinimalRiskScenario:
    """One preset by id; raises ``ValueError`` listing the known ids."""
    for preset in _PRESETS:
        if preset.id == preset_id:
            return preset
    raise ValueError(f"unknown scenario preset '{preset_id}', "
                     f"available: {[p.id for p in _PRESETS]}")


def list_scenario_presets() -> list[dict[str, Any]]:
    """JSON-ready preset catalog (id, bilingual titles/descriptions, parameters)."""
    return [preset.to_dict() for preset in _PRESETS]


@dataclass(frozen=True)
class MinimalRiskRunResult:
    """Structured result of one scenario run; ``to_dict`` is the wire/export format."""

    run_id: str
    scenario: dict[str, Any]
    trigger_active: bool
    trigger_reasons: list[str]
    degraded: bool
    invariant_satisfied: bool
    chosen: str | None                    # CandidateKind value, None if none feasible
    candidates: list[dict[str, Any]]      # every candidate: feasible, reasons, cost, path, ...
    state_timeline: list[dict[str, Any]]  # [{state, t_start, t_end}], contiguous
    metrics: dict[str, Any]
    trajectory: dict[str, list[Any]]      # columnar: t, x, y, theta, v, a, kappa, ay, s, d, state
    world_model: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int | None = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False, sort_keys=True)

    def write_json(self, path: str | Path) -> Path:
        target = Path(path)
        target.write_text(self.to_json() + "\n", encoding="utf-8")
        return target

    def trajectory_csv(self) -> str:
        """Trajectory as CSV text (one row per sample, SI units, ISO 8855)."""
        columns = ("t", "x", "y", "theta", "v", "a", "kappa", "ay", "s", "d", "state")
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(columns)
        for i in range(len(self.trajectory["t"])):
            writer.writerow([self.trajectory[name][i] if name == "state"
                             else f"{self.trajectory[name][i]:.6f}" for name in columns])
        return buffer.getvalue()

    def write_csv(self, path: str | Path) -> Path:
        target = Path(path)
        target.write_text(self.trajectory_csv(), encoding="utf-8")
        return target


def _run_id(scenario: MinimalRiskScenario) -> str:
    canonical = json.dumps(scenario.to_dict(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _pre_trigger_samples(scenario: MinimalRiskScenario, state: SystemState) -> dict[str, list[Any]]:
    """Constant-speed straight driving from t=0 to the trigger instant (inclusive)."""
    v0 = scenario.speed_mps
    n = int(round(scenario.trigger_time_s / scenario.dt))
    t = [round(i * scenario.dt, 10) for i in range(n + 1)]
    if t[-1] != scenario.trigger_time_s:
        t.append(scenario.trigger_time_s)
    return {"t": t, "x": [v0 * ti for ti in t], "y": [0.0] * len(t),
            "theta": [0.0] * len(t), "v": [v0] * len(t), "a": [0.0] * len(t),
            "kappa": [0.0] * len(t), "ay": [0.0] * len(t),
            "s": [v0 * ti for ti in t], "d": [0.0] * len(t),
            "state": [state.value] * len(t)}


def _candidate_dict(evaluation: CandidateEvaluation, world: MinimalRiskWorldModel,
                    params: MinimalRiskParams) -> dict[str, Any]:
    """Candidate wire format: evaluation plus its sampled path (t, x, y) from the backend.

    The path is the candidate's own trajectory in the world frame (ISO 8855, SI units),
    starting at the world-model ego pose at the trigger instant, decimated to at most
    ~200 points (first and last sample kept) so fine sample periods stay cheap to ship.
    Clients draw it as delivered instead of re-deriving the maneuver model.
    """
    traj = build_trajectory(evaluation.candidate, world, params)
    n = len(traj.t)
    stride = max(1, math.ceil(n / 200))
    idx = list(range(0, n, stride))
    if idx[-1] != n - 1:
        idx.append(n - 1)
    result = evaluation.to_dict()
    result["path"] = {"t": [float(traj.t[i]) for i in idx],
                      "x": [float(traj.x[i]) for i in idx],
                      "y": [float(traj.y[i]) for i in idx]}
    return result


def run_minimal_risk_scenario(scenario: MinimalRiskScenario) -> MinimalRiskRunResult:
    """Run one scenario deterministically and return the structured result.

    See the module docstring for the run semantics (nominal phase, fault injection at
    ``trigger_time_s``, MRM planning, honest no-feasible-fallback outcome).
    """
    health = scenario.faults.to_health_status()
    trigger = health.trigger_active
    degraded = health.degraded
    pre_state = SystemState.DEGRADED if degraded and not trigger else SystemState.NOMINAL
    v0 = scenario.speed_mps
    trigger_time = scenario.trigger_time_s if trigger else 0.0
    ego_x_at_trigger = v0 * trigger_time

    world = MinimalRiskWorldModel(
        ego_speed_mps=v0, shoulder_free=scenario.shoulder_free, health=health,
        objects=tuple(obj.to_object_state() for obj in scenario.objects),
        ego_x=ego_x_at_trigger, ego_y=0.0, ego_psi=0.0, t=trigger_time,
        ego_pos_sigma=scenario.ego_pos_sigma, ego_speed_sigma=scenario.ego_speed_sigma)
    decision = plan_minimal_risk(world, scenario._params())
    chosen = decision.chosen

    # --- trajectory: nominal phase + planned maneuver (or nominal horizon)
    if trigger:
        trajectory = _pre_trigger_samples(scenario, SystemState.NOMINAL)
    else:
        trajectory = {name: [] for name in
                      ("t", "x", "y", "theta", "v", "a", "kappa", "ay", "s", "d", "state")}
    maneuver_state = SystemState.MRM if trigger else pre_state
    if decision.trajectory is not None:
        traj = decision.trajectory
        offset = 1 if trigger and len(trajectory["t"]) else 0  # trigger sample already present
        for i in range(offset, len(traj)):
            v_i, kappa_i = float(traj.v[i]), float(traj.kappa[i])
            trajectory["t"].append(float(traj.t[i]))
            trajectory["x"].append(float(traj.x[i]))
            trajectory["y"].append(float(traj.y[i]))
            trajectory["theta"].append(float(traj.theta[i]))
            trajectory["v"].append(v_i)
            trajectory["a"].append(float(traj.a[i]))
            trajectory["kappa"].append(kappa_i)
            trajectory["ay"].append(v_i * v_i * kappa_i)
            trajectory["s"].append(ego_x_at_trigger + float(traj.s[i]))
            trajectory["d"].append(float(traj.d[i]))
            reached_mrc = trigger and v_i == 0.0
            trajectory["state"].append(
                (SystemState.MRC if reached_mrc else maneuver_state).value)

    duration = trajectory["t"][-1] if trajectory["t"] else 0.0
    reaches_mrc = bool(trigger and chosen is not None and chosen.candidate.reaches_mrc)
    standstill_time = duration if reaches_mrc else None

    # --- state timeline (contiguous segments covering the run)
    timeline: list[dict[str, Any]] = []
    if trigger and trigger_time > 0.0:
        timeline.append({"state": SystemState.NOMINAL.value,
                         "t_start": 0.0, "t_end": trigger_time})
    if trigger:
        timeline.append({"state": SystemState.MRM.value,
                         "t_start": trigger_time, "t_end": duration})
        if reaches_mrc:
            timeline.append({"state": SystemState.MRC.value,
                             "t_start": duration, "t_end": duration})
    else:
        timeline.append({"state": pre_state.value, "t_start": 0.0, "t_end": duration})

    metrics: dict[str, Any] = {
        "initial_speed_kmh": scenario.speed_kmh,
        "initial_speed_mps": v0,
        "trigger_time_s": trigger_time if trigger else None,
        "time_to_standstill_s": (standstill_time - trigger_time) if standstill_time is not None else None,
        "standstill_time_s": standstill_time,
        "braking_distance_m": chosen.stop_distance if reaches_mrc and chosen is not None else None,
        "total_distance_m": trajectory["s"][-1] if trajectory["s"] else 0.0,
        "max_deceleration_mps2": max((abs(a) for a in trajectory["a"] if a < 0.0), default=0.0),
        # sampled normal acceleration v^2*kappa of the driven trajectory; the candidate
        # filter value (quintic d'' maximum) stays available per candidate and is smaller,
        # because braking while shifting adds a decel*d'/v term to the normal acceleration
        "max_lateral_acceleration_mps2": max((abs(ay) for ay in trajectory["ay"]), default=0.0),
        "final_speed_mps": trajectory["v"][-1] if trajectory["v"] else v0,
        "final_x_m": trajectory["x"][-1] if trajectory["x"] else 0.0,
        "final_y_m": trajectory["y"][-1] if trajectory["y"] else 0.0,
        "duration_s": duration,
        "sample_count": len(trajectory["t"]),
        "reaches_mrc": reaches_mrc,
    }
    world_model = {
        "ego": {"x": ego_x_at_trigger, "y": 0.0, "psi": 0.0, "speed_mps": v0,
                "speed_kmh": scenario.speed_kmh, "t": trigger_time},
        "shoulder_free": scenario.shoulder_free,
        "shoulder_side": scenario.shoulder_side,
        "lane_width_m": scenario.lane_width,
        "health": asdict(scenario.faults),
        "objects": [asdict(obj) for obj in scenario.objects],
        "uncertainties": {"ego_pos_sigma_m": scenario.ego_pos_sigma,
                          "ego_speed_sigma_mps": scenario.ego_speed_sigma},
    }
    return MinimalRiskRunResult(
        run_id=_run_id(scenario), scenario=scenario.to_dict(),
        trigger_active=trigger, trigger_reasons=list(decision.trigger_reasons),
        degraded=degraded, invariant_satisfied=decision.invariant_satisfied,
        chosen=chosen.candidate.kind.value if chosen is not None else None,
        candidates=[_candidate_dict(e, world, scenario._params())
                    for e in decision.evaluations],
        state_timeline=timeline, metrics=metrics, trajectory=trajectory,
        world_model=world_model)
