"""Minimal risk maneuver (fallback path) after a DDT-fallback trigger.

Highway at 80 km/h, the planner fails: the safety monitor evaluates nominal driving,
a shoulder stop, an in-lane stop and a too-hard shoulder stop against hard filters
(deceleration <= 4.0 m/s^2 target value of UN Regulation No. 157, shoulder free, a
minimal risk condition must be reached, lateral acceleration limit) and a cost
function, then executes the cheapest feasible fallback.

Speed and deceleration are parameters, as in the interactive simulation:
    python examples/planning/minimal_risk.py --speed-kmh 130 --deceleration 1.5
    python examples/planning/minimal_risk.py --shoulder-blocked
Bild: examples/planning/output/minimal_risk.png
"""

import argparse

import common  # noqa: F401
import matplotlib.pyplot as plt
import numpy as np
from common import save

from vdsim.planning.minimal_risk import (
    HealthStatus,
    MinimalRiskParams,
    MinimalRiskWorldModel,
    build_trajectory,
    plan_minimal_risk,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--speed-kmh", type=float, default=80.0)
    parser.add_argument("--deceleration", type=float, default=2.8, help="m/s^2, magnitude")
    parser.add_argument("--shoulder-blocked", action="store_true")
    args = parser.parse_args()

    world = MinimalRiskWorldModel(ego_speed_mps=args.speed_kmh / 3.6,
                                  shoulder_free=not args.shoulder_blocked,
                                  health=HealthStatus(planner_ok=False))
    params = MinimalRiskParams(deceleration=args.deceleration)
    decision = plan_minimal_risk(world, params)
    for e in decision.evaluations:
        print(f"{'ok      ' if e.feasible else 'REJECTED'} {e.candidate.name:48s} "
              f"cost={e.cost:5.2f}  {', '.join(e.reasons)}")
    if decision.chosen is None:
        print("No feasible fallback - adapt behavior earlier (slow down, more headway).")
        return 2
    chosen = decision.chosen
    print(f"Chosen: {chosen.candidate.name}; standstill after {chosen.stop_time:.1f} s, "
          f"braking distance {chosen.stop_distance:.0f} m, max. lateral acceleration "
          f"{chosen.max_lateral_acceleration:.2f} m/s^2")

    fig, axes = plt.subplots(2, 1, figsize=(10, 7))
    ax = axes[0]
    x_max = max(chosen.stop_distance, 50.0) * 1.05
    ax.axhspan(-1.8, 1.8, color="0.92")
    ax.axhspan(-5.4, -1.8, color="0.85")
    ax.text(2, 0, "lane")
    ax.text(2, -3.6, "shoulder")
    for e in decision.evaluations:
        traj = build_trajectory(e.candidate, world, params)
        style = "-" if e is chosen else "--"
        width = 2.4 if e is chosen else 1.2
        ax.plot(traj.x, traj.y, style, lw=width,
                label=f"{e.candidate.name} ({'chosen' if e is chosen else ', '.join(e.reasons) or 'feasible'})")
    ax.set(xlim=(0, x_max), ylim=(-6, 3), xlabel="x / m", ylabel="y / m",
           title=f"Minimal risk maneuver from {args.speed_kmh:.0f} km/h (top view, y left)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    traj = decision.trajectory
    axes[1].plot(traj.t, traj.v * 3.6, label="v / km/h")
    axes[1].plot(traj.t, np.abs(traj.d), label="|d| / m (lateral shift)")
    axes[1].set(xlabel="t / s", title="Chosen trajectory")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    save(fig, "minimal_risk.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
