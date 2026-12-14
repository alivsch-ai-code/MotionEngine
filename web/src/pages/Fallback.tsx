// Fallback / minimal risk: fault injection against the deterministic scenario backend
// (GET /minimal-risk/scenarios, POST /minimal-risk/scenarios/run). Every control change re-runs
// the scenario (debounced, abortable); the top view, KPIs, candidate table, charts and exports
// all read from that one result. Without the API the page says so and shows no substitute data;
// the background section below stays readable either way.
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { EmptyState, Skeleton } from "../components/EmptyState";
import { ErrorAlert } from "../components/ErrorAlert";
import { FallbackExplain } from "../components/FallbackExplain";
import { FallbackView, sampleFallback } from "../components/FallbackView";
import { Icon } from "../components/Icon";
import { KpiTile } from "../components/KpiTile";
import { PageHeader } from "../components/PageHeader";
import { ApiError, type FaultFlags, type MinimalRiskPreset, type MinimalRiskRun } from "../lib/api";
import { fmt } from "../lib/format";
import { useClient, useQuery } from "../lib/hooks";
import { downloadBlob } from "../lib/stack";

const Chart = lazy(() => import("../components/Chart").then((m) => ({ default: m.Chart })));

interface Form {
  preset: string; speed: number; deceleration: number; triggerTime: number; shoulderFree: boolean;
  faults: FaultFlags; egoPosSigma: number; laneChangeTime: number; maxLateral: number;
}

const formOf = (p: MinimalRiskPreset): Form => ({
  preset: p.id, speed: p.speed_kmh, deceleration: p.deceleration, triggerTime: p.trigger_time_s,
  shoulderFree: p.shoulder_free, faults: { ...p.faults }, egoPosSigma: p.ego_pos_sigma,
  laneChangeTime: p.lane_change_time, maxLateral: p.max_lateral_acceleration,
});

const FAULT_KEYS = [
  ["planner", "planner_ok"], ["localization", "localization_ok"], ["actuators", "actuators_ok"],
  ["camera", "camera"], ["lidar", "lidar"], ["radar", "radar"],
] as const;

export default function Fallback() {
  const { t, i18n } = useTranslation(["fallback", "common"]);
  const lang = i18n.language;
  const client = useClient();
  const presets = useQuery((s) => client.minimalRiskScenarios(s), [client]);
  const [form, setForm] = useState<Form | null>(null);
  const [result, setResult] = useState<MinimalRiskRun | null>(null);
  const [runError, setRunError] = useState<unknown>(null);
  const [running, setRunning] = useState(false);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(
    () => typeof window === "undefined" || !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
  const [rate, setRate] = useState(1);
  const seq = useRef(0);

  // initial form from the reference preset once the catalog arrives
  useEffect(() => {
    if (!form && presets.data?.length) {
      const p = presets.data.find((x) => x.id === "reference_highway_80") ?? presets.data[0];
      setForm(formOf(p));
    }
  }, [presets.data, form]);

  const preset = presets.data?.find((p) => p.id === form?.preset);
  const modified = !!(form && preset && JSON.stringify(form) !== JSON.stringify(formOf(preset)));

  // debounced live run on every control change; stale responses are dropped
  useEffect(() => {
    if (!form) return;
    const id = ++seq.current;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      setRunning(true);
      client.runMinimalRiskScenario({
        preset: form.preset, speed_kmh: form.speed, deceleration: form.deceleration,
        trigger_time_s: form.triggerTime, shoulder_free: form.shoulderFree, faults: form.faults,
        ego_pos_sigma: form.egoPosSigma, lane_change_time: form.laneChangeTime,
        max_lateral_acceleration: form.maxLateral,
      }, ctrl.signal).then(
        (r) => { if (seq.current === id) { setResult(r); setRunError(null); setRunning(false); } },
        (e) => { if (seq.current === id && (e as Error).name !== "AbortError") { setRunError(e); setRunning(false); } },
      );
    }, 250);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [form, client]);

  const duration = result?.metrics.duration_s ?? 0;
  useEffect(() => { if (time > duration) setTime(duration); }, [duration, time]);

  // playback clock
  useEffect(() => {
    if (!playing || !result) return;
    let raf = 0;
    let last = performance.now();
    const step = (now: number) => {
      const dt = ((now - last) / 1000) * rate;
      last = now;
      setTime((prev) => {
        const next = prev + dt;
        if (next >= duration) { setPlaying(false); return duration; }
        return next;
      });
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [playing, rate, duration, result]);

  const pickPreset = (id: string) => {
    const p = presets.data?.find((x) => x.id === id);
    if (!p) return;
    setForm(formOf(p));
    setTime(0);
    setPlaying(true);
  };
  const patch = (p: Partial<Form>) => setForm((f) => (f ? { ...f, ...p } : f));

  const offline = (presets.error instanceof ApiError && presets.error.key === "errors.network")
    || (runError instanceof ApiError && runError.key === "errors.network" && !result);

  return (
    <div className="stack stack--lg">
      <PageHeader title={t("title")} description={t("subtitle")} />
      {presets.loading && !presets.data ? <Skeleton height={420} /> : null}
      {offline ? (
        <div className="card"><div className="card__body stack">
          <EmptyState art="scenario" title={t("offline.title")} text={t("offline.text")} />
          <p className="mono subtle offline-cmd">{t("offline.startHint")}</p>
          <div className="row">
            <button type="button" className="btn btn--primary" onClick={() => presets.reload()}>
              <Icon name="play" />{t("offline.retry")}
            </button>
          </div>
        </div></div>
      ) : null}
      {!offline && presets.error ? <ErrorAlert error={presets.error} /> : null}
      {form && presets.data ? (
        <div className="split split--wide">
          <section className="card" aria-labelledby="fb-setup">
            <div className="card__header">
              <h2 id="fb-setup">{t("setup")}</h2>
              {running ? <span className="badge badge--info"><span className="spinner spinner--sm" />{t("running")}</span> : null}
            </div>
            <div className="card__body stack">
              <div className="field">
                <label className="field__label" htmlFor="fb-preset">
                  {t("preset")}{modified ? <span className="badge badge--warning">{t("modified")}</span> : null}
                </label>
                <select id="fb-preset" className="select" value={form.preset} onChange={(e) => pickPreset(e.target.value)}>
                  {presets.data.map((p) => (
                    <option key={p.id} value={p.id}>{lang.startsWith("de") ? p.title_de : p.title}</option>
                  ))}
                </select>
                {preset ? <span className="field__hint">{lang.startsWith("de") ? preset.description_de : preset.description}</span> : null}
                <span className="field__hint">{t("presetHint")}</span>
              </div>
              <Slider label={t("speed")} hint={t("speedHint")} value={form.speed} min={30} max={130} step={1}
                unit="km/h" lang={lang} onChange={(v) => patch({ speed: v })} />
              <Slider label={t("deceleration")} hint={t("decelerationHint")} value={form.deceleration} min={1} max={6} step={0.1}
                unit="m/s²" lang={lang} warn={form.deceleration > 4} onChange={(v) => patch({ deceleration: v })} />
              <Slider label={t("triggerTime")} hint={t("triggerHint")} value={form.triggerTime} min={0} max={5} step={0.5}
                unit="s" lang={lang} onChange={(v) => patch({ triggerTime: v })} />
              <Switch label={t("shoulderFree")} hint={t("shoulderHint")} checked={form.shoulderFree}
                onChange={(v) => patch({ shoulderFree: v })} />
              <fieldset className="faults">
                <legend>{t("faults")}</legend>
                <p className="field__hint">{t("faultsHint")}</p>
                {FAULT_KEYS.map(([label, key]) => (
                  <Switch key={key} label={t(`fault.${label}`)} danger checked={!form.faults[key]}
                    onChange={(failed) => patch({ faults: { ...form.faults, [key]: !failed } })} />
                ))}
              </fieldset>
              <details className="expert">
                <summary><Icon name="settings" />{t("common:expertSettings")}</summary>
                <div className="stack">
                  <Slider label={t("egoPosSigma")} hint={t("egoPosSigmaHint")} value={form.egoPosSigma} min={0} max={2} step={0.1}
                    unit="m" lang={lang} onChange={(v) => patch({ egoPosSigma: v })} />
                  <Slider label={t("laneChangeTime")} hint={t("laneChangeTimeHint")} value={form.laneChangeTime} min={2} max={10} step={0.5}
                    unit="s" lang={lang} onChange={(v) => patch({ laneChangeTime: v })} />
                  <Slider label={t("maxLateral")} hint={t("maxLateralHint")} value={form.maxLateral} min={0.5} max={3} step={0.1}
                    unit="m/s²" lang={lang} onChange={(v) => patch({ maxLateral: v })} />
                </div>
              </details>
              {modified && preset ? (
                <button type="button" className="btn btn--ghost btn--sm" onClick={() => pickPreset(preset.id)}>
                  {t("resetPreset")}
                </button>
              ) : null}
            </div>
          </section>
          <div className="stack" aria-live="polite">
            {runError && result ? <ErrorAlert error={runError} /> : null}
            {running && !result ? <Skeleton height={420} /> : null}
            {result ? (
              <Results run={result} lang={lang} time={time} setTime={setTime} playing={playing}
                setPlaying={setPlaying} rate={rate} setRate={setRate} />
            ) : null}
          </div>
        </div>
      ) : null}
      <FallbackExplain />
    </div>
  );
}

function Slider({ label, hint, value, min, max, step, unit, lang, warn, onChange }:
  { label: string; hint: string; value: number; min: number; max: number; step: number; unit: string;
    lang: string; warn?: boolean; onChange: (v: number) => void }) {
  const id = useMemo(() => `fb-${label.replace(/\W+/g, "-")}`, [label]);
  return (
    <div className="field">
      <label className="field__label" htmlFor={id}>
        <span className="grow">{label}</span>
        <span className={`slider-value${warn ? " slider-value--warn" : ""}`}>{fmt(value, lang, 1)} {unit}</span>
      </label>
      <input id={id} type="range" className="slider" min={min} max={max} step={step} value={value}
        aria-valuetext={`${fmt(value, lang, 1)} ${unit}`}
        onChange={(e) => onChange(Number(e.target.value))} />
      <span className="field__hint">{hint}</span>
    </div>
  );
}

function Switch({ label, hint, checked, danger, onChange }:
  { label: string; hint?: string; checked: boolean; danger?: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="field">
      <label className="switch-row">
        <span className="grow">{label}</span>
        <input type="checkbox" className={`switch${danger ? " switch--danger" : ""}`} checked={checked}
          onChange={(e) => onChange(e.target.checked)} />
      </label>
      {hint ? <span className="field__hint">{hint}</span> : null}
    </div>
  );
}

function Results({ run, lang, time, setTime, playing, setPlaying, rate, setRate }:
  { run: MinimalRiskRun; lang: string; time: number; setTime: (v: number) => void; playing: boolean;
    setPlaying: (v: boolean) => void; rate: number; setRate: (v: number) => void }) {
  const { t } = useTranslation(["fallback", "common"]);
  const m = run.metrics;
  const sample = sampleFallback(run, time);
  const chosenName = run.chosen ? t(`candidates.kind.${run.chosen}`, { defaultValue: run.chosen }) : null;
  const downloadCsv = () => {
    const tr = run.trajectory;
    const cols = ["t", "x", "y", "theta", "v", "a", "kappa", "ay", "s", "d", "state"] as const;
    const rows = tr.t.map((_, i) => cols.map((c) => String(tr[c][i])).join(","));
    downloadBlob(new Blob([[cols.join(","), ...rows].join("\n")], { type: "text/csv" }),
      `minimal-risk-${run.scenario.id}-${run.run_id}.csv`);
  };
  const downloadJson = () => downloadBlob(
    new Blob([JSON.stringify(run, null, 2)], { type: "application/json" }),
    `minimal-risk-${run.scenario.id}-${run.run_id}.json`);
  const secondRows = run.trajectory.t
    .map((tt, i) => ({ tt, i }))
    .filter(({ tt }, k, arr) => k === 0 || Math.floor(tt) > Math.floor(arr[k - 1].tt) || k === arr.length - 1);
  return (
    <>
      <div className="row">
        <span className={`badge ${run.trigger_active ? "badge--danger" : "badge--success"}`}>
          {run.trigger_active ? t("status.trigger") : t("status.noTrigger")}
        </span>
        {run.trigger_reasons.map((r) => (
          <span key={r} className="badge badge--warning">{t(`triggerReason.${r}`, { defaultValue: r })}</span>
        ))}
        {run.degraded ? <span className="badge badge--warning">{t("status.degraded")}</span> : null}
        <span className={`badge ${run.invariant_satisfied ? "badge--success" : "badge--danger"}`}>
          {run.invariant_satisfied ? t("status.invariantOk") : t("status.invariantViolated")}
        </span>
        <span className="grow" />
        <span className="subtle mono">{t("runId", { id: run.run_id })}</span>
      </div>
      {chosenName
        ? <div className="alert alert--info"><Icon name="shield" /><div>{t("status.chosen", { name: chosenName })}</div></div>
        : <div className="alert alert--danger" role="alert"><Icon name="alert" /><div>{t("status.chosenNone")}</div></div>}
      <div className="grid grid--3">
        <KpiTile label={t("kpi.stopTime")} value={m.time_to_standstill_s} unit="s" lang={lang} />
        <KpiTile label={t("kpi.brakingDistance")} value={m.braking_distance_m} unit="m" lang={lang} />
        <KpiTile label={t("kpi.maxDecel")} value={m.max_deceleration_mps2} unit="m/s²" lang={lang}
          badge={m.max_deceleration_mps2 > 4 ? "fail" : ""} />
        <KpiTile label={t("kpi.maxLat")} value={m.max_lateral_acceleration_mps2} unit="m/s²" lang={lang} />
        <KpiTile label={t("kpi.invariant")} value={run.invariant_satisfied ? t("kpi.yes") : t("kpi.no")} lang={lang}
          badge={run.invariant_satisfied ? "" : "fail"} />
        <KpiTile label={t("kpi.chosen")} value={run.chosen ? t(`candidates.kindShort.${run.chosen}`, { defaultValue: run.chosen }) : null} lang={lang} />
      </div>
      <section className="card">
        <div className="card__header"><div><h2>{t("view.title")}</h2><p>{t("view.hint")}</p></div></div>
        <div className="card__body stack stack--sm">
          <FallbackView run={run} time={time} />
          <div className="player__controls">
            <button type="button" className="btn btn--secondary btn--sm"
              aria-label={playing ? t("player.pause") : t("player.play")}
              onClick={() => { if (!playing && time >= m.duration_s) setTime(0); setPlaying(!playing); }}>
              <Icon name={playing ? "pause" : "play"} />{playing ? t("player.pause") : t("player.play")}
            </button>
            <button type="button" className="btn btn--ghost btn--sm"
              onClick={() => { setTime(0); setPlaying(true); }}>{t("player.restart")}</button>
            <input type="range" className="player__scrub slider" min={0} max={m.duration_s} step={0.01} value={time}
              aria-label={t("player.time")} onChange={(e) => { setPlaying(false); setTime(Number(e.target.value)); }} />
            <div className="segmented" role="group" aria-label={t("player.speed")}>
              {[1, 2, 4].map((r) => (
                <button key={r} type="button" aria-pressed={rate === r} onClick={() => setRate(r)}>{r}×</button>
              ))}
            </div>
          </div>
          <div className="row readout">
            <span className={`badge state-badge state-badge--${sample.state}`}>
              {t("player.state")}: {t(`state.${sample.state}`, { defaultValue: sample.state })}
            </span>
            <span className="mono">{t("player.values", {
              t: fmt(time, lang, 1), v: fmt(sample.v * 3.6, lang, 0),
              x: fmt(sample.x, lang, 0), y: fmt(sample.y, lang, 1),
            })}</span>
          </div>
          <div>
            <div className="chart-title">{t("timeline.title")}</div>
            <div className="state-timeline" role="img" aria-label={t("timeline.hint")}>
              {run.state_timeline.map((seg, i) => {
                const width = Math.max(((seg.t_end - seg.t_start) / Math.max(m.duration_s, 1e-9)) * 100, seg.t_end > seg.t_start ? 1.5 : 0);
                return width > 0 ? (
                  <span key={i} className={`state-timeline__seg state-timeline__seg--${seg.state}`} style={{ width: `${width}%` }}
                    title={`${t(`state.${seg.state}`, { defaultValue: seg.state })}: ${fmt(seg.t_start, lang, 1)}–${fmt(seg.t_end, lang, 1)} s`}>
                    {width > 9 ? t(`state.${seg.state}`, { defaultValue: seg.state }) : null}
                  </span>
                ) : null;
              })}
              <span className="state-timeline__marker" style={{ left: `${(time / Math.max(m.duration_s, 1e-9)) * 100}%` }} />
            </div>
            <p className="field__hint">{t("timeline.hint")}</p>
          </div>
        </div>
      </section>
      <section className="card">
        <div className="card__header"><div><h2>{t("candidates.title")}</h2><p>{t("candidates.hint")}</p></div></div>
        <div className="card__body">
          <div className="table-wrap">
            <table className="table candidates-table">
              <thead>
                <tr>
                  <th scope="col">{t("candidates.name")}</th>
                  <th scope="col">{t("candidates.feasible")}</th>
                  <th scope="col" className="num">{t("candidates.cost")}</th>
                  <th scope="col" className="num">{t("candidates.stopTime")} [s]</th>
                  <th scope="col" className="num">{t("candidates.stopDistance")} [m]</th>
                  <th scope="col" className="num">{t("candidates.latAccel")} [m/s²]</th>
                  <th scope="col">{t("candidates.reasons")}</th>
                </tr>
              </thead>
              <tbody>
                {run.candidates.map((c) => (
                  <tr key={c.kind} className={c.kind === run.chosen ? "row-chosen" : undefined}>
                    <td>
                      {t(`candidates.kind.${c.kind}`, { defaultValue: c.name })}
                      <span className="subtle"> · −{fmt(c.deceleration, lang, 1)} m/s²</span>
                      {c.kind === run.chosen ? <span className="badge badge--info candidate-badge">{t("candidates.chosen")}</span> : null}
                    </td>
                    <td>
                      <span className={`badge ${c.feasible ? "badge--success" : "badge--danger"}`} aria-label={c.feasible ? t("candidates.yes") : t("candidates.no")}>
                        {c.feasible ? "✓" : "✗"}
                      </span>
                    </td>
                    <td className="num">{fmt(c.cost, lang, 2)}</td>
                    <td className="num">{c.kind !== "nominal" && c.stop_time !== null ? fmt(c.stop_time, lang, 1) : t("candidates.none")}</td>
                    <td className="num">{c.kind !== "nominal" && c.stop_distance !== null ? fmt(c.stop_distance, lang, 0) : t("candidates.none")}</td>
                    <td className="num">{fmt(c.max_lateral_acceleration, lang, 2)}</td>
                    <td>{c.reasons.length
                      ? c.reasons.map((r) => t(`candidates.reason.${r}`, { defaultValue: r })).join("; ")
                      : t("candidates.none")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
      <Suspense fallback={<Skeleton height={220} />}>
        <div className="grid grid--2">
          <ChartCard title={t("charts.speed")} yLabel="km/h" run={run}
            values={run.trajectory.v.map((v) => v * 3.6)} color={0} />
          <ChartCard title={t("charts.accel")} yLabel="m/s²" run={run} values={run.trajectory.a} color={2} />
          <ChartCard title={t("charts.lateral")} yLabel="m" run={run} values={run.trajectory.y} color={1} />
          <ChartCard title={t("charts.latAccel")} yLabel="m/s²" run={run} values={run.trajectory.ay} color={3} />
        </div>
      </Suspense>
      <section className="card">
        <div className="card__header">
          <div><h2>{t("samples.title")}</h2><p>{t("samples.hint")}</p></div>
          <div className="row">
            <button type="button" className="btn btn--secondary btn--sm" onClick={downloadCsv}>
              <Icon name="upload" />{t("samples.csv")}
            </button>
            <button type="button" className="btn btn--secondary btn--sm" onClick={downloadJson}>
              <Icon name="upload" />{t("samples.json")}
            </button>
          </div>
        </div>
        <div className="card__body">
          <div className="table-wrap samples-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col" className="num">{t("samples.t")}</th>
                  <th scope="col" className="num">{t("samples.x")}</th>
                  <th scope="col" className="num">{t("samples.y")}</th>
                  <th scope="col" className="num">{t("samples.v")}</th>
                  <th scope="col" className="num">{t("samples.a")}</th>
                  <th scope="col" className="num">{t("samples.ay")}</th>
                  <th scope="col">{t("samples.state")}</th>
                </tr>
              </thead>
              <tbody>
                {secondRows.map(({ i }) => {
                  const tr = run.trajectory;
                  return (
                    <tr key={i}>
                      <td className="num">{fmt(tr.t[i], lang, 1)}</td>
                      <td className="num">{fmt(tr.x[i], lang, 1)}</td>
                      <td className="num">{fmt(tr.y[i], lang, 2)}</td>
                      <td className="num">{fmt(tr.v[i] * 3.6, lang, 0)}</td>
                      <td className="num">{fmt(tr.a[i], lang, 1)}</td>
                      <td className="num">{fmt(tr.ay[i], lang, 2)}</td>
                      <td>{t(`state.${tr.state[i]}`, { defaultValue: tr.state[i] })}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </>
  );
}

function ChartCard({ title, yLabel, run, values, color }:
  { title: string; yLabel: string; run: MinimalRiskRun; values: number[]; color: number }) {
  const { t } = useTranslation(["fallback", "common"]);
  return (
    <div className="card">
      <div className="card__header"><h2>{title}</h2></div>
      <div className="card__body">
        <Chart x={run.trajectory.t} xLabel={t("charts.timeAxis")} yLabel={yLabel} height={190} ariaLabel={title}
          series={[{ label: title, values, color }]} />
      </div>
    </div>
  );
}
