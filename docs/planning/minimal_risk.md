# Minimal risk maneuver (fallback path)

`vdsim.planning.minimal_risk` is the system-level fallback layer above the Werling
planner. The planner's own fallback (Werling 2011, 5.3, `selection.py`) follows the
candidate that stays collision free the longest when no candidate is valid. The minimal
risk maneuver (MRM) answers a different question: if the driving task can no longer be
performed at all — planner, localization or actuator failure, the "DDT fallback" of
SAE J3016 — how does the vehicle reach a minimal risk condition (MRC), a stable stopped
state, preferably on the shoulder instead of in the live lane?

## Terms

The web page (`/app/fallback`, see below) carries the long-form explanation in English and
German; this is the compact version, with the German terms used there.

| Term | Meaning |
|---|---|
| DDT fallback (DE: *DDT-Fallback*) | Reaction to a failure relevant to the dynamic driving task (DDT) or to leaving the operational design domain (ODD): the user takes over, or the ADS reaches an MRC itself (SAE J3016). Here: planner, localization or actuator failure triggers it; a single failed sensor only degrades. |
| Minimal risk maneuver, MRM (DE: *Minimalrisikomanöver*) | The maneuver that brings the vehicle to an MRC while minimizing risk — brake in lane, change to the shoulder, stop with hazard lights. Operative term in UN Regulation No. 157. |
| Minimal risk condition, MRC (DE: *Minimalrisikozustand*) | The end state: a stable, stopped condition that reduces crash risk when a trip cannot or should not continue (SAE J3016). Here: standstill, preferably on the shoulder. An MRC minimizes risk, it does not eliminate it — a stop in the live lane is not automatically a safe state. |
| Fallback path / trajectory (DE: *Fallback-Pfad*) | Engineering term (not an SAE term) for the concrete trajectory of the MRM, planned in advance or continuously alongside the nominal plan. |
| Emergency maneuver (DE: *Notmanöver*) | Reaction to sudden, immediate collision danger (hard braking, evasive steering) — time-critical and reactive, unlike the planned, multi-stage MRM. Not modeled here. |
| Degraded mode (DE: *Degraded Mode*) | Reduced capability with the driving task still performed (here: one failed sensor); in production typically reduced speed/ODD and larger margins. |

## The fallback invariant

The core idea is not "somehow stop when something breaks", but: only execute trajectories
from which a feasible MRM exists under explicit assumptions about the environment. The
safety monitor evaluates that invariant every cycle — also without a trigger, while driving
nominally — and reports `invariant_satisfied`. If the trigger is active and no candidate
passes the hard filters, the decision contains no trajectory (or raises
`NoFeasibleFallbackError` with `strict=True`): the correct reaction is to adapt the behavior
earlier — slow down, increase headway, do not enter the situation — not to emit an unchecked
maneuver. Try it in the simulation: the `excessive_deceleration` preset (5.0 m/s² demanded,
4.0 m/s² limit) rejects every fallback candidate and ends the run at the trigger instant.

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

## Scenario runs (simulation backend)

`vdsim.simulation.fallback_scenarios` packages the planning layer into deterministic,
reproducible simulation runs for the web app, scripts and tests. A run drives nominally at
constant speed until `trigger_time_s` (default 1 s), then the scenario's fault injection
(health flags) takes effect and the MRM is planned from the ego state reached by then.
Without a trigger (healthy system, single degraded sensor) the nominal candidate is
followed and the invariant is only reported. If no candidate is feasible while the trigger
is active, the run ends at the trigger instant with `invariant_satisfied=False` instead of
emitting an unchecked maneuver. Runs are pure functions of the scenario (no randomness, no
wall clock); the `run_id` is a hash of the canonical scenario description.

Presets (`scenario_presets()`, bilingual titles/descriptions for the web app):
`reference_highway_80`, `blocked_shoulder`, `excessive_deceleration`, `high_speed_130`,
`object_on_shoulder`, `planner_failure`, `localization_failure`, `sensor_degradation`,
`healthy_system`. Every parameter (speed, deceleration and its limit, lane width, shoulder
availability/side, lane-change time, lateral-acceleration limit, sample period, trigger
time, health flags, static objects, position/speed uncertainties) can be overridden with
validation via `MinimalRiskScenario.with_overrides(...)`.

A run result (`MinimalRiskRunResult`) carries the decision, every candidate with
feasibility, machine-readable rejection reasons, cost and its sampled path (`path`:
`t, x, y` in the world frame, starting at the world-model ego pose, decimated to at most
~200 points — clients draw it as delivered instead of re-deriving the maneuver model), the
state timeline
(`nominal`/`degraded` → `mrm` → `mrc`), metrics (time to standstill, braking distance,
max. deceleration, max. sampled lateral acceleration `v²·κ` — larger than the quintic `d''`
filter value per candidate, because braking while shifting adds a term), the world model
with objects and uncertainties, and the sampled trajectory (`t, x, y, theta, v, a, kappa,
ay, s, d, state`). `to_json()`/`write_json()` and `trajectory_csv()`/`write_csv()` export it.

```bash
python examples/planning/minimal_risk_scenarios.py
python examples/planning/minimal_risk_scenarios.py --preset object_on_shoulder --csv out.csv
```

REST service (additive; `POST /minimal-risk` is unchanged):

```bash
curl localhost:8000/minimal-risk/scenarios            # preset catalog
curl -X POST localhost:8000/minimal-risk/scenarios/run \
  -H 'Content-Type: application/json' \
  -d '{"preset": "reference_highway_80", "speed_kmh": 100}'
curl -X POST localhost:8000/minimal-risk/scenarios/run \
  -H 'Content-Type: application/json' \
  -d '{"preset": "custom", "faults": {"localization_ok": false}, "ego_pos_sigma": 0.5}'
```


## Web page

`/app/fallback` in the web app (English/German) is the interactive front end to the scenario
backend: preset picker, speed (30–130 km/h), deceleration (1.0–6.0 m/s²) and trigger-time
sliders, shoulder switch and planner/localization/actuator/camera/LiDAR/radar fault switches
re-run the scenario live against `POST /minimal-risk/scenarios/run`. It shows the animated
top view (lane, shoulder, world-model objects, chosen trajectory and the remaining candidate
paths as delivered by the backend), KPI tiles, the Nominal/Degraded/MRM/MRC state timeline,
the candidate table with hard-filter rejection reasons, `v(t)`/`a(t)`/`y(t)`/`a_y(t)` charts,
per-second samples and CSV/JSON download. A background section below the simulation explains
terms, the invariant, the sensor-to-trajectory pipeline, standards, method comparison,
validation, limits and sources (S1–S28 below) in both languages. Without a reachable API the
page shows a start hint instead of substitute data.

Run it from the repository root (two terminals):

```bash
pip install -e ".[api]"
motion-engine-api --port 8000        # REST API on http://127.0.0.1:8000
cd web && npm ci && npm run dev      # http://localhost:5173/app/fallback
```

With the built web app (`docker compose up`, or
`MOTIONENGINE_WEB_DIR=web/dist motion-engine-api --port 8000`) the page is at
http://localhost:8000/app/fallback.

## Standards and frameworks (compact)

No framework prescribes a planning algorithm; they demand a defined fault reaction ending in
an MRC, monitoring, and a traceable argument that residual risk is acceptable. This is a
summary of roles, not a clause-level citation, and nothing here is a compliance claim.

| Framework | Role for fallback / MRM |
|---|---|
| SAE J3016 | Taxonomy only: levels, DDT, ODD, DDT fallback, MRC. Common language, no requirements, no proof value. |
| UN Regulation No. 157 (ALKS) | The most concrete binding MRM rule (Level 3, motorway): on non-reaction or severe fault, execute an MRM minimizing risk; the 4.0 m/s² MRM deceleration target value used as this model's default limit comes from here. |
| ISO 26262 | Functional safety of E/E systems: hazard analysis, ASIL, safe state, fault detection/reaction times, dependent-failure analysis — why a fallback path needs an independent residual function. |
| ISO 21448 (SOTIF) | Hazards from specification/performance insufficiencies of sensing, perception and prediction without faults — whether the fallback triggers too late, or spuriously. |
| ISO/PAS 8800:2024 | Safety and AI: tailoring of ISO 26262 + ISO 21448 for AI elements, assurance argument, data considerations. |
| ISO/TS 5083:2025 | Guidance for Level 3/4 (successor of ISO/TR 4804): safety by design, V&V, post-deployment, including MRC/MRM concepts. |
| UL 4600 | Goal-based safety case for autonomous products without human supervision: claim–argument–evidence. |
| IEEE Std 2846-2022 | Minimum assumptions about reasonably foreseeable behavior of other road users for safety-related models. |
| UNECE ADS regulation | Outcome-oriented requirements, safety management, structured safety case, in-service monitoring. Cited here as the January 2026 draft (ECE/TRANS/WP.29/GRVA/2026/3), not as adopted law. |

Method families compared on the web page: parallel planning (nominal + fallback every cycle —
the family this implementation belongs to), sampling/lattice in Frenet coordinates, trajectory
optimization/MPC, contingency planning, reachability analysis, safety filter / control barrier
functions, and safety monitor / runtime assurance (Simplex). Every formal guarantee is
conditional on its behavior and model assumptions. Validation likewise cannot rest on test
kilometres alone (Kalra & Paddock, RAND 2016 [S28]); production arguments combine simulation,
closed-course and public-road testing, formal analysis and in-service monitoring — this
repository's contribution is a deterministic, inspectable decision model with regression
tests, not a validation claim.

## Sources

Selection behind the web page's background section (norm texts are mostly paywalled, so
official scope pages, UNECE originals and open papers are cited; preprints are marked in
their labels). The UNECE ADS regulation is a January 2026 draft, not adopted law.

- [S1] [SAE J3016 MRC definition, cited in: Minimal Risk Maneuvers of Automated Vehicles, MDPI 2023](https://www.mdpi.com/2313-576X/9/1/7)
- [S2] [UNECE FRAV, Common Functional Performance Requirements (FRAV-02-15)](https://wiki.unece.org/download/attachments/92013878/FRAV-02-15.pdf?api=v2)
- [S3] [Stolte et al. on ISO/TR 4804, safe state vs. MRC](https://d-nb.info/1268108790/34)
- [S4] [UNECE FRAV-01-08 (MRM vs. emergency maneuver)](https://wiki.unece.org/download/attachments/87622238/FRAV-01-08.pdf?api=v2)
- [S5] [IEEE 2846 Working Group, scope and overview](https://sagroups.ieee.org/2846/)
- [S6] [Stolte et al. (2022), fault-tolerance taxonomy, DOI 10.1109/TIV.2021.3129933](https://arxiv.org/abs/2106.11042v2)
- [S7] [Shalev-Shwartz, Shammah & Shashua (2017), Responsibility-Sensitive Safety, arXiv:1708.06374](https://arxiv.org/pdf/1708.06374)
- [S8] [ISO, ISO/TS 5083:2025 catalogue and scope](https://www.iso.org/standard/81920.html)
- [S9] [UNECE UN R157 amendment documents (MRM, 4.0 m/s², MRM lane change)](https://wiki.unece.org/download/attachments/136446553/UNR157-11-05.pdf?api=v2)
- [S10] [ATIC, UN R157 Automated Lane Keeping Systems (summary)](https://www.atic-ts.com/certification-service/european-automated-lane-keeping-systems-r157/)
- [S11] [UNECE, Proposal for a new UN Regulation on ADS, ECE/TRANS/WP.29/GRVA/2026/3 (draft)](https://wiki.unece.org/download/attachments/310575388/ECE-TRANS-WP.29-GRVA-2026-03.pdf?api=v2)
- [S12] [Connected Automated Driving, UNECE GRVA adopts draft global regulation on ADS, 13 Feb 2026](https://www.connectedautomateddriving.eu/blog/unece-grva-adopts-draft-global-regulation-on-automated-driving-systems/)
- [S13] [ISO, ISO 21448 (SOTIF) scope](https://www.iso.org/standard/93071.html)
- [S14] [ISO/PAS 8800:2024 abstract and metadata](https://connect.snv.ch/en/isopas-8800-2024-3)
- [S15] [UL 4600, 3rd edition, scope summary](https://store.accuristech.com/standards/ul-4600?product_id=3048268)
- [S16] [Heikkilä (VTT), Safety Case procedure & ANSI/UL 4600, 2021](https://cris.vtt.fi/ws/portalfiles/portal/43567116/2021_01_15_UL4600_FIMA_workshop.pdf)
- [S17] [Pek, Manzinger, Koschi & Althoff (2020), online verification, DOI 10.1038/s42256-020-0225-y](https://doi.org/10.1038/s42256-020-0225-y)
- [S18] [Klischat & Althoff, multi-step reachable-set computation](https://mediatum.ub.tum.de/doc/1545516/fmijeflnxqwudboom8v02c3v1.Klischat-2020-ITSC-1.pdf)
- [S19] [Ames et al. (2019), Control Barrier Functions, arXiv:1903.11199](https://arxiv.org/pdf/1903.11199)
- [S20] [Rhinehart et al. (2021), Contingencies from Observations (preprint)](https://arxiv.org/abs/2104.10558)
- [S21] [Mustafa et al. (2024), risk-aware contingency planning, DOI 10.1109/TIV.2024.3411530](https://doi.org/10.1109/TIV.2024.3411530)
- [S22] [Wang, He & Althoff, contingency planning with mixed-integer programming](https://mediatum.ub.tum.de/download/1850738/1850738.pdf)
- [S23] [Krook et al. (2019), formal verification of a safe-stop supervisor, ICRA](https://web-test.research.chalmers.se/publication/515019/file/515019_Fulltext.pdf)
- [S24] [Duerr et al., fail-safe emergency-stop maneuver optimization, arXiv:2405.08401](https://arxiv.org/pdf/2405.08401)
- [S25] [Shi et al., grid-centric traffic scenario perception (review)](https://arxiv.org/abs/2303.01212)
- [S26] [Fail-operational control architecture and dead reckoning for positioning failures, Sensors 20(2):442 (2020)](https://www.mdpi.com/1424-8220/20/2/442)
- [S27] [Brettin, Salem, Hans & Maurer (2026), teleoperation ODD based on MRM capability (preprint)](https://arxiv.org/pdf/2605.29818)
- [S28] [Kalra & Paddock (2016), Driving to Safety, RAND RR-1478, DOI 10.7249/RR1478](https://www.rand.org/pubs/research_reports/RR1478.html)

## Limits

- Static objects only; other road users do not react to the MRM (no rear-end risk, no
  overtaking of the stopped vehicle), and there is no prediction of other traffic.
- Local straight-road frame: one lane, one shoulder, no curvature, intersections or
  commitment-point geometry.
- Constant deceleration without a jerk ramp; the longitudinal step at the trigger is
  idealized.
- Four hand-designed candidates instead of a sampled or optimized candidate set; cost
  weights are illustrative, not calibrated risk.
- Health is binary (failed/healthy); gradual degradation, detection delays and false alarms
  are not modeled. The speed uncertainty is carried in the world model but not yet
  propagated; the position uncertainty inflates the collision check.
- Collision check: ego as a circle inflated by the localization uncertainty against oriented
  rectangles — conservative, but no swept volume or prediction uncertainty.
- No claim of compliance with UN R157 or any other standard; the 4.0 m/s² value is a
  parameter taken from it.

It is a research and teaching model of the MRM decision, not a production safety function.
