import { useEffect, useId, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";

interface PolicyRow {
  id: string;
  label: string;
  group: "baseline" | "static_reserve" | "stochastic_saa" | "oracle";
  is_oracle: boolean;
  completed_days: number;
  completion_rate_pct: number;
  paired_days: number;
  paired_loss_usd: number | null;
  paired_spend_usd: number | null;
  paired_mean_risk: number | null;
  paired_median_ms: number | null;
  pareto_efficient: boolean;
  loss_diff_vs_wave_cp: { total_diff_usd: number; ci95_low_usd: number; ci95_high_usd: number };
  loss_diff_vs_static_p90: { total_diff_usd: number; ci95_low_usd: number; ci95_high_usd: number };
}

interface WaveCal {
  actual_mean: number;
  actual_var: number;
  actual_p90: number;
  actual_max: number;
  models: Record<
    string,
    {
      mean_crps: number;
      mean_nll: number;
      pinball_loss: Record<string, number>;
      empirical_coverage: Record<string, number>;
    }
  >;
}

interface StochasticSummary {
  scope: {
    interior_test_days: number;
    total_test_orders: number;
    common_paired_days: number;
    common_paired_orders: number;
    mc_scenarios: number;
    primary_seed: number;
    stability_seeds: number[];
  };
  assumptions_and_limitations: string[];
  demand_calibration: {
    train_interior_days: number;
    train_cutoff_boundary: string;
    test_interior_days: number;
    by_wave: Record<string, WaveCal>;
  };
  policies: PolicyRow[];
  pareto_frontier_ids: string[];
  seed_stability: {
    shortage_penalty_usd: number;
    n_scenarios: number;
    completed_days_min: number;
    completed_days_max: number;
    paired_loss_std_usd: number | null;
  }[];
}

interface DayWave {
  end: number;
  orders: number;
  status: string;
  budget_before: number;
  budget_after?: number;
  slots_before: Record<string, number>;
  slots_after?: Record<string, number>;
  mc_mean_future_sd?: number;
  mc_p90_future_sd?: number;
  expected_shortage?: number | null;
  shortage_prob?: number | null;
  reason?: string[];
}

interface DayPlan {
  complete: boolean;
  loss_cents: number | null;
  committed_cents: number;
  mean_risk: number | null;
  solver_ms: number;
  waves: DayWave[];
}

interface DayReplay {
  day: string;
  orders: number;
  stochastic_params: {
    shortage_penalty_usd: number;
    n_scenarios: number;
    seed: number;
  };
  demand_forecasts: Record<
    string,
    {
      forecast: { family: string; mean: number; var: number; pmf: number[]; quantiles: Record<string, number> };
      simulation: { mean_demand: number; p50: number; p90: number; p95: number; max_demand: number };
      actual_remaining_sd: number;
    }
  >;
  cp: DayPlan;
  protected: DayPlan;
  saa: DayPlan;
  oracle: DayPlan;
}

const money = (c?: number | null) => (c == null ? "—" : "$" + (c / 100).toFixed(2));
const pct = (p?: number | null) => (p == null ? "—" : (p * 100).toFixed(2) + "%");

export function StochasticPanel({ zh }: { zh: boolean }) {
  const dayId = useId();
  const budgetId = useId();
  const slotsId = useId();
  const lambdaId = useId();
  const scenariosId = useId();
  const seedId = useId();

  const [summary, setSummary] = useState<StochasticSummary | null>(null);
  const [summaryErr, setSummaryErr] = useState("");

  const [day, setDay] = useState("2018-01-28");
  const [budget, setBudget] = useState("250");
  const [slots, setSlots] = useState("8");
  const [penalty, setPenalty] = useState("600");
  const [scenarios, setScenarios] = useState("128");
  const [seed, setSeed] = useState("42");

  const [replay, setReplay] = useState<DayReplay | null>(null);
  const [busy, setBusy] = useState(false);
  const [replayErr, setReplayErr] = useState("");

  useEffect(() => {
    fetch("/api/stochastic/summary")
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) throw new Error(String(body.detail ?? res.statusText));
        setSummary(body);
      })
      .catch((e) => setSummaryErr(String(e)));
  }, []);

  async function runReplay() {
    setBusy(true);
    setReplayErr("");
    try {
      const qs = new URLSearchParams({
        budget,
        slots,
        shortage_penalty: penalty,
        scenarios,
        seed,
      });
      const res = await fetch(`/api/stochastic/${day}?${qs.toString()}`);
      const body = await res.json();
      if (!res.ok) throw new Error(String(body.detail ?? res.statusText));
      setReplay(body);
    } catch (e) {
      setReplayErr(String(e));
    } finally {
      setBusy(false);
    }
  }

  const scatterGroups = useMemo(() => {
    if (!summary) return { pareto: [], dominatedSaa: [], staticRes: [], baselines: [], oracle: [] };
    const pts = summary.policies
      .filter((p) => p.paired_loss_usd != null)
      .map((p) => ({
        ...p,
        x: p.completed_days,
        y: p.paired_loss_usd as number,
      }));
    return {
      pareto: pts.filter((p) => p.pareto_efficient && !p.is_oracle && p.id !== "saa_lambda_0"),
      dominatedSaa: pts.filter(
        (p) => p.group === "stochastic_saa" && !p.pareto_efficient && p.id !== "saa_lambda_0"
      ),
      staticRes: pts.filter((p) => p.group === "static_reserve"),
      baselines: pts.filter((p) => p.group === "baseline" && !p.pareto_efficient),
      oracle: pts.filter((p) => p.is_oracle),
    };
  }, [summary]);

  const pmfChartData = useMemo(() => {
    if (!replay) return [];
    const m7 = replay.demand_forecasts["7"]?.forecast.pmf ?? [];
    const m15 = replay.demand_forecasts["15"]?.forecast.pmf ?? [];
    const maxK = Math.min(14, Math.max(m7.length, m15.length));
    return Array.from({ length: maxK }, (_, k) => ({
      k,
      wave07: Number(((m7[k] ?? 0) * 100).toFixed(2)),
      wave15: Number(((m15[k] ?? 0) * 100).toFixed(2)),
    }));
  }, [replay]);

  const inputCls =
    "rounded-md border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-xs text-sky-200 focus:border-sky-400 focus:outline-none";

  return (
    <section
      className="space-y-5 rounded-2xl border border-emerald-900/70 bg-slate-900/90 p-5 text-sm text-slate-200"
      data-testid="stochastic"
    >
      <div>
        <h2 className="text-lg font-semibold text-white">
          {zh
            ? "概率需求预测、两阶段随机规划（SAA CP-SAT）与 Pareto 前沿"
            : "Probabilistic Demand, Two-Stage Stochastic CP-SAT (SAA) & Pareto Frontier"}
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-slate-300">
          {zh
            ? `具有缺舱补救成本的两阶段随机运力分配（Two-stage stochastic capacity allocation with shortage recourse）。基于训练期负二项/泊松分布与可复现蒙特卡洛场景，在每班次联合优化当班损失与后续 Same Day 缺舱罚金 λ（默认 Same Day 截单 14:00，故主动升级窗口主要在早班）。结果来自公开 DataCo ${summary?.scope.interior_test_days ?? "—"} 天测试集与示例费率，非 DSV 真实运营验证。`
            : `Two-stage stochastic capacity allocation with shortage recourse. Fits Negative Binomial / Poisson remaining-day Same Day PMFs strictly on training data and solves integer SAA CP-SAT trading off Stage-1 loss against Stage-2 shortage penalty λ (default Same Day cutoff is 14:00, so active Same Day upgrades occur primarily in wave 1). Evaluated on ${summary?.scope.interior_test_days ?? "—"} public DataCo test days with illustrative rates (not DSV field validation).`}
        </p>
      </div>

      {summaryErr && (
        <p role="alert" className="text-xs text-rose-300">
          {summaryErr}
        </p>
      )}

      {summary && (
        <div className="space-y-4">
          {/* Pareto Frontier + Key Metrics */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold text-slate-100">
                  {zh
                    ? `成本 vs 履约完成天数 Pareto 前沿（${summary.scope.common_paired_days} 个共同完成日）`
                    : `Cost vs Completion Reliability Pareto Frontier (${summary.scope.common_paired_days} Common Paired Days)`}
                </h3>
                <span className="font-mono text-[10px] text-emerald-300">
                  {zh ? "右下角更优（完成天数多且损失低）" : "Bottom-right is better (more days, lower loss)"}
                </span>
              </div>
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 10, right: 16, bottom: 28, left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                    <XAxis
                      type="number"
                      dataKey="x"
                      name="Completed Days"
                      domain={[128, 134]}
                      tick={{ fill: "#cbd5e1", fontSize: 11 }}
                      label={{
                        value: zh ? "完成天数 (/147)" : "Completed Days (/147)",
                        position: "insideBottom",
                        offset: -4,
                        fill: "#94a3b8",
                        fontSize: 10,
                      }}
                    />
                    <YAxis
                      type="number"
                      dataKey="y"
                      name="Paired Loss"
                      domain={["dataMin - 400", "dataMax + 400"]}
                      tick={{ fill: "#94a3b8", fontSize: 10 }}
                      tickFormatter={(v: number) => `$${(v / 1000).toFixed(1)}k`}
                    />
                    <ZAxis range={[65, 65]} />
                    <Tooltip
                      cursor={{ strokeDasharray: "3 3", stroke: "#94a3b8" }}
                      content={({ active, payload }) => {
                        if (!active || !payload?.length) return null;
                        const pt = payload[0]?.payload as PolicyRow | undefined;
                        if (!pt) return null;
                        return (
                          <div
                            data-testid="pareto-tooltip"
                            className="rounded-lg border border-slate-600 bg-slate-950/95 px-3 py-2 text-xs text-slate-100 shadow-xl"
                          >
                            <div className="mb-1 flex items-center gap-1.5 font-semibold text-sky-300">
                              <span>{pt.label}</span>
                              {pt.pareto_efficient && (
                                <span className="rounded bg-emerald-500/25 px-1 py-0.5 font-mono text-[9px] text-emerald-200">
                                  PARETO
                                </span>
                              )}
                            </div>
                            <div className="space-y-0.5 font-mono text-[11px] text-slate-100">
                              <div>
                                {zh ? "完成天数" : "Completed Days"}:{" "}
                                <strong className="text-white">
                                  {pt.completed_days} / {summary.scope.interior_test_days}
                                </strong>{" "}
                                ({pt.completion_rate_pct.toFixed(1)}%)
                              </div>
                              <div>
                                {zh ? "共同日损失" : "Paired Loss"}:{" "}
                                <strong className="text-emerald-300">
                                  ${pt.paired_loss_usd?.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                                </strong>
                              </div>
                              <div className="text-slate-300">
                                {zh ? "较 Wave CP" : "Δ vs Wave CP"}:{" "}
                                {pt.loss_diff_vs_wave_cp.total_diff_usd >= 0 ? "+" : ""}$
                                {pt.loss_diff_vs_wave_cp.total_diff_usd.toFixed(2)}
                              </div>
                            </div>
                          </div>
                        );
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 10, paddingTop: 14 }} />
                    <Scatter
                      name={zh ? "Pareto 最优 (SAA / Wave CP)" : "Pareto Frontier (SAA / Wave CP)"}
                      data={scatterGroups.pareto}
                      fill="#34d399"
                    />
                    <Scatter
                      name={zh ? "非前沿 SAA (过度罚金 λ≥$1200)" : "Dominated SAA (High λ ≥ $1200)"}
                      data={scatterGroups.dominatedSaa}
                      fill="#a78bfa"
                    />
                    <Scatter
                      name={zh ? "静态分位数预留 (被支配)" : "Static Quantile Reserves (Dominated)"}
                      data={scatterGroups.staticRes}
                      fill="#f59e0b"
                    />
                    <Scatter
                      name={zh ? "动态贪心基线" : "Wave Greedy Baseline"}
                      data={scatterGroups.baselines}
                      fill="#fb7185"
                    />
                    <Scatter
                      name={zh ? "全天已知参考 (Oracle)" : "Full-Day Hindsight Oracle"}
                      data={scatterGroups.oracle}
                      fill="#38bdf8"
                    />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Policy Comparison Table */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
              <h3 className="mb-2 text-xs font-semibold text-slate-100">
                {zh
                  ? `${summary.scope.interior_test_days} 天公平回测对比（含 95% Bootstrap CI）`
                  : `${summary.scope.interior_test_days}-Day Fair Policy Comparison (with Paired 95% Bootstrap CI)`}
              </h3>
              <div className="max-h-60 overflow-auto">
                <table className="w-full text-left text-[11px] tabular-nums">
                  <thead className="sticky top-0 bg-slate-950 text-[10px] uppercase text-slate-400">
                    <tr>
                      <th scope="col" className="py-1.5 pr-2">{zh ? "策略" : "Policy"}</th>
                      <th scope="col" className="py-1.5 pr-2">{zh ? "完成天数" : "Days"}</th>
                      <th scope="col" className="py-1.5 pr-2">{zh ? "共同日损失" : "Paired Loss"}</th>
                      <th scope="col" className="py-1.5">{zh ? "较 Wave CP 差值 [95% CI]" : "Δ vs Wave CP [95% CI]"}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono">
                    {summary.policies
                      .filter((p) => p.id !== "saa_lambda_0")
                      .map((p) => (
                        <tr
                          key={p.id}
                          className={p.pareto_efficient ? "bg-emerald-500/8" : ""}
                        >
                          <td className="py-1.5 pr-2 font-sans text-slate-200">
                            {p.label}
                            {p.pareto_efficient && (
                              <span className="ml-1.5 rounded bg-emerald-500/20 px-1 py-0.5 font-mono text-[9px] text-emerald-300">
                                PARETO
                              </span>
                            )}
                          </td>
                          <td className="py-1.5 pr-2 text-slate-100">
                            {p.completed_days}/{summary.scope.interior_test_days}
                          </td>
                          <td className="py-1.5 pr-2 text-slate-200">
                            ${p.paired_loss_usd?.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                          </td>
                          <td className="py-1.5 text-slate-300">
                            {p.loss_diff_vs_wave_cp.total_diff_usd >= 0 ? "+" : ""}
                            ${p.loss_diff_vs_wave_cp.total_diff_usd.toFixed(2)}{" "}
                            <span className="text-[10px] text-slate-500">
                              [{p.loss_diff_vs_wave_cp.ci95_low_usd.toFixed(0)},{" "}
                              {p.loss_diff_vs_wave_cp.ci95_high_usd.toFixed(0)}]
                            </span>
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Calibration + Multi-seed Uncertainty Strip */}
          <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="font-semibold text-sky-200">
                {zh
                  ? `概率需求预测样本外校准（${summary.scope.interior_test_days} 天）`
                  : `Out-of-Sample Demand Forecast Calibration (${summary.scope.interior_test_days} Days)`}
              </div>
              <div className="mt-1.5 space-y-1 font-mono text-[11px] text-slate-300">
                {(["7", "15"] as const).map((end) => {
                  const w = summary.demand_calibration.by_wave[end];
                  const m = w?.models.weekday_shrinkage_negbin;
                  if (!w || !m) return null;
                  return (
                    <div key={end}>
                      {end === "7" ? "07:59" : "15:59"} rem. SD: mean={w.actual_mean.toFixed(2)}, var=
                      {w.actual_var.toFixed(2)} · CRPS={m.mean_crps.toFixed(3)} · p90 cov=
                      {(m.empirical_coverage.p90 * 100).toFixed(1)}% · p95 cov=
                      {(m.empirical_coverage.p95 * 100).toFixed(1)}%
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="font-semibold text-emerald-200">
                {zh
                  ? `蒙特卡洛多种子稳定性（S=${summary.scope.mc_scenarios}，seeds=${summary.scope.stability_seeds.join(",")}）`
                  : `Monte Carlo Multi-Seed Stability (S=${summary.scope.mc_scenarios}, seeds=${summary.scope.stability_seeds.join(",")})`}
              </div>
              <div className="mt-1.5 flex flex-wrap gap-3 font-mono text-[11px] text-slate-300">
                {summary.seed_stability.map((st) => (
                  <span key={st.shortage_penalty_usd} className="rounded bg-slate-900 px-2 py-1">
                    λ=${st.shortage_penalty_usd}: {st.completed_days_min}–{st.completed_days_max}/147d · σ=$
                    {st.paired_loss_std_usd?.toFixed(2)}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Interactive Single-Day Stochastic Replay */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
        <h3 className="mb-2 text-xs font-semibold text-slate-100">
          {zh
            ? "交互式单日蒙特卡洛模拟 & 两阶段随机规划回放"
            : "Interactive Single-Day Monte Carlo & Two-Stage SAA Replay"}
        </h3>
        <form
          className="flex flex-wrap items-end gap-3 text-xs"
          onSubmit={(e) => {
            e.preventDefault();
            void runReplay();
          }}
        >
          <label htmlFor={dayId}>
            {zh ? "测试日期" : "Test Day"}
            <br />
            <select
              id={dayId}
              className={inputCls}
              value={day}
              onChange={(e) => setDay(e.target.value)}
            >
              <option value="2018-01-28">2018-01-28 (Static p90 fails, SAA succeeds)</option>
              <option value="2017-10-24">2017-10-24 (Wave CP fails, SAA succeeds)</option>
              <option value="2017-09-11">2017-09-11 (Normal multi-wave day)</option>
              <option value="2017-09-26">2017-09-26 (Baseline exceeds 8 slots)</option>
            </select>
          </label>
          <label htmlFor={budgetId}>
            {zh ? "日预算 USD" : "Budget USD"}
            <br />
            <input
              id={budgetId}
              type="number"
              min="0"
              max="5000"
              className={`${inputCls} w-24`}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
            />
          </label>
          <label htmlFor={slotsId}>
            Same Day {zh ? "舱位" : "slots"}
            <br />
            <input
              id={slotsId}
              type="number"
              min="0"
              max="100"
              className={`${inputCls} w-20`}
              value={slots}
              onChange={(e) => setSlots(e.target.value)}
            />
          </label>
          <label htmlFor={lambdaId}>
            {zh ? "缺舱惩罚 λ (USD)" : "Shortage λ (USD)"}
            <br />
            <input
              id={lambdaId}
              type="number"
              min="0"
              max="10000"
              step="50"
              className={`${inputCls} w-24`}
              value={penalty}
              onChange={(e) => setPenalty(e.target.value)}
            />
          </label>
          <label htmlFor={scenariosId}>
            {zh ? "MC 场景数" : "MC Scenarios"}
            <br />
            <input
              id={scenariosId}
              type="number"
              min="16"
              max="512"
              step="16"
              className={`${inputCls} w-20`}
              value={scenarios}
              onChange={(e) => setScenarios(e.target.value)}
            />
          </label>
          <label htmlFor={seedId}>
            {zh ? "随机种子" : "Seed"}
            <br />
            <input
              id={seedId}
              type="number"
              min="0"
              max="999999"
              className={`${inputCls} w-20`}
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            data-testid="run-stochastic"
            className="rounded-lg bg-emerald-400 px-4 py-2 font-semibold text-slate-950 transition hover:bg-emerald-300 disabled:opacity-50"
          >
            {busy ? "…" : zh ? "运行随机规划回放" : "Run SAA Replay"}
          </button>
        </form>

        {replayErr && (
          <p role="alert" className="mt-2 text-xs text-rose-300">
            {replayErr}
          </p>
        )}

        {replay && (
          <div className="mt-4 space-y-4" data-testid="stochastic-result">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {/* Single-Day 4-Policy Comparison */}
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs tabular-nums">
                  <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                    <tr>
                      <th scope="col" className="py-1.5 pr-2">{zh ? "策略" : "Policy"}</th>
                      <th scope="col" className="py-1.5 pr-2">{zh ? "状态" : "Status"}</th>
                      <th scope="col" className="py-1.5 pr-2">{zh ? "承诺费用" : "Spend"}</th>
                      <th scope="col" className="py-1.5 pr-2">{zh ? "均风险" : "Risk"}</th>
                      <th scope="col" className="py-1.5">{zh ? "模型损失" : "Model Loss"}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                    {(
                      [
                        ["cp", zh ? "按班 CP-SAT" : "Wave CP-SAT"],
                        ["protected", zh ? "静态 p90 预留 CP-SAT" : "Static p90 CP-SAT"],
                        [
                          "saa",
                          `${zh ? "两阶段 SAA CP-SAT" : "Two-Stage SAA"} (λ=$${replay.stochastic_params.shortage_penalty_usd})`,
                        ],
                        ["oracle", zh ? "全天已知 Oracle" : "Full-Day Oracle"],
                      ] as const
                    ).map(([k, label]) => {
                      const plan = replay[k];
                      return (
                        <tr key={k} className={k === "saa" ? "bg-emerald-500/10" : ""}>
                          <td className="py-1.5 pr-2 font-sans text-slate-200">{label}</td>
                          <td
                            className={`py-1.5 pr-2 ${
                              plan.complete ? "text-emerald-300" : "text-amber-300"
                            }`}
                          >
                            {plan.complete ? (zh ? "完成" : "Complete") : zh ? "中止" : "Stopped"}
                          </td>
                          <td className="py-1.5 pr-2">{money(plan.committed_cents)}</td>
                          <td className="py-1.5 pr-2">{pct(plan.mean_risk)}</td>
                          <td className="py-1.5">{money(plan.loss_cents)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>

                {/* SAA Wave Diagnostics */}
                <div className="mt-3 grid grid-cols-3 gap-2 text-[11px]">
                  {replay.saa.waves.map((w) => (
                    <div key={w.end} className="rounded-lg border border-slate-800 bg-slate-900/80 p-2 font-mono">
                      <div className="font-semibold text-sky-200">
                        {String(w.end).padStart(2, "0")}:59 · {w.status}
                      </div>
                      <div className="text-slate-300">
                        SD {w.slots_before["Same Day"]} → {w.slots_after?.["Same Day"] ?? "—"}
                      </div>
                      <div className="text-slate-400">
                        MC μ={w.mc_mean_future_sd?.toFixed(1) ?? "0"} · P(short)={pct(w.shortage_prob)}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Remaining-Day Demand PMF Bar Chart */}
              <div>
                <div className="mb-1 flex flex-wrap items-center justify-between text-[11px] text-slate-300">
                  <span className="font-semibold">
                    {zh ? "剩余班次 Same Day 需求概率分布 (PMF %)" : "Remaining Same Day Demand PMF (%)"}
                  </span>
                  <span className="font-mono text-amber-300">
                    {zh ? "实测剩余" : "Actual rem."}: 07:59={replay.demand_forecasts["7"]?.actual_remaining_sd}, 15:59=
                    {replay.demand_forecasts["15"]?.actual_remaining_sd}
                  </span>
                </div>
                <div className="h-44 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={pmfChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis dataKey="k" tick={{ fill: "#cbd5e1", fontSize: 10 }} />
                      <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} unit="%" />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#020617",
                          borderColor: "#475569",
                          borderRadius: 8,
                          fontSize: 11,
                          color: "#f8fafc",
                        }}
                        labelStyle={{ color: "#7dd3fc", fontWeight: 600 }}
                        itemStyle={{ color: "#f8fafc" }}
                      />
                      <Legend wrapperStyle={{ fontSize: 10, paddingTop: 14 }} />
                      <ReferenceLine
                        x={replay.demand_forecasts["7"]?.actual_remaining_sd}
                        stroke="#fbbf24"
                        strokeDasharray="3 3"
                      />
                      <Bar dataKey="wave07" name="After 07:59 (%)" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="wave15" name="After 15:59 (%)" fill="#34d399" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
