<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/motionengine-logo-dark.svg">
  <img alt="MotionEngine" src="docs/brand/motionengine-logo-light.svg" width="420">
</picture>

### Motion planning and vehicle dynamics you can see, verify and explain.

Werling trajectory planning, five vehicle dynamics models from 4 to 24 states, controllers, an automated driving
stack, neural vehicle models, a REST API and a web app, in one open-source Python package.

[![Build](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/build.yml/badge.svg)](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/build.yml)
[![Tests](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/test.yml/badge.svg)](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/test.yml)
[![Coverage](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/coverage.yml/badge.svg)](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/coverage.yml)
[![CodeQL](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/security.yml/badge.svg)](https://github.com/alivsch-ai-code/MotionEngine/actions/workflows/security.yml)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://docs.astral.sh/ruff/)

[Quick start](#quick-start) · [Fallback simulation](#fallback--minimal-risk-simulation) · [Why MotionEngine](#why-motionengine) · [Web app](#web-app) · [Features](#features) ·
[Performance](#performance) · [Documentation](docs/) · [Contributing](CONTRIBUTING.md)

<br/>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/app/inspector-dark.png">
  <img alt="Trajectory inspector: candidate set of the Werling planner and the derivation of the selected lateral quintic polynomial" src="docs/images/app/inspector-light.png" width="100%">
</picture>

<sub>The trajectory inspector re-derives one planning cycle step by step: every formula with the numbers the planner used.</sub>

</div>

---

## Why MotionEngine

| | |
|---|---|
| **Explainable, not a black box** | Every planned trajectory can be opened in the trajectory inspector: start state, quintic and quartic polynomials with their coefficients, cost terms, selection among all candidates, Frenet → world transform, restrictions and the single-track physics behind it. The coefficients are re-derived independently and match the planner to 2·10⁻¹⁶. |
| **Faithful to the paper** | The Werling planner implements Werling (2011) closely, including the time-consistent replanning: changing the replanning period changes the result by 0.00 cm, while a naive Frenet planner drifts by 6.5 cm. Each step cites the section and equation it implements. |
| **Physics at the fidelity you need** | Five vehicle models from a 4-state kinematic bicycle to a 24-state multibody model, three tire models (linear, Pacejka Magic Formula, brush), powertrain, brakes, actuators with latency, ABS/TCS/ESP. All models share one interface and run faster than real time. |
| **Neural vehicle models included** | Train a neural surrogate of any physics model in seconds without extra frameworks, or connect your own ONNX file or HTTP endpoint. A closed-loop comparison against the physics model shows how far you can trust it before you use it in a simulation. |
| **Made for learning** | Thirteen lessons ask a question, run a real experiment and show the numbers that answer it. The controller lab shows every control law as a formula with the value of each term at any moment; the trajectory inspector does the same for one planning cycle. Conditions go from ideal to realistic (double-track vehicle, actuator dynamics, sensor noise, friction), so you see what an algorithm is worth outside the textbook. |
| **Checked against real cars** | The single-track model is replayed with 46 hours of measured drives of four production cars. With public parameters and no fit it explains 79 to 95 % of the measured lateral acceleration of three of them; the [validation report](docs/validation/measured_data.md) also shows where it does not. |
| **Ready to deploy** | REST API with OpenAPI, API key, concurrency and runtime limits, Prometheus metrics and a Docker image that ships the web app. `docker compose up` gives you the whole platform on port 8000. |
| **Tested and measured** | 860+ tests including physical plausibility, Monte Carlo and scenario regression against golden KPIs; CI on Linux and Windows with Python 3.10–3.13, CodeQL and secret scanning. Every performance number in this README is reproducible with `benchmarks/run_benchmarks.py`. |
| **A fallback you can break** | The [fallback / minimal-risk simulation](#fallback--minimal-risk-simulation) injects planner, localization, actuator and sensor faults into a deterministic scenario backend and shows whether a minimal risk maneuver still exists — candidates with hard-filter rejection reasons, the safety invariant, state timeline and trajectory, plus a bilingual background section on DDT fallback, MRM/MRC, standards and validation. Push the deceleration past the 4.0 m/s² limit and the invariant flips: no feasible fallback, no unchecked trajectory. |
| **Just ask** | The assistant in the web app turns a sentence like *"double lane change at 100 km/h on a wet road with the sports car"* into simulations and plans, runs them with the real models and explains the numbers. It answers in English or German. |
| **Built to be extended** | Vehicle models, tire models, controllers, maneuvers and planner nodes plug into a registry: add a component without touching the core, in Python, C++ or Rust. |

---

## Web app

A browser UI on top of the REST API, in **English and German**, with a **dark and a light theme**. It works on a phone as well.

| Trajectory inspector: vehicle physics | Neural models: training and closed-loop validation |
|---|---|
| <img src="docs/images/app/physics-dark.png" alt="Vehicle physics step: axle forces, slip angles, steering angle and friction utilization with values"> | <img src="docs/images/app/models-dark.png" alt="Neural model with R² per output, training loss and closed-loop comparison with the physics model"> |

| Learn: a lesson with its experiment and answer | Controller lab: the control law with the value of every term |
|---|---|
| <img src="docs/images/app/learn-dark.png" alt="Lesson 1: Pure Pursuit with three look-ahead gains on an S-curve, table of errors, error curves and the answer"> | <img src="docs/images/app/control-law-dark.png" alt="Stanley control law as a formula, with the vehicle state and the value of each term at 5.5 s"> |

<img src="docs/images/app/control-dark.png" alt="Controller lab: Pure Pursuit, Stanley and LQR on an S-curve with KPIs, paths and error curves" width="100%">

<img src="docs/images/app/simulate-dark.png" alt="Simulation page: ISO double lane change with the double-track model, KPIs and driven path" width="100%">

<img src="docs/images/app/workbench-dark.png" alt="Workbench: highway overtaking run with the candidate set of one planning cycle, timeline and planner details" width="100%">

<img src="docs/images/app/editor-dark.png" alt="Trajectory editor: draggable waypoints, path colored by speed, friction area, speed and curvature over distance" width="100%">

<img src="docs/images/app/parking-dark.png" alt="Parking page: reverse parallel parking, planned moves (forward solid, reverse dashed), KPIs and the animated vehicle" width="100%">

| Page | What it does |
|---|---|
| **Assistant** | type what you want to try; Claude runs simulations, planning cycles and predictions with MotionEngine's tools, shows each result as a card with KPIs and plots, and explains it |
| **Learn** | thirteen lessons on tracking control, planning and the whole system: a question, a real experiment, the numbers, the answer |
| **Controller lab** | Pure Pursuit, Stanley, LQR, MPC and the Werling controller on the same path and vehicle; KPIs, signals and the control law with the value of every term at any moment; friction, actuator dynamics, side force |
| **Simulation** | maneuver, vehicle, vehicle model and controllers; KPIs with units, time series and top view; run comparison (KPI table, overlaid paths and signals), PDF report, save and load runs |
| **Fallback / Minimal risk** | fault injection (planner, localization, actuators, camera/LiDAR/radar) against nine deterministic minimal-risk scenarios; animated top view with chosen and rejected candidate paths, KPI tiles, Nominal/Degraded/MRM/MRC state timeline, candidate table with rejection reasons, v(t)/a(t)/y(t)/a_y(t) charts, CSV/JSON download and a background section (terms, invariant, standards, methods, validation, limits, sources) in English and German |
| **Trajectory editor** | draw a path through draggable waypoints with corner radii, limit the speed by lateral acceleration, add a friction map, then drive it in the simulation |
| **Trajectory inspector** | one planning cycle in seven steps, each with formula, values, source and chart |
| **Workbench** | run the complete automated-driving stack on one of 14 scenarios; choose the component and parameters of every layer; animated top view with candidates and selected trajectory of each planning cycle; cost terms, signals, KPIs, mission criteria, events and runtime per node; live mode with pause and single step; conditions from ideal to realistic (double-track vehicle, actuator dynamics, sensor noise and latency, friction); parameter dialog per component; download a result and load it again |
| **Research** | compare components of a layer, sweep a parameter or run Monte Carlo, with a KPI table and chart |
| **Architecture** | signal-flow graph of the stack with validation and the documentation of each component; remove and add connections, the Workbench runs the rewired stack |
| **MATLAB** | analyze MATLAB functions and convert them to Python or C |
| **Knowledge** | search the knowledge graph (components, concepts, classes, equations) and 88 literature references |
| **Parking** | parallel, perpendicular or angled spots, forward or in reverse; front, rear-only or four-wheel steering; front, rear or all-wheel drive; animated maneuver with KPIs |
| **Neural models** | train an MLP surrogate of the vehicle dynamics or a network that proposes the planned trajectory (verified by the Werling planner); connect ONNX or HTTP models; compare every model with its teacher in closed loop; use it in simulations or in the stack |
| **Prediction, Vehicles, Settings** | object prediction, every vehicle parameter with unit and meaning, API address and key |

Every workflow runs with sensible defaults; advanced parameters sit behind *Expert settings*. The design system is
documented in [docs/design-system.md](docs/design-system.md), the redesign and its measurements in
[docs/ux/2026-11-08-redesign.md](docs/ux/2026-11-08-redesign.md).

---

## Quick start

**Everything in one container** (API, web app, model storage):

```bash
git clone https://github.com/alivsch-ai-code/MotionEngine.git && cd MotionEngine
docker compose up --build
```

Open http://localhost:8000 for the web app and http://localhost:8000/docs for the API reference.

**First steps in the web app:**

1. **Learn**: run lesson 1. It takes a minute and shows what the look-ahead distance of Pure Pursuit does.
2. **Controller lab**: compare controllers on the same path and move the slider through the control law.
3. **Workbench**: run a scenario with ideal conditions, then with realistic ones, and compare the tracking error.
4. **Fallback / Minimal risk**: run the reference preset (planner failure at 80 km/h), then raise the
   deceleration above 4.0 m/s² and watch the safety invariant flip to violated.

**As a Python package:**

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[gui,api]"                          # core only: pip install -e .
```

```python
from vdsim.simulation.scenario import Scenario
from vdsim.simulation.simulator import Simulator
from vdsim.reporting import evaluate

scenario = Scenario(
    name="Double Lane Change",
    vehicle="sports_car",
    model="double_track",
    maneuver="iso_double_lane_change",
    maneuver_params={"speed_kmh": 90},
    lateral_controller="mpc",
    vehicle_overrides={"systems.esp_enabled": True},
)
result = Simulator.from_scenario(scenario).run()

for kpi in evaluate(result):
    print(f"{kpi.label}: {kpi.formatted()} {kpi.unit} [{kpi.rating}]")
```

---

## Fallback / minimal-risk simulation

What happens when the driving task itself can no longer be performed — planner, localization or actuator
failure, the **DDT fallback** of SAE J3016? The vehicle must reach a **minimal risk condition (MRC)**, a stable
stopped state, preferably on the shoulder, via a **minimal risk maneuver (MRM)**. MotionEngine models that
decision as a small, deterministic simulation environment you can break on purpose:

- **Scenario backend** (`vdsim.simulation.fallback_scenarios`): nine presets (reference highway 80 km/h, blocked
  shoulder, deceleration above the limit, 130 km/h, object on the shoulder, planner failure, localization
  failure, sensor degradation, healthy system), fault injection via health flags, a world model with static
  objects and uncertainties, and validated parameter overrides. A run drives nominally until the trigger time,
  then plans the MRM from the ego state reached by then. Runs are pure functions of the scenario — same input,
  same `run_id`, same result — and export the sampled trajectory (`t, x, y, theta, v, a, kappa, ay, s, d, state`,
  ISO 8855, SI units) as CSV/JSON.
- **Decision layer** (`vdsim.planning.minimal_risk`): nominal, shoulder-stop, in-lane-stop and hard-stop
  candidates, hard filters (deceleration limit 4.0 m/s² by default — the UN Regulation No. 157 MRM target value,
  a parameter, not a compliance claim; shoulder free; lateral-acceleration limit; collision against world-model
  objects with the ego footprint inflated by the localization uncertainty; an MRC must be reached), a
  risk-dominated cost, and a safety monitor that reports the **fallback invariant** — a feasible MRM exists from
  this state — instead of emitting an unchecked trajectory when none does. Every candidate is delivered with
  feasibility, machine-readable rejection reasons, cost and its sampled path.
- **Web page** (`/app/fallback`, English/German): preset picker, speed (30–130 km/h) and deceleration
  (1.0–6.0 m/s²) sliders, trigger time, shoulder switch and fault switches re-run the scenario live. Animated
  top view (lane, shoulder, objects, chosen and rejected candidate paths), KPI tiles, state timeline
  (Nominal/Degraded/MRM/MRC), candidate table, charts, per-second samples and CSV/JSON download. Below it, a
  background section explains the terms (DDT fallback, MRM, MRC, emergency maneuver), the invariant, the
  sensor-to-trajectory pipeline, the standards landscape (SAE J3016, UN R157, ISO 26262/21448, ISO/PAS 8800,
  ISO/TS 5083, UL 4600, IEEE 2846, UNECE ADS draft), method comparison, validation and the simulation's limits,
  with sources.
- **REST API**: `GET /minimal-risk/scenarios` (preset catalog) and `POST /minimal-risk/scenarios/run` (preset or
  custom parameters; invalid values return 422). The older single-decision `POST /minimal-risk` is unchanged.

Reference case: planner failure at 80 km/h, free shoulder, 2.8 m/s² → shoulder stop, standstill 7.9 s after the
trigger, 88 m braking distance. Block the shoulder and the same physics stops in the live lane; demand more than
the deceleration limit and no candidate is feasible — the invariant is violated and the run ends at the trigger
instead of inventing a maneuver.

**Run it** (backend and frontend in two terminals, from the repository root):

```bash
pip install -e ".[api]"
motion-engine-api --port 8000        # REST API on http://127.0.0.1:8000
cd web && npm ci && npm run dev      # web app on http://localhost:5173/app/fallback
```

With the built web app (`docker compose up`, or `MOTIONENGINE_WEB_DIR=web/dist motion-engine-api --port 8000`)
the page is at http://localhost:8000/app/fallback. Without a reachable API the page shows a start hint instead
of substitute data. The same runs work headless:
`python examples/planning/minimal_risk_scenarios.py --preset object_on_shoulder --csv out.csv`.
Method, model, terms, standards, limits and sources: [docs/planning/minimal_risk.md](docs/planning/minimal_risk.md).

## Features

| Area | What you get |
|---|---|
| **Parking** | Hybrid A* with Reeds-Shepp curves and multi-maneuver way out of tight spots, for front, rear-only and four-wheel steering; closed loop with traction limits per drive layout ([docs/planning/parking.md](docs/planning/parking.md)) |
| **Trajectory planning** | Werling planner in Frenet coordinates (quintic/quartic polynomials, jerk-optimal costs, lazy selection, time-consistent replanning, low-speed d(s) mode), circle-cover collision checking, behavior layer, object prediction; minimal risk maneuver layer for the DDT fallback (shoulder/in-lane stop candidates, hard filters, safety monitor) ([docs/planning/minimal_risk.md](docs/planning/minimal_risk.md)) |
| **Vehicle dynamics** | kinematic, linear and nonlinear bicycle, double track (12 states), multibody (24 states); linear, Pacejka MF and brush tires; ICE and electric powertrain, gearbox, brakes with EBD |
| **Control** | Stanley, Pure Pursuit, MPC, bi-level stabilization; ACC, AEB, lane keeping; ABS, TCS, ESP, torque vectoring, active suspension; actuator latency chains |
| **Automated driving** | full stack from scenario to actuators, 14 AD scenarios with missions and success criteria (overtaking, merging, cut-in, intersections, roundabout, evasion, parking) |
| **Analysis** | 22 ISO and ADAS test scenarios, automated KPI evaluation with ratings, PDF and Markdown reports, linear and quasi-static vehicle analysis, parameter sweeps |
| **Machine learning** | MLP surrogates trained against a physics teacher, ONNX and HTTP model backends, closed-loop validation, neural models usable as vehicle models; a learned trajectory planner that imitates the Werling planner and is verified by it ([method and results](docs/learning/trajectory_model.md)) |
| **Interfaces** | chat assistant (natural language → simulations and plans), web app (EN/DE) including the [fallback simulation](#fallback--minimal-risk-simulation), PySide6 desktop workbench with live top view and 3D view, REST API, Python library, command line |

---

## Performance

Measured with `benchmarks/run_benchmarks.py` on a 4-vCPU Xeon @ 2.1 GHz, single thread. Full tables in
[benchmarks/README.md](benchmarks/README.md).

| Measurement | Result |
|---|---:|
| Werling planning cycle, 18 000 candidates, free road (median) | **7.2 ms** |
| Werling planning cycle, 27 000 candidates, 10 obstacles (median) | 11.0 ms |
| Kinematic bicycle / double track / 24-state multibody | **13.8× / 3.2× / 2.4× real time** |
| REST: `POST /plan` (1 cycle) / `POST /predict` (50 objects) | 52 ms / 10 ms |
| Web app: first contentful paint of an app page | 124–144 ms |
| Peak memory of a 60 s simulation | 17 MiB |

The planner scales almost linearly: 8 400 → 68 400 candidates takes 6.5 → 10.9 ms, because the lazy selection only
checks the cheapest candidates.

---

## Where MotionEngine fits

| Project | Focus | How MotionEngine relates |
|---|---|---|
| Apollo, Autoware | production driving stacks (C++, ROS 2) | MotionEngine is a research and engineering tool: deeper vehicle dynamics, explainable planning, reproducible analysis in one Python package |
| CommonRoad | planning benchmarks and scenario format | similar audience; MotionEngine adds the closed loop with controllers, actuators and vehicle dynamics |
| CARLA | photorealistic simulation and sensors | complementary; MotionEngine can use CARLA for 3D visualization (`viz3d`) |
| highway-env | reinforcement learning environments | MotionEngine models the physics in far more detail; no RL interface yet |

The comparison is based on the public documentation of each project. Details are in the
[review report](docs/review/2026-11-08-full-review.md).

---

## Architecture

<div align="center">
<img src="docs/images/architecture_overview.svg" alt="MotionEngine Architecture" width="95%">
</div>

MotionEngine follows a layered architecture where dependencies point strictly downward. The simulation core accesses
all components through abstract interfaces (`vdsim.core.interfaces`) and a plugin registry. Adding a vehicle model,
tire model, controller or maneuver requires **no changes** to the core. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
for data flow, UML diagrams and the extension API.

The fallback simulation follows the same layering: `vdsim.planning.minimal_risk` is the decision layer (candidates,
hard filters, safety monitor), `vdsim.simulation.fallback_scenarios` packages it into deterministic scenario runs
(presets, fault injection, state timeline, metrics, export), `vdsim.service` exposes it as
`/minimal-risk/scenarios` and `/minimal-risk/scenarios/run`, and the web app renders it at `/app/fallback`
(`web/src/pages/Fallback.tsx`) without re-deriving the maneuver model client-side.

---

## Trajectory Planning

The planning module implements the Werling optimal trajectory generation approach in curvilinear (Frenet) coordinates.

<div align="center">
<img src="docs/images/frenet_coordinates.svg" alt="Frenet Coordinate System" width="85%">
</div>

<div align="center">
<img src="docs/images/planning_pipeline.svg" alt="Planning Pipeline" width="95%">
</div>

**Pipeline stages:**

| Stage | Method | Reference |
|---|---|---|
| Lateral sampling | Quintic polynomials in Frenet d-coordinate | Werling (2011), eq. 3.6–3.8 |
| Longitudinal sampling | Quartic/quintic polynomials for velocity/position | Werling (2011), eq. 3.9–3.12 |
| Combination | Frenet → Cartesian via reference line projection | Werling (2011), Appendix A |
| Constraint checking | Curvature, acceleration, jerk, steering, stability | Configurable bounds |
| Collision detection | Circle-covering method | Ziegler & Stiller (2010) |
| Cost evaluation | Weighted jerk + deviation + time + comfort + energy | Werling (2011), eq. 3.13 |
| Trajectory stitching | Smooth continuation from previous planning cycle | |

---

## Vehicle Dynamics

<div align="center">
<img src="docs/images/vehicle_dynamics.svg" alt="Vehicle Dynamics Models" width="85%">
</div>

Five fidelity levels, all validated against analytical solutions. The single-track model is also compared with
46 hours of measurements from four production cars ([method and results](docs/validation/measured_data.md)):

| Model | States | Capabilities |
|---|---|---|
| **Kinematic bicycle** | 4 | Ackermann geometry, rear-axle steering, path planning |
| **Linear bicycle** | 6 | State-space form, frequency response, stability analysis |
| **Nonlinear bicycle** | 6 | Tire model coupling, friction ellipse, load transfer |
| **Double-track** | 12 | Roll dynamics, wheel spin, per-wheel friction, ESP/ABS |
| **Multibody** | 24 | Heave/roll/pitch, unsprung masses, road excitation, ISO 2631 |

**Tire models:** Linear (with friction circle), Pacejka Magic Formula (load-dependent, combined slip, camber), Brush model (parabolic pressure, isotropic combined slip).

---

## Visual Examples

All figures come from real simulation runs. Regenerate them with `python scripts/generate_readme_figures.py`.

### Evasion around a parked car with oncoming traffic

The Werling planner optimizes lateral and longitudinal motion together: it slows down further and lets the oncoming car pass first. The sequential baseline fixes the speed profile before it plans laterally.

<img src="docs/images/results/evasion.png" alt="Evasion scenario with candidate trajectories and speed profiles" width="100%">

### Temporal consistency

Changing the replanning period does not change the Werling result (0.00 cm deviation). A naive Frenet planner with a relative time grid deviates by up to 6.5 cm.

<img src="docs/images/results/consistency.png" alt="Deviation between replanning periods for both planners" width="100%">

### Tracking controllers

Lateral error on a double lane change from 15 to 20 m/s, starting with a 0.3 m offset.

<img src="docs/images/results/controller_comparison.png" alt="Lateral error of five tracking controllers" width="100%">

### Side-wind gust at 30 m/s

Bi-level stabilization re-initializes the trajectory at the predicted vehicle state instead of steering back onto the old one.

<img src="docs/images/results/highway_gust.png" alt="Lateral position and tracking error during a side-wind gust" width="100%">

<details>
<summary><b>More examples: lane change, following, stopping, low-speed tracking</b></summary>

<br/>

**Lane change at 20 m/s**

<img src="docs/images/results/lane_change.png" alt="Lane change candidate set, lateral offset and lateral acceleration" width="100%">

**Following a braking lead vehicle**

<img src="docs/images/results/following.png" alt="Speed and gap while following a braking lead vehicle" width="100%">

**Stopping at a stop line**

<img src="docs/images/results/stopping.png" alt="Position and speed while stopping at a line" width="100%">

**Low-speed stop-and-go tracking, forward and reverse**

<img src="docs/images/results/slow_tracking.png" alt="Driven paths of three low-speed stabilization variants" width="100%">

</details>

---

## Usage

### Web app and REST API

```bash
cd web && npm ci && npm run build && cd ..
MOTIONENGINE_WEB_DIR=web/dist motion-engine-api --port 8000   # web app on http://localhost:8000/
```

For web development, run `npm run dev` in `web/` (Vite on port 5173, proxies the API on port 8000).

```bash
curl -s -X POST localhost:8000/simulate -H "Content-Type: application/json" \
     -d '{"model": "bicycle_nonlinear", "maneuver": "iso_double_lane_change", "signals": ["t", "ay"]}'
```

Endpoints: `/health`, `/metrics` (Prometheus), `/vehicle`, `/vehicle/{preset}`, `/trajectory`, `/simulate`, `/plan`,
`/plan/explain`, `/park`, `/predict`, `/minimal-risk` (single MRM decision), `/minimal-risk/scenarios` and
`/minimal-risk/scenarios/run` (fallback simulation), `/control` (controller lab), `/workbench` (catalog, runs, live
sessions, import, experiments), `/trajectory/waypoints`, `/simulate/report`, `/matlab`, `/knowledge`, `/models`
(train, jobs, connect, evaluate), `/chat` (assistant, server-sent events).

| Variable | Effect |
|---|---|
| `MOTIONENGINE_API_KEY` | require the header `X-API-Key` |
| `MOTIONENGINE_MAX_CONCURRENCY`, `MOTIONENGINE_MAX_SIM_TIME`, `MOTIONENGINE_MAX_WALL_TIME` | bound the load |
| `MOTIONENGINE_WEB_DIR` | serve the built web app |
| `MOTIONENGINE_MODEL_DIR` | where neural models are stored |
| `MOTIONENGINE_CHAT_RATE` | chat messages per minute and client address (default 20) |
| `MOTIONENGINE_ALLOWED_MODEL_HOSTS` | hosts that HTTP models may use |
| `MOTIONENGINE_CONFIG_DIR` | location of `configs/` for a wheel install outside the source tree |
| `ANTHROPIC_API_KEY` | enables the assistant (`pip install -e ".[chat]"`); `MOTIONENGINE_CHAT_MODEL` and `MOTIONENGINE_CHAT_EFFORT` choose the model and effort |

Connecting ONNX models needs `pip install -e ".[api,ml]"`. A devcontainer (`.devcontainer/`) installs `.[dev,api]` for
VS Code and Codespaces.

### Desktop GUI

```bash
python run_gui.py
```

### Command line

```bash
python run_scenario.py --list                           # List all scenarios
python run_scenario.py iso_doppelspurwechsel_80 --plot   # ISO double lane change
python run_scenario.py kreisfahrt_r40 --report report.pdf --summary report.md
python run_scenario.py --all                             # Run all 22 scenarios
```

### Tests

```bash
pytest                           # All tests
pytest -m "not slow"             # All tests except tests marked slow
cd web && npm test               # Web app: i18n checks
```

---

## Extending MotionEngine

All exchangeable components use a plugin registry. No core changes needed:

<details>
<summary><b>Add a custom tire model</b></summary>

```python
import numpy as np
from vdsim.core.interfaces import TireModel
from vdsim.core.registry import register

@register("tire_model", "tanh")
class TanhTire(TireModel):
    def __init__(self, cornering_stiffness, longitudinal_stiffness, nominal_load, **_):
        self.ca, self.ck, self.fz0 = cornering_stiffness, longitudinal_stiffness, nominal_load

    def forces(self, alpha, kappa, fz, mu=1.0, camber=0.0):
        limit = mu * np.maximum(fz, 0.0)
        fy = limit * np.tanh(self.ca * fz / self.fz0 * alpha / np.maximum(limit, 1e-9))
        fx = limit * np.tanh(self.ck * fz / self.fz0 * kappa / np.maximum(limit, 1e-9))
        return fx, fy, np.zeros_like(fy)
```

Then set `tires.model = "tanh"` in the vehicle config — all vehicle models pick it up automatically.
</details>

<details>
<summary><b>Add a custom maneuver</b></summary>

```python
from vdsim.trajectory.trajectory_generator import PathBuilder, maneuver, KMH

@maneuver("highway_exit", "Highway Exit", "Road", "Lane change with tightening curve",
          speed_kmh=("Speed", "km/h"))
def highway_exit(speed_kmh=100.0):
    b = PathBuilder().straight(200).offset(150, 3.75).straight(100)
    b.turn(250, 45, transition=60).clothoid(80, 1/80.0).arc(80, 60)
    return b.build(v_default=speed_kmh * KMH)
```

The maneuver appears automatically with its parameter form in the desktop GUI, in the web app and under `GET /trajectory/maneuvers`.
</details>

<details>
<summary><b>Add a custom controller</b></summary>

```python
from vdsim.core.interfaces import LateralController
from vdsim.core.registry import register

@register("lateral_controller", "my_controller")
class MyController(LateralController):
    def steer(self, t, state, reference):
        # Your control law here
        return steering_angle
```
</details>

See [examples/custom_nodes/](examples/custom_nodes/) for complete examples in Python, C++, and Rust.

---

## Pre-Built Scenarios

22 ready-to-run vehicle dynamics scenarios (`configs/scenarios/`, run with `run_scenario.py`) covering standard test maneuvers and real-world situations:

| Category | Scenarios |
|---|---|
| **ISO Standards** | Double lane change (3888-1), obstacle avoidance (3888-2), steady-state circular (4138), step steer & frequency response (7401), sine with dwell (FMVSS 126), braking in curve (7975) |
| **Dynamic Maneuvers** | Slalom, figure-eight, emergency evasion, full braking (ABS), split-mu braking, 0–100 km/h EV |
| **ADAS Functions** | Highway with ACC, highway with lane keeping, emergency braking (AEB), lane change with latency chain |
| **Complex Scenarios** | City driving, race track with optimal speed profile, comfort road class C, customer test cycle |

Vehicle presets: mid-size sedan (ICE/RWD), electric sedan (AWD), sports car, SUV.

14 automated driving scenarios (`configs/ad_scenarios/`, full planning and control stack in the desktop GUI's AD workbench)
with mission and success criteria: highway overtaking and exit, merging next to a truck, cut-in, cut-out at a traffic jam,
rural overtaking, urban driving, intersections with traffic lights and right of way, roundabout, emergency evasion,
traffic density, the highway experiment from Werling (2011) and reverse parallel parking.

---

## Project Structure

```
MotionEngine/
├── vdsim/                      Core library
│   ├── core/                   Interfaces, registry, parameters, ISO 8855 conventions
│   ├── vehicle_models/         Bicycle (kin/lin/NL), double-track, multibody
│   ├── tire_models/            Linear, Pacejka MF, brush
│   ├── powertrain/             ICE, electric motor, gearbox, brakes (EBD)
│   ├── actuators/              Latency chain, steering actuator, characteristic
│   ├── controllers/            Stanley, Pure Pursuit, MPC, ACC, AEB, ESP, ABS, ...
│   ├── planning/               Werling planner, cost, constraints, collision, minimal-risk (MRM) layer
│   ├── stabilization/          Tracking controllers, vehicle layers
│   ├── trajectory/             Trajectory model, generators, loaders, OpenDRIVE
│   ├── simulation/             Solver (RK4/Heun/Euler), simulator, scenarios, fallback scenario runs
│   ├── analysis/               Linear & quasi-static vehicle analysis
│   ├── reporting/              KPIs, PDF/Markdown reports
│   ├── ad/, world/             Automated driving stack, AD scenarios and missions
│   ├── prediction/             Object prediction
│   ├── service/                REST API (FastAPI), trajectory derivation (/plan/explain)
│   ├── learning/               Neural vehicle models and the learned trajectory planner (MLP, ONNX/HTTP backends)
│   ├── validation/             Single-track model against measured drives of production cars
│   ├── visualization/          Plots, animation, dashboard widgets
│   └── gui/                    PySide6 desktop application
├── web/                        Web app (React, TypeScript, Vite; locales en/de)
├── configs/                    Vehicle presets, scenario library, trajectories
├── tests/                      pytest suite (80 test files)
├── lane_change/                Original lane-change latency study (ships with the package; run_lane_change.py)
├── examples/                   Planning, stabilization, custom nodes
├── docs/                       Architecture, references, design system, brand assets, reviews
├── benchmarks/                 Performance benchmarks
├── scripts/                    Build and utility scripts
└── .github/                    CI/CD, issue templates, PR template
```

---

## Conventions

| Convention | Standard |
|---|---|
| **Coordinate system** | ISO 8855 — x forward, y left, z up |
| **Units** | SI internally; degrees/km/h only at GUI and report boundaries |
| **Wheel order** | FL, FR, RL, RR in all arrays |
| **Steer sign** | Positive = left |
| **Slip angle** | Positive α → positive lateral force |
| **Longitudinal slip** | κ = (ωR − v)/\|v\|, positive when driving |

---

## Requirements

| Component | Packages |
|---|---|
| **Core** | Python 3.10+, NumPy, SciPy, Matplotlib, PyYAML |
| **GUI** (optional, `[gui]`) | PySide6, pyqtgraph, PyOpenGL |
| **REST API** (optional, `[api]`) | FastAPI, uvicorn, httpx |
| **ONNX models** (optional, `[ml]`) | onnxruntime |
| **Assistant** (optional, `[chat]`) | anthropic; needs an Anthropic API key |
| **Web app** (build only) | Node.js 22, npm; the Docker image contains the built app |
| **Development** | pytest, ruff, mypy, pre-commit |

---

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the full development plan.

**Next milestones:**
- Friction-aware planning: lateral acceleration limit and curve speed from the friction of the road
- A lesson on the learned planner; an inspector for longitudinal control
- Pacejka MF 6.2 with TIR file import
- Tire relaxation length (transient behavior)
- OpenSCENARIO import
- Sensor models (camera/radar)
- English localization of the desktop GUI and CLI (the web app is already English/German)
- FMI/FMU co-simulation

---

## References

The vehicle dynamics models and trajectory planning algorithms are based on established research:

| Topic | Reference |
|---|---|
| **Trajectory Planning** | Werling, M. (2011). *Optimal trajectory generation for dynamic street scenarios in a Frenet frame.* KIT Scientific Publishing. [DOI: 10.5445/KSP/1000021738](https://doi.org/10.5445/KSP/1000021738) |
| **Vehicle Dynamics** | Rajamani, R. (2012). *Vehicle Dynamics and Control.* 2nd ed., Springer. [DOI: 10.1007/978-1-4614-1433-9](https://doi.org/10.1007/978-1-4614-1433-9) |
| **Tire Modeling** | Pacejka, H.B. (2012). *Tire and Vehicle Dynamics.* 3rd ed., Butterworth-Heinemann. [DOI: 10.1016/C2010-0-68548-8](https://doi.org/10.1016/C2010-0-68548-8) |
| **Collision Checking** | Ziegler, J. & Stiller, C. (2010). *Fast collision checking for intelligent vehicle motion planning.* IEEE IV 2010. |

See [docs/references/](docs/references/) for the complete reference collection organized by module.

---

## Governance

MotionEngine is reviewed by specialized agents for architecture, planning, dynamics, mathematics, physics, performance, testing, documentation, research, repository health and releases. [AGENTS.md](AGENTS.md) explains the review flow, and works with Claude Code, GitHub Copilot, Cursor, Cline and Roo Code.

---

## Citation

If MotionEngine helps your research, please cite it:

```bibtex
@software{motionengine,
  author = {Schmidt, Aljoscha Vivien},
  title  = {MotionEngine: Motion Planning and Vehicle Dynamics Simulation},
  year   = {2026},
  url    = {https://github.com/alivsch-ai-code/MotionEngine}
}
```

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines. The plugin architecture makes it straightforward to add new components without modifying the core.

## License

[MIT License](LICENSE) — Copyright (c) 2026 Aljoscha Vivien Schmidt
