# Minimal risk maneuver (fallback path)

`vdsim.planning.minimal_risk` is the system-level fallback layer above the Werling
planner. The planner's own fallback (Werling 2011, 5.3, `selection.py`) follows the
candidate that stays collision free the longest when no candidate is valid. The minimal
risk maneuver (MRM) answers a different question: if the driving task can no longer be
performed at all — planner, localization or actuator failure, the "DDT fallback" of
SAE J3016 — how does the vehicle reach a minimal risk condition (MRC), a stable stopped
state, preferably on the shoulder instead of in the live lane?

## Pipeline

```
HealthStatus + ego state + objects   (MinimalRiskWorldModel, with uncertainties)
    -> candidates                    nominal / shoulder stop / in-lane stop / hard stop
    -> hard filters + cost           CandidateEvaluation (machine-readable reasons)
    -> SafetyMonitor                 invariant: a feasible MRM exists from this state
    -> PlannedTrajectory             (t, x, y, theta, kappa, dkappa, v, a, s, d)
```

Hard filters: deceleration at most 4.0 m/s² by default (the MRM target value of
UN Regulation No. 157 for ALKS; a parameter, not a compliance claim), shoulder free,
lateral acceleration at most 1.5 m/s², collision-free against the world model's static
objects (ego as a circle inflated by the localization uncertainty), and — with an active
trigger — the candidate must reach an MRC, which rejects nominal driving. The cost is
dominated by the risk of stopping in the live lane, then deceleration and lateral
acceleration as comfort terms.

If no candidate is feasible while the trigger is active, the decision reports
`invariant_satisfied=False` and no trajectory (or raises `NoFeasibleFallbackError` with
`strict=True`). That is deliberate: the correct reaction is to adapt the behavior earlier
— slow down, increase headway — not to emit an unchecked trajectory. Without a trigger,
the monitor still evaluates the invariant every cycle and drives nominally.

## Model

Longitudinal: constant deceleration to standstill, `t_stop = v0/a`,
`s_stop = v0²/(2a)`. Lateral: quintic polynomial (`polynomials.py`) over 6 s by default,
shortened when the stop comes sooner so the lane change completes before standstill; the
lateral-acceleration filter then decides whether the faster lane change is acceptable.
Max. lateral acceleration of the quintic is `(10/√3) · shift / T²`. Conventions are
ISO 8855 (y to the left), so the right-hand shoulder is at `d = -3.6 m`.

Reference case, checked in `tests/planning/test_minimal_risk.py`: 80 km/h, 2.8 m/s²,
free shoulder → shoulder stop, standstill after 7.9 s and 88 m, max. lateral
acceleration 0.58 m/s². With a blocked shoulder the in-lane stop is chosen; above the
deceleration limit with a blocked shoulder, no fallback is feasible.

## Use

```bash
python -m vdsim.planning.minimal_risk --speed-kmh 80 --deceleration 2.8
python -m vdsim.planning.minimal_risk --shoulder-blocked --csv trajectory.csv
python examples/planning/minimal_risk.py --speed-kmh 130 --deceleration 1.5
```

```python
from vdsim.planning.minimal_risk import HealthStatus, MinimalRiskWorldModel, plan_minimal_risk

world = MinimalRiskWorldModel(ego_speed_mps=80 / 3.6, health=HealthStatus(planner_ok=False))
decision = plan_minimal_risk(world)
decision.chosen.candidate.kind   # CandidateKind.SHOULDER_STOP
decision.trajectory              # PlannedTrajectory to standstill on the shoulder
```

## Limits

Objects are treated as static and the ego footprint as a circle; there is no prediction
of other traffic, no jerk-limited deceleration ramp, and the maneuver is planned in the
local frame of a straight road. It is a research and teaching model of the MRM decision,
not a production safety function.
