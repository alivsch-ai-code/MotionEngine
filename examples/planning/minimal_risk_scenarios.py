"""Run the minimal-risk scenario presets and print decision, metrics and state timeline.

    python examples/planning/minimal_risk_scenarios.py
    python examples/planning/minimal_risk_scenarios.py --preset object_on_shoulder --csv out.csv
"""

import argparse

import common  # noqa: F401

from vdsim.simulation.fallback_scenarios import (
    get_scenario_preset,
    run_minimal_risk_scenario,
    scenario_presets,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", default=None,
                        help="preset id (default: run all presets)")
    parser.add_argument("--csv", default=None, help="write the trajectory CSV of the run")
    parser.add_argument("--json", default=None, help="write the full result JSON of the run")
    args = parser.parse_args()

    presets = [get_scenario_preset(args.preset)] if args.preset else list(scenario_presets())
    for preset in presets:
        result = run_minimal_risk_scenario(preset)
        metrics = result.metrics
        stop = (f"standstill after {metrics['time_to_standstill_s']:.1f} s, "
                f"braking distance {metrics['braking_distance_m']:.0f} m"
                if metrics["reaches_mrc"] else "no standstill (nominal or no feasible MRM)")
        print(f"{preset.id:26s} chosen={str(result.chosen):14s} "
              f"trigger={result.trigger_active!s:5s} invariant={result.invariant_satisfied!s:5s} "
              f"states={'->'.join(s['state'] for s in result.state_timeline):18s} {stop}")
        if args.csv:
            print(f"  CSV: {result.write_csv(args.csv)}")
        if args.json:
            print(f"  JSON: {result.write_json(args.json)}")


if __name__ == "__main__":
    main()
