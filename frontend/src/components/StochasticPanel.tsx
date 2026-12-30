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
import { ApiClientError, sanitizeCaughtError } from "../api";
import { useI18n } from "../i18n";
import { CHART_AXIS_TICK, CHART_COLORS, CHART_TOOLTIP_STYLE } from "./chartTheme";
import { FieldControl, Panel, PanelSkeleton } from "./ui";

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

export function StochasticPanel({ zh: _zh }: { zh: boolean }) {
  const { lang, tx } = useI18n();
  const dayId = useId();
  const budgetId = useId();
  const slotsId = useId();
  const lambdaId = useId();
  const scenariosId = useId();
  const seedId = useId();

  const [summary, setSummary] = useState<StochasticSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(true);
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
    setSummaryLoading(true);
    fetch("/api/stochastic/summary")
      .then(async (res) => {
        if (!res.ok) {
          const text = await res.text().catch(() => res.statusText);
          throw new ApiClientError(res.status, text, lang);
        }
        const body = (await res.json()) as StochasticSummary;
        setSummary(body);
      })
      .catch((e) => setSummaryErr(sanitizeCaughtError(e, lang)))
      .finally(() => setSummaryLoading(false));
  }, [lang]);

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
      if (!res.ok) {
        const text = await res.text().catch(() => res.statusText);
        throw new ApiClientError(res.status, text, lang);
      }
      const body = (await res.json()) as DayReplay;
      setReplay(body);
    } catch (e) {
      setReplayErr(sanitizeCaughtError(e, lang));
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

  return (
    <div className="space-y-6" data-testid="stochastic">
      <Panel
        title={tx(
          "Probabilistic Demand, Two-Stage Stochastic CP-SAT (SAA) & Pareto Frontier",
          "概率需求预测、两阶段随机规划 (SAA CP-SAT) 与 Pareto 前沿"
        )}
        subtitle={tx(
          `Fits Negative Binomial / Poisson remaining-day Same Day PMFs strictly on training data and solves integer SAA CP-SAT trading off Stage-1 loss against Stage-2 shortage penalty λ. Evaluated on ${summary?.scope.interior_test_days ?? "—"} public DataCo test days with illustrative rates.`,
          `基于训练期负二项/泊松分布与可复现蒙特卡洛场景，联合权衡当班损失与后续 Same Day 缺舱罚金 λ。公开 DataCo ${summary?.scope.interior_test_days ?? "—"} 天测试集与示例费率，非 DSV 现场验证。`, undefined,
          `訓練データのみで当日残需要の負の二項・ポアソン分布を推定。SAA CP-SAT で第 1 段階の損失と第 2 段階の不足費 λ を比較。公開 DataCo ${summary?.scope.interior_test_days ?? "—"} 日間と例示料金で評価。`,
          `Se ajustan distribuciones binomial negativa y Poisson solo con entrenamiento. SAA CP-SAT equilibra pérdida inicial y penalización λ por déficit posterior. Evaluación con ${summary?.scope.interior_test_days ?? "—"} días de DataCo y tarifas ilustrativas.`
        )}
      >
        {summaryErr && (
          <p
            role="alert"
            className="mb-4 rounded-lg border border-danger bg-danger-bg p-3 text-xs text-ink"
          >
            {summaryErr}
          </p>
        )}

        {summaryLoading ? (
          <PanelSkeleton
            label={tx("Loading two-stage SAA Pareto frontier…", "正在加载两阶段 SAA Pareto 前沿…")}
            minHeightClass="min-h-[300px]"
            rows={5}
          />
        ) : summary ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
              <div className="rounded-lg border border-divider bg-field p-4">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold text-ink">
                    {tx(
                      `Cost vs Completion Reliability Pareto Frontier (${summary.scope.common_paired_days} Common Days)`,
                      `成本 vs 履约完成天数 Pareto 前沿（${summary.scope.common_paired_days} 共同日）`, undefined,
                      `費用と完了率のパレート境界（共通 ${summary.scope.common_paired_days} 日）`,
                      `Frontera de coste y fiabilidad (${summary.scope.common_paired_days} días comunes)`
                    )}
                  </h3>
                  <span className="font-mono text-xs text-success">
                    {tx("Bottom-right is better", "右下角更优")}
                  </span>
                </div>
                <div className="h-60 w-full rounded bg-plot p-1">
                  <ResponsiveContainer width="100%" height="100%">
                    <ScatterChart margin={{ top: 10, right: 16, bottom: 28, left: 10 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
                      <XAxis
                        type="number"
                        dataKey="x"
                        name="Completed Days"
                        domain={[128, 134]}
                        tick={CHART_AXIS_TICK}
                        label={{
                          value: tx("Completed Days (/147)", "完成天数 (/147)"),
                          position: "insideBottom",
                          offset: -4,
                          fill: CHART_COLORS.tick,
                          fontSize: 12,
                        }}
                      />
                      <YAxis
                        type="number"
                        dataKey="y"
                        name="Paired Loss"
                        domain={["dataMin - 400", "dataMax + 400"]}
                        tick={CHART_AXIS_TICK}
                        tickFormatter={(v: number) => `$${(v / 1000).toFixed(1)}k`}
                      />
                      <ZAxis range={[65, 65]} />
                      <Tooltip
                        cursor={{ strokeDasharray: "3 3", stroke: "var(--control-line)" }}
                        content={({ active, payload }) => {
                          if (!active || !payload?.length) return null;
                          const pt = payload[0]?.payload as PolicyRow | undefined;
                          if (!pt) return null;
                          return (
                            <div
                              data-testid="pareto-tooltip"
                              className="rounded-lg border border-divider bg-surface px-3 py-2 text-xs text-ink shadow-[var(--tooltip-shadow)]"
                            >
                              <div className="mb-1 flex items-center gap-2 font-semibold text-ink">
                                <span>{pt.label}</span>
                                {pt.pareto_efficient && (
                                  <span className="rounded border border-success bg-success-bg px-1.5 py-0.5 font-mono text-xs text-success">
                                    PARETO
                                  </span>
                                )}
                              </div>
                              <div className="cc-num space-y-0.5 font-mono text-xs text-secondary">
                                <div>
                                  {tx("Completed Days", "完成天数")}:{" "}
                                  <strong className="text-ink">
                                    {pt.completed_days} / {summary.scope.interior_test_days}
                                  </strong>{" "}
                                  ({pt.completion_rate_pct.toFixed(1)}%)
                                </div>
                                <div>
                                  {tx("Paired Loss", "共同日损失")}:{" "}
                                  <strong className="text-ink">
                                    $
                                    {pt.paired_loss_usd?.toLocaleString(undefined, {
                                      minimumFractionDigits: 2,
                                    })}
                                  </strong>
                                </div>
                                <div>
                                  {tx("Δ vs Wave CP", "较 Wave CP")}:{" "}
                                  {pt.loss_diff_vs_wave_cp.total_diff_usd >= 0 ? "+" : ""}$
                                  {pt.loss_diff_vs_wave_cp.total_diff_usd.toFixed(2)}
                                </div>
                              </div>
                            </div>
                          );
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: 12, paddingTop: 14, color: CHART_COLORS.tickInk }} />
                      <Scatter
                        name={tx("Pareto Frontier", "Pareto 最优 (SAA / Wave CP)")}
                        data={scatterGroups.pareto}
                        fill={CHART_COLORS.success}
                        isAnimationActive={false}
                      />
                      <Scatter
                        name={tx("Dominated SAA (λ≥$1200)", "非前沿 SAA (λ≥$1200)")}
                        data={scatterGroups.dominatedSaa}
                        fill={CHART_COLORS.mutedPurple}
                        isAnimationActive={false}
                      />
                      <Scatter
                        name={tx("Static Quantile Reserves", "静态分位数预留")}
                        data={scatterGroups.staticRes}
                        fill={CHART_COLORS.warning}
                        isAnimationActive={false}
                      />
                      <Scatter
                        name={tx("Wave Greedy Baseline", "动态贪心基线")}
                        data={scatterGroups.baselines}
                        fill={CHART_COLORS.danger}
                        isAnimationActive={false}
                      />
                      <Scatter
                        name={tx("Full-Day Oracle", "全天已知参考 (Oracle)")}
                        data={scatterGroups.oracle}
                        fill={CHART_COLORS.accent}
                        isAnimationActive={false}
                      />
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-lg border border-divider bg-field p-4">
                <h3 className="mb-2 text-xs font-semibold text-ink">
                  {tx(
                    `${summary.scope.interior_test_days}-Day Fair Policy Comparison (95% Bootstrap CI)`,
                    `${summary.scope.interior_test_days} 天公平回测对比（含 95% Bootstrap CI）`, undefined,
                    `${summary.scope.interior_test_days} 日間の方針比較（95% ブートストラップ信頼区間）`,
                    `Comparación de ${summary.scope.interior_test_days} días (IC del 95 % por remuestreo)`
                  )}
                </h3>
                <div className="table-wrapper max-h-60">
                  <table className="cc-table cc-num">
                    <thead>
                      <tr>
                        <th scope="col" className="text-left">
                          {tx("Policy", "策略")}
                        </th>
                        <th scope="col" className="text-right">
                          {tx("Days", "完成天数")}
                        </th>
                        <th scope="col" className="text-right">
                          {tx("Paired Loss", "共同日损失")}
                        </th>
                        <th scope="col" className="text-right">
                          {tx("Δ vs Wave CP [95% CI]", "较 Wave CP [95% CI]")}
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-divider font-mono text-xs">
                      {summary.policies
                        .filter((p) => p.id !== "saa_lambda_0")
                        .map((p) => (
                          <tr key={p.id} className={p.pareto_efficient ? "bg-raised" : ""}>
                            <th scope="row" className="px-3 py-2 text-left font-sans font-medium text-ink">
                              {p.label}
                              {p.pareto_efficient && (
                                <span className="ml-1.5 rounded border border-success bg-success-bg px-1.5 py-0.5 font-mono text-xs text-success">
                                  PARETO
                                </span>
                              )}
                            </th>
                            <td className="px-3 py-2 text-right whitespace-nowrap text-ink">
                              {p.completed_days}/{summary.scope.interior_test_days}
                            </td>
                            <td className="px-3 py-2 text-right whitespace-nowrap text-secondary">
                              $
                              {p.paired_loss_usd?.toLocaleString(undefined, {
                                minimumFractionDigits: 2,
                              })}
                            </td>
                            <td className="px-3 py-2 text-right whitespace-nowrap text-secondary">
                              {p.loss_diff_vs_wave_cp.total_diff_usd >= 0 ? "+" : ""}$
                              {p.loss_diff_vs_wave_cp.total_diff_usd.toFixed(2)}{" "}
                              <span className="text-muted">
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

            <div className="grid grid-cols-1 gap-4 text-xs md:grid-cols-2">
              <div className="rounded-lg border border-divider bg-field p-3">
                <div className="font-semibold text-ink">
                  {tx(
                    `Out-of-Sample Demand Forecast Calibration (${summary.scope.interior_test_days} Days)`,
                    `概率需求预测样本外校准（${summary.scope.interior_test_days} 天）`, undefined,
                    `標本外需要予測の較正（${summary.scope.interior_test_days} 日）`,
                    `Calibración fuera de muestra (${summary.scope.interior_test_days} días)`
                  )}
                </div>
                <div className="cc-num mt-1.5 space-y-1 font-mono text-xs text-secondary">
                  {(["7", "15"] as const).map((end) => {
                    const w = summary.demand_calibration.by_wave[end];
                    const m = w?.models.weekday_shrinkage_negbin;
                    if (!w || !m) return null;
                    return (
                      <div key={end}>
                        {end === "7" ? "07:59" : "15:59"} rem. SD: mean={w.actual_mean.toFixed(2)},
                        var={w.actual_var.toFixed(2)} · CRPS={m.mean_crps.toFixed(3)} · p90 cov=
                        {(m.empirical_coverage.p90 * 100).toFixed(1)}% · p95 cov=
                        {(m.empirical_coverage.p95 * 100).toFixed(1)}%
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-lg border border-divider bg-field p-3">
                <div className="font-semibold text-ink">
                  {tx(
                    `Monte Carlo Multi-Seed Stability (S=${summary.scope.mc_scenarios}, seeds=${summary.scope.stability_seeds.join(",")})`,
                    `蒙特卡洛多种子稳定性（S=${summary.scope.mc_scenarios}）`, undefined,
                    `乱数別の安定性（S=${summary.scope.mc_scenarios}、シード=${summary.scope.stability_seeds.join(",")}）`,
                    `Estabilidad Monte Carlo (S=${summary.scope.mc_scenarios}, semillas=${summary.scope.stability_seeds.join(",")})`
                  )}
                </div>
                <div className="cc-num mt-1.5 flex flex-wrap gap-2 font-mono text-xs text-secondary">
                  {summary.seed_stability.map((st) => (
                    <span
                      key={st.shortage_penalty_usd}
                      className="rounded border border-divider bg-surface px-2 py-1"
                    >
                      λ=${st.shortage_penalty_usd}: {st.completed_days_min}–{st.completed_days_max}
                      /147d · σ=${st.paired_loss_std_usd?.toFixed(2)}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
        ) : null}
      </Panel>

      {/* Interactive Single-Day Stochastic Replay (Clean Grouped Form, Zero <br/>) */}
      <Panel
        title={tx(
          "Interactive Single-Day Monte Carlo & Two-Stage SAA Replay",
          "交互式单日蒙特卡洛模拟与两阶段随机规划回放"
        )}
      >
        <form
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-7 lg:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            void runReplay();
          }}
        >
          <FieldControl id={dayId} label={tx("Test Day", "测试日期")} className="lg:col-span-2">
            <select
              id={dayId}
              className="cc-control w-full font-mono"
              value={day}
              onChange={(e) => setDay(e.target.value)}
            >
              <option value="2018-01-28">2018-01-28 (Static p90 fails, SAA succeeds)</option>
              <option value="2017-10-24">2017-10-24 (Wave CP fails, SAA succeeds)</option>
              <option value="2017-09-11">2017-09-11 (Normal multi-wave day)</option>
              <option value="2017-09-26">2017-09-26 (Baseline exceeds 8 slots)</option>
            </select>
          </FieldControl>

          <FieldControl id={budgetId} label={tx("Budget (USD)", "日预算 (USD)")}>
            <input
              id={budgetId}
              type="number"
              min="0"
              max="5000"
              className="cc-control w-full font-mono"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
            />
          </FieldControl>

          <FieldControl id={slotsId} label={`Same Day ${tx("Slots", "舱位")}`}>
            <input
              id={slotsId}
              type="number"
              min="0"
              max="100"
              className="cc-control w-full font-mono"
              value={slots}
              onChange={(e) => setSlots(e.target.value)}
            />
          </FieldControl>

          <FieldControl id={lambdaId} label={tx("Shortage λ", "缺舱罚金 λ")}>
            <input
              id={lambdaId}
              type="number"
              min="0"
              max="10000"
              step="50"
              className="cc-control w-full font-mono"
              value={penalty}
              onChange={(e) => setPenalty(e.target.value)}
            />
          </FieldControl>

          <FieldControl id={scenariosId} label={tx("MC / Seed", "MC 场景 / 种子")}>
            <div className="flex gap-2">
              <input
                id={scenariosId}
                aria-label={tx("MC Scenarios", "模拟情景", "模擬情境", "MC シナリオ", "Escenarios MC")}
                type="number"
                min="16"
                max="512"
                step="16"
                className="cc-control w-1/2 !px-2 font-mono"
                value={scenarios}
                onChange={(e) => setScenarios(e.target.value)}
              />
              <input
                id={seedId}
                aria-label={tx("Random Seed", "随机种子", "隨機種子", "乱数シード", "Semilla aleatoria")}
                type="number"
                min="0"
                max="999999"
                className="cc-control w-1/2 !px-2 font-mono"
                value={seed}
                onChange={(e) => setSeed(e.target.value)}
              />
            </div>
          </FieldControl>

          <button
            type="submit"
            disabled={busy}
            data-testid="run-stochastic"
            className="cc-btn-primary w-full"
          >
            {busy ? "…" : tx("Run SAA Replay", "运行 SAA 回放", "執行 SAA 回放")}
          </button>
        </form>

        {replayErr && (
          <p
            role="alert"
            className="mt-3 rounded-lg border border-danger bg-danger-bg p-3 text-xs text-ink"
          >
            {replayErr}
          </p>
        )}

        {replay && (
          <div className="mt-4 space-y-4" data-testid="stochastic-result">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="space-y-3">
                <div className="table-wrapper-matrix">
                  <table className="cc-table cc-num">
                    <thead>
                      <tr>
                        <th scope="col" className="text-left">
                          {tx("Policy", "策略")}
                        </th>
                        <th scope="col" className="text-left">
                          {tx("Status", "状态")}
                        </th>
                        <th scope="col" className="text-right">
                          {tx("Spend", "承诺费用")}
                        </th>
                        <th scope="col" className="text-right">
                          {tx("Risk", "均风险")}
                        </th>
                        <th scope="col" className="text-right">
                          {tx("Model Loss", "模型损失")}
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-divider font-mono text-xs">
                      {(
                        [
                          ["cp", tx("Wave CP-SAT", "按班 CP-SAT")],
                          ["protected", tx("Static p90 CP-SAT", "静态 p90 预留")],
                          [
                            "saa",
                            `${tx("Two-Stage SAA", "两阶段 SAA")} (λ=$${replay.stochastic_params.shortage_penalty_usd})`,
                          ],
                          ["oracle", tx("Full-Day Oracle", "全天已知 Oracle")],
                        ] as const
                      ).map(([k, label]) => {
                        const plan = replay[k];
                        return (
                          <tr key={k} className={k === "saa" ? "bg-raised" : ""}>
                            <th scope="row" className="px-3 py-2 text-left font-sans font-medium text-ink">
                              {label}
                            </th>
                            <td
                              className={`px-3 py-2 text-left font-sans ${
                                plan.complete ? "text-success" : "text-warning"
                              }`}
                            >
                              {plan.complete ? tx("Complete", "完成") : tx("Stopped", "中止")}
                            </td>
                            <td className="px-3 py-2 text-right text-secondary">
                              {money(plan.committed_cents)}
                            </td>
                            <td className="px-3 py-2 text-right text-secondary">
                              {pct(plan.mean_risk)}
                            </td>
                            <td className="px-3 py-2 text-right font-semibold text-ink">
                              {money(plan.loss_cents)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="cc-num grid grid-cols-1 gap-2 sm:grid-cols-3 text-xs">
                  {replay.saa.waves.map((w) => (
                    <div
                      key={w.end}
                      className="rounded-lg border border-divider bg-field p-2.5 font-mono"
                    >
                      <div className="font-semibold text-ink">
                        {String(w.end).padStart(2, "0")}:59 · {w.status}
                      </div>
                      <div className="mt-0.5 text-secondary">
                        SD {w.slots_before["Same Day"]} → {w.slots_after?.["Same Day"] ?? "—"}
                      </div>
                      <div className="text-muted">
                        MC μ={w.mc_mean_future_sd?.toFixed(1) ?? "0"} · P(short)=
                        {pct(w.shortage_prob)}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-lg border border-divider bg-field p-3">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-secondary">
                  <span className="font-semibold text-ink">
                    {tx("Remaining Same Day Demand PMF (%)", "剩余班次 Same Day 需求概率分布 (PMF %)")}
                  </span>
                  <span className="cc-num font-mono text-warning">
                    {tx("Actual rem.", "实测剩余")}: 07:59=
                    {replay.demand_forecasts["7"]?.actual_remaining_sd}, 15:59=
                    {replay.demand_forecasts["15"]?.actual_remaining_sd}
                  </span>
                </div>
                <div className="h-48 w-full rounded bg-plot p-1">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={pmfChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
                      <XAxis dataKey="k" tick={CHART_AXIS_TICK} />
                      <YAxis tick={CHART_AXIS_TICK} unit="%" />
                      <Tooltip {...CHART_TOOLTIP_STYLE} />
                      <Legend wrapperStyle={{ fontSize: 12, paddingTop: 12, color: CHART_COLORS.tickInk }} />
                      <ReferenceLine
                        x={replay.demand_forecasts["7"]?.actual_remaining_sd}
                        stroke={CHART_COLORS.warning}
                        strokeDasharray="3 3"
                      />
                      <Bar
                        dataKey="wave07"
                        name="After 07:59 (%)"
                        fill={CHART_COLORS.accent}
                        radius={[3, 3, 0, 0]}
                        isAnimationActive={false}
                      />
                      <Bar
                        dataKey="wave15"
                        name="After 15:59 (%)"
                        fill={CHART_COLORS.neutralSeries}
                        radius={[3, 3, 0, 0]}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}
