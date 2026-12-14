// Top view of a minimal-risk run: lane, shoulder, world-model objects, the chosen trajectory and
// the remaining candidates. Candidate paths are drawn as delivered by the backend
// (candidates[].path, world frame); the client does not re-derive the maneuver model. The lateral
// axis is stretched relative to the longitudinal one so the lane change stays visible; the vehicle
// outline is schematic.
import { memo, useMemo } from "react";
import { useTranslation } from "react-i18next";

import type { MinimalRiskRun } from "../lib/api";
import { fmt } from "../lib/format";

export interface FallbackSample { x: number; y: number; v: number; state: string }

export function sampleFallback(run: MinimalRiskRun, time: number): FallbackSample {
  const tr = run.trajectory;
  const n = tr.t.length;
  if (!n) return { x: 0, y: 0, v: 0, state: "nominal" };
  let lo = 0, hi = n - 1;
  if (time <= tr.t[0]) hi = 0;
  else if (time >= tr.t[hi]) lo = hi;
  else while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (tr.t[mid] <= time) lo = mid; else hi = mid; }
  const w = hi === lo ? 0 : (time - tr.t[lo]) / Math.max(tr.t[hi] - tr.t[lo], 1e-9);
  const f = (a: number[]) => a[lo] + w * (a[hi] - a[lo]);
  return { x: f(tr.x), y: f(tr.y), v: f(tr.v), state: tr.state[w < 0.5 ? lo : hi] };
}

const W = 1000, H = 340;

function FallbackViewImpl({ run, time }: { run: MinimalRiskRun; time: number }) {
  const { t, i18n } = useTranslation(["fallback", "common"]);
  const lang = i18n.language;
  const tr = run.trajectory;
  const lane = run.world_model.lane_width_m;
  const side = run.world_model.shoulder_side || -1;
  const shoulderY = side * lane;
  const geo = useMemo(() => {
    const xs = [...tr.x, ...run.world_model.objects.map((o) => o.x + o.length / 2), run.world_model.ego.x];
    const x0 = Math.min(0, ...xs) - 6;
    const x1 = Math.max(...xs) + 8;
    const yTop = Math.max(lane * 1.6, shoulderY + lane);
    const yBot = Math.min(-lane * 1.6, shoulderY - lane);
    return { x0, x1, yTop, yBot };
  }, [run, tr.x, lane, shoulderY]);
  const px = (x: number) => ((x - geo.x0) / (geo.x1 - geo.x0)) * W;
  const py = (y: number) => ((geo.yTop - y) / (geo.yTop - geo.yBot)) * H;
  const lanePx = Math.abs(py(lane / 2) - py(-lane / 2));
  const line = (pts: [number, number][]) => pts.map(([x, y]) => `${px(x).toFixed(1)},${py(y).toFixed(1)}`).join(" ");
  const ego = sampleFallback(run, time);
  const driven = tr.t.filter((tt) => tt <= time).length;
  const vehH = Math.min(lanePx * 0.42, 42);
  const vehW = Math.max(vehH * 2.1, (4.5 / (geo.x1 - geo.x0)) * W);
  const ticks: number[] = [];
  for (let x = Math.ceil(geo.x0 / 20) * 20; x <= geo.x1; x += 20) ticks.push(x);
  const stateColor: Record<string, string> = {
    nominal: "var(--me-primary)", degraded: "var(--me-warning)", mrm: "var(--me-danger)", mrc: "var(--me-success)",
  };
  return (
    <svg className="fallback-view" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("view.title")}>
      {/* road surface: adjacent lane hint, driving lane, shoulder */}
      <rect x={0} y={py(geo.yTop)} width={W} height={py(geo.yBot) - py(geo.yTop)} fill="var(--me-surface-2)" />
      <rect x={0} y={py(Math.max(lane / 2, shoulderY + lane / 2))} width={W}
        height={Math.abs(py(shoulderY - lane / 2) - py(lane / 2))} fill="var(--me-surface-3)" opacity={0.55} />
      {!run.world_model.shoulder_free ? (
        <rect x={0} y={py(shoulderY + lane / 2)} width={W} height={lanePx} fill="var(--me-danger)" opacity={0.14} />
      ) : null}
      {/* lane markings */}
      {[lane / 2, -lane / 2, shoulderY - side * lane / 2].map((y, i) => (
        <line key={i} x1={0} x2={W} y1={py(y)} y2={py(y)} stroke="var(--me-text-subtle)" strokeWidth={i === 2 ? 2.5 : 1.5}
          strokeDasharray={i === 0 ? "14 12" : undefined} opacity={0.8} />
      ))}
      <line x1={0} x2={W} y1={py(0)} y2={py(0)} stroke="var(--me-text-subtle)" strokeWidth={1} strokeDasharray="3 9" opacity={0.6} />
      <text x={10} y={py(0) - lanePx / 2 + 16} className="fallback-view__label">{t("view.lane")}</text>
      <text x={10} y={py(shoulderY) + 4} className="fallback-view__label">
        {run.world_model.shoulder_free ? t("view.shoulder") : t("view.shoulderBlocked")}
      </text>
      {ticks.map((x) => (
        <g key={x}>
          <line x1={px(x)} x2={px(x)} y1={H - 18} y2={H - 12} stroke="var(--me-text-subtle)" />
          <text x={px(x)} y={H - 3} textAnchor="middle" className="fallback-view__tick">{fmt(x, lang, 0)} m</text>
        </g>
      ))}
      {run.trigger_active ? (
        <g>
          <line x1={px(run.world_model.ego.x)} x2={px(run.world_model.ego.x)} y1={8} y2={H - 22}
            stroke="var(--me-danger)" strokeWidth={1.5} strokeDasharray="5 5" opacity={0.75} />
          <text x={px(run.world_model.ego.x) + 5} y={20} className="fallback-view__label" fill="var(--me-danger)">
            {t("view.triggerPoint")}
          </text>
        </g>
      ) : null}
      {/* other candidates first, chosen trajectory on top */}
      {run.candidates.filter((c) => c.kind !== run.chosen).map((c) => (
        <polyline key={c.kind} points={line(c.path.x.map((x, i) => [x, c.path.y[i]] as [number, number]))} fill="none"
          stroke={c.feasible ? "var(--me-chart-6)" : "var(--me-text-subtle)"} strokeWidth={2}
          strokeDasharray={c.feasible ? "2 5" : "7 6"} opacity={c.feasible ? 0.75 : 0.55} strokeLinecap="round">
          <title>{`${t(`candidates.kind.${c.kind}`, { defaultValue: c.name })} — ${c.feasible ? t("view.feasiblePath") : t("view.rejectedPath")}`}</title>
        </polyline>
      ))}
      {run.chosen ? (
        <>
          <polyline points={line(tr.x.map((x, i) => [x, tr.y[i]] as [number, number]))} fill="none"
            stroke="var(--me-primary)" strokeWidth={2} opacity={0.3} strokeLinecap="round" />
          <polyline points={line(tr.x.slice(0, Math.max(driven, 1)).map((x, i) => [x, tr.y[i]] as [number, number]))} fill="none"
            stroke="var(--me-primary)" strokeWidth={3.5} strokeLinecap="round">
            <title>{t("view.chosenPath")}</title>
          </polyline>
        </>
      ) : null}
      {run.world_model.objects.map((o) => {
        const oh = Math.min((o.width / lane) * lanePx, lanePx * 0.7);
        const ow = Math.max((o.length / (geo.x1 - geo.x0)) * W, oh * 1.8);
        return (
          <g key={o.id}>
            <rect x={px(o.x) - ow / 2} y={py(o.y) - oh / 2} width={ow} height={oh} rx={5}
              fill="var(--me-warning)" opacity={0.9} />
            <text x={px(o.x)} y={py(o.y) - oh / 2 - 6} textAnchor="middle" className="fallback-view__label">
              {t("view.object")}
            </text>
          </g>
        );
      })}
      {/* ego vehicle, colored by system state */}
      <g transform={`translate(${px(ego.x)} ${py(ego.y)})`}>
        <rect x={-vehW / 2} y={-vehH / 2} width={vehW} height={vehH} rx={Math.min(8, vehH / 4)}
          fill={stateColor[ego.state] ?? "var(--me-primary)"} />
        <rect x={vehW * 0.08} y={-vehH * 0.36} width={vehW * 0.2} height={vehH * 0.72} rx={3}
          fill="var(--me-surface)" opacity={0.8} />
        <polygon points={`${vehW / 2 + 7},0 ${vehW / 2 - 2},-6 ${vehW / 2 - 2},6`} fill={stateColor[ego.state] ?? "var(--me-primary)"} />
      </g>
    </svg>
  );
}

export const FallbackView = memo(FallbackViewImpl);
