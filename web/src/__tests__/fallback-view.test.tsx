// The top view draws candidate paths exactly as the backend delivers them
// (candidates[].path); it must not reconstruct the maneuver model client-side.
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import "../i18n";
import { FallbackView } from "../components/FallbackView";
import type { MinimalRiskRun } from "../lib/api";

function candidate(kind: string, feasible: boolean, points: [number, number][]) {
  return {
    name: kind, kind, feasible, reasons: feasible ? [] : ["no_mrc"], cost: 1,
    deceleration: 2.8, lateral_shift: kind === "in_lane_stop" ? 0 : -3.6,
    stop_time: 7.9, stop_distance: 88, max_lateral_acceleration: 0.58,
    path: { t: points.map((_, i) => 1 + i), x: points.map((p) => p[0]), y: points.map((p) => p[1]) },
  };
}

const run = {
  run_id: "test", trigger_active: true, trigger_reasons: ["planner_failed"], degraded: false,
  invariant_satisfied: true, chosen: "shoulder_stop",
  scenario: { lane_change_time: 6 },
  candidates: [
    candidate("nominal", false, [[22, 0], [60, 0], [110, 0], [170, 0]]),
    candidate("shoulder_stop", true, [[22, 0], [66, -1.8], [110, -3.6]]),
    candidate("in_lane_stop", true, [[22, 0], [50, 0], [80, 0], [100, 0], [110, 0]]),
  ],
  state_timeline: [{ state: "nominal", t_start: 0, t_end: 1 }, { state: "mrm", t_start: 1, t_end: 8.9 }],
  metrics: { duration_s: 8.9 },
  trajectory: {
    t: [0, 1, 8.9], x: [0, 22, 110], y: [0, 0, -3.6], theta: [0, 0, 0],
    v: [22.2, 22.2, 0], a: [0, -2.8, 0], kappa: [0, 0, 0], ay: [0, 0, 0],
    s: [0, 22, 110], d: [0, 0, -3.6], state: ["nominal", "mrm", "mrc"],
  },
  world_model: {
    ego: { x: 22, y: 0, psi: 0, speed_mps: 22.2, speed_kmh: 80, t: 1 },
    shoulder_free: true, shoulder_side: -1, lane_width_m: 3.6,
    health: { camera: true, lidar: true, radar: true, localization_ok: true, planner_ok: false, actuators_ok: true },
    objects: [], uncertainties: { ego_pos_sigma_m: 0, ego_speed_sigma_mps: 0 },
  },
} as unknown as MinimalRiskRun;

describe("FallbackView candidate paths", () => {
  it("draws one polyline per non-chosen candidate with the backend path's point count", () => {
    const { container } = render(<FallbackView run={run} time={1} />);
    const polylines = [...container.querySelectorAll("polyline")];
    const pointCounts = polylines.map((p) => (p.getAttribute("points") ?? "").split(" ").length);
    // nominal (4 backend points) and in-lane stop (5), then the chosen trajectory (3, twice: full + driven)
    expect(pointCounts).toEqual([4, 5, 3, 2]);
  });

  it("maps the backend path endpoints into the view (shoulder side is down)", () => {
    const { container } = render(<FallbackView run={run} time={1} />);
    const inLane = [...container.querySelectorAll("polyline")][1];
    const pts = (inLane.getAttribute("points") ?? "").split(" ").map((p) => p.split(",").map(Number));
    // x grows to the right, the in-lane path stays at constant y
    expect(pts[pts.length - 1][0]).toBeGreaterThan(pts[0][0]);
    expect(new Set(pts.map((p) => p[1])).size).toBe(1);
  });
});
