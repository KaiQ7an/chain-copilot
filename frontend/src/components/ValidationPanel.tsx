import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface ForecastRow {
  method: string;
  mean_crps: number;
  mean_nll: number;
  pinball_p50: number;
  pinball_p90: number;
  cov_p80: number;
  cov_p90: number;
  cov_p95: number;
}

interface DriftWave {
  split_stats: {
    train: { n: number; mean: number; var: number };
    val: { n: number; mean: number; var: number };
    test: { n: number; mean: number; var: number };
    train_to_test_mean_change_pct: number;
    train_to_test_var_ratio: number;
  };
  drift_tests_train_vs_test: {
    ks_statistic: number;
    ks_p_value: number;
    mannwhitney_p_value: number;
    psi: number;
    psi_severity: string;
  };
  adaptive_method: string;
  static_p90_alert_windows: number;
  adaptive_p90_alert_windows: number;
  total_rolling_windows: number;
  rolling_series: {
    day: string;
    actual_mean_30d: number;
    static_crps_30d: number;
    adaptive_crps_30d: number;
    static_cov90_30d: number;
    adaptive_cov90_30d: number;
    static_interval_alert: boolean;
    adaptive_interval_alert: boolean;
  }[];
}

interface ConvergenceRow {
  n_scenarios: number;
  num_seeds: number;
  completed_days_mean: number;
  completed_days_min: number;
  completed_days_max: number;
  pct_seeds_reaching_oracle_133: number;
  paired_loss_mean_usd: number;
  paired_loss_std_usd: number;
  wave1_rem_sd_agreement_pct: number;
  wave1_mean_true_obj_gap_usd: number;
  explicit_saa_median_wave_ms: number;
}

interface StabilityRow {
  id: string;
  completed_days_mean: number;
  completed_days_range: [number, number];
  paired_loss_mean_usd: number;
  paired_loss_std_usd: number;
  pareto_count: number;
  pareto_freq_pct: number;
}

interface ValidationAudit {
  version: string;
  scope: {
    train_interior_days: number;
    val_interior_days: number;
    test_interior_days: number;
    common_paired_test_days: number;
    num_mc_seeds: number;
    convergence_lambda_usd: number;
    block_bootstrap_days: number;
  };
  validation_selection: {
    selected_adaptive_forecaster: string;
    selected_lambda_usd: number;
  };
  walk_forward_forecasts: {
    val_split: Record<string, ForecastRow[]>;
    test_split: Record<string, ForecastRow[]>;
  };
  demand_drift: Record<string, DriftWave>;
  exact_pmf_reference: {
    convergence_lambda_usd: number;
    completed_days: number;
    paired_loss_usd: number;
    median_wave_ms: number;
    curves: {
      id: string;
      forecaster: string;
      shortage_penalty_usd: number;
      completed_days: number;
      paired_loss_usd: number;
      block_ci_vs_static_p90: { total_diff_usd: number; ci95_low_usd: number; ci95_high_usd: number };
    }[];
  };
  saa_convergence: ConvergenceRow[];
  pareto_stability_30_seeds: StabilityRow[];
}

const DARK_TOOLTIP = {
  contentStyle: {
    backgroundColor: "#020617",
    borderColor: "#475569",
    borderRadius: 8,
    fontSize: 11,
    color: "#f8fafc",
  },
  labelStyle: { color: "#7dd3fc", fontWeight: 600 },
  itemStyle: { color: "#f8fafc" },
};

export function ValidationPanel({ zh }: { zh: boolean }) {
  const [data, setData] = useState<ValidationAudit | null>(null);
  const [err, setErr] = useState("");
  const [waveTab, setWaveTab] = useState<"7" | "15">("7");

  useEffect(() => {
    fetch("/api/validation/summary")
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) throw new Error(String(body.detail ?? res.statusText));
        setData(body);
      })
      .catch((e) => setErr(String(e)));
  }, []);

  if (err) {
    return (
      <section className="rounded-2xl border border-amber-900/70 bg-slate-900/80 p-5 text-xs text-amber-200">
        {err}
      </section>
    );
  }
  if (!data) return null;

  const drift = data.demand_drift[waveTab];
  const testForecasts = data.walk_forward_forecasts.test_split[waveTab] ?? [];
  const exactAdap600 = data.exact_pmf_reference.curves.find(
    (c) => c.id === "exact_adaptive_lambda_600"
  );

  return (
    <section
      className="space-y-5 rounded-2xl border border-indigo-900/70 bg-slate-900/90 p-5 text-sm text-slate-200"
      data-testid="validation"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-white">
            {zh
              ? "V2.3 随机决策验证：需求漂移、Walk-Forward 预测与 30 种子 SAA 收敛"
              : "V2.3 Stochastic Decision Validation: Demand Drift, Walk-Forward & 30-Seed SAA Convergence"}
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            {zh
              ? `针对测试期（${data.scope.test_interior_days} 天，曾用于前两轮分析，非未接触终测集）开展需求漂移监控、7 种严格因果预测器对比、Exact-PMF 精确解析基准与 ${data.scope.num_mc_seeds} 种子蒙特卡洛收敛及 Pareto 稳定性审计（${data.scope.block_bootstrap_days} 天 Block Bootstrap CI）。`
              : `Audits demand shift across train/val/test (${data.scope.test_interior_days} test days; previously inspected in Rounds 2–3, not an untouched holdout), 7 strictly causal walk-forward forecasters, Exact-PMF analytical two-stage CP-SAT vs ${data.scope.num_mc_seeds}-seed MC-SAA convergence, and ${data.scope.block_bootstrap_days}-day moving-block bootstrap CIs.`}
          </p>
        </div>
        <div className="flex gap-1.5 text-xs">
          {(["7", "15"] as const).map((w) => (
            <button
              key={w}
              type="button"
              onClick={() => setWaveTab(w)}
              aria-pressed={waveTab === w}
              className={`rounded-lg border px-3 py-1 font-mono ${
                waveTab === w
                  ? "border-indigo-400 bg-indigo-500/20 text-indigo-100"
                  : "border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200"
              }`}
            >
              {w === "7" ? "07:59 Wave 1" : "15:59 Wave 2"}
            </button>
          ))}
        </div>
      </div>

      {/* Drift KPI Strip */}
      {drift && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4 text-xs">
          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
            <div className="text-[11px] text-slate-400">
              {zh ? "训练 → 测试需求均值漂移" : "Train → Test Mean Drift"}
            </div>
            <div className="mt-1 font-mono text-base font-semibold text-amber-300">
              {drift.split_stats.train.mean.toFixed(2)} → {drift.split_stats.test.mean.toFixed(2)} (
              +{drift.split_stats.train_to_test_mean_change_pct}%)
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-400">
              Var ratio {drift.split_stats.train_to_test_var_ratio}× · Val mean{" "}
              {drift.split_stats.val.mean.toFixed(2)}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
            <div className="text-[11px] text-slate-400">
              {zh ? "分布变化检测 (PSI / KS)" : "Distribution Shift (PSI / KS)"}
            </div>
            <div className="mt-1 font-mono text-base font-semibold text-sky-300">
              PSI {drift.drift_tests_train_vs_test.psi.toFixed(4)} (
              {drift.drift_tests_train_vs_test.psi_severity})
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-400">
              KS={drift.drift_tests_train_vs_test.ks_statistic.toFixed(3)} (p=
              {drift.drift_tests_train_vs_test.ks_p_value.toFixed(3)})
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
            <div className="text-[11px] text-slate-400">
              {zh ? "P90 区间失效告警窗口 (<80%)" : "P90 Interval Alert Windows (<80%)"}
            </div>
            <div className="mt-1 font-mono text-base font-semibold text-rose-300">
              {drift.static_p90_alert_windows} / {drift.total_rolling_windows}
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-400">
              Val-selected: {data.validation_selection.selected_adaptive_forecaster} (λ=$
              {data.validation_selection.selected_lambda_usd})
            </div>
          </div>

          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/8 p-3">
            <div className="text-[11px] text-emerald-200">
              {zh ? "Exact-PMF 解析解（零 MC 噪声）" : "Exact-PMF Analytical (Zero MC Noise)"}
            </div>
            <div className="mt-1 font-mono text-base font-semibold text-white">
              {exactAdap600 ? `${exactAdap600.completed_days}/147d · $${exactAdap600.paired_loss_usd.toLocaleString()}` : "—"}
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-emerald-300">
              Adaptive λ=$600 · {data.exact_pmf_reference.median_wave_ms} ms/wave
            </div>
          </div>
        </div>
      )}

      {/* Rolling 30d Coverage Chart + Walk-Forward 7-Forecaster Table */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {drift && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
            <h3 className="mb-2 text-xs font-semibold text-slate-100">
              {zh
                ? "滚动 30 天 P90 覆盖率曲线（含 80% 失效预警线）"
                : "Rolling 30-Day P90 Coverage Curve (with 80% Alert Threshold)"}
            </h3>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={drift.rolling_series} margin={{ top: 8, right: 14, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <XAxis dataKey="day" tick={{ fill: "#94a3b8", fontSize: 9 }} minTickGap={22} />
                  <YAxis
                    domain={[0.55, 1.0]}
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                    tickFormatter={(v: number) => `${Math.round(v * 100)}%`}
                  />
                  <Tooltip
                    {...DARK_TOOLTIP}
                    formatter={(v: number) => `${(v * 100).toFixed(1)}%`}
                  />
                  <Legend wrapperStyle={{ fontSize: 10 }} />
                  <ReferenceLine y={0.9} stroke="#34d399" strokeDasharray="4 4" />
                  <ReferenceLine y={0.8} stroke="#fb7185" strokeDasharray="4 4" />
                  <Line
                    type="monotone"
                    dataKey="static_cov90_30d"
                    name="Static Pooled P90 Cov"
                    stroke="#f59e0b"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="adaptive_cov90_30d"
                    name={`Adaptive (${drift.adaptive_method}) P90 Cov`}
                    stroke="#38bdf8"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
          <h3 className="mb-2 text-xs font-semibold text-slate-100">
            {zh
              ? `Walk-Forward 7 种因果需求预测对比（Test, Wave ${waveTab === "7" ? "07:59" : "15:59"}）`
              : `Walk-Forward 7 Causal Forecasters (Test, Wave ${waveTab === "7" ? "07:59" : "15:59"})`}
          </h3>
          <div className="max-h-56 overflow-auto">
            <table className="w-full text-left text-[11px] tabular-nums">
              <thead className="sticky top-0 bg-slate-950 text-[10px] uppercase text-slate-400">
                <tr>
                  <th scope="col" className="py-1.5 pr-2">Model</th>
                  <th scope="col" className="py-1.5 pr-2">CRPS ↓</th>
                  <th scope="col" className="py-1.5 pr-2">NLL ↓</th>
                  <th scope="col" className="py-1.5 pr-2">Pin90 ↓</th>
                  <th scope="col" className="py-1.5">Cov 80 / 90 / 95</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                {testForecasts.map((r) => (
                  <tr
                    key={r.method}
                    className={r.method === "rolling_90d" ? "bg-sky-500/10" : ""}
                  >
                    <td className="py-1.5 pr-2 font-sans text-slate-200">{r.method}</td>
                    <td className="py-1.5 pr-2 text-emerald-300">{r.mean_crps.toFixed(4)}</td>
                    <td className="py-1.5 pr-2 text-slate-300">{r.mean_nll.toFixed(4)}</td>
                    <td className="py-1.5 pr-2 text-sky-300">{r.pinball_p90.toFixed(4)}</td>
                    <td className="py-1.5 text-slate-300">
                      {(r.cov_p80 * 100).toFixed(1)} / {(r.cov_p90 * 100).toFixed(1)} /{" "}
                      {(r.cov_p95 * 100).toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* SAA Convergence vs Exact-PMF + 30-Seed Pareto Frequency */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
          <h3 className="mb-2 text-xs font-semibold text-slate-100">
            {zh
              ? `SAA 相对 Exact-PMF 收敛曲线（30 种子，λ=$${data.scope.convergence_lambda_usd}）`
              : `MC-SAA Convergence vs Exact-PMF (30 Seeds, λ=$${data.scope.convergence_lambda_usd})`}
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px] tabular-nums">
              <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <tr>
                  <th scope="col" className="py-1.5 pr-2">Scenarios (S)</th>
                  <th scope="col" className="py-1.5 pr-2">Days [Min-Max]</th>
                  <th scope="col" className="py-1.5 pr-2">Loss σ ($)</th>
                  <th scope="col" className="py-1.5 pr-2">Agree %</th>
                  <th scope="col" className="py-1.5 pr-2">Obj Gap ($)</th>
                  <th scope="col" className="py-1.5">Wave ms</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                <tr className="bg-emerald-500/10">
                  <td className="py-1.5 pr-2 font-sans font-semibold text-emerald-300">Exact-PMF</td>
                  <td className="py-1.5 pr-2 text-white">
                    {data.exact_pmf_reference.completed_days} [exact]
                  </td>
                  <td className="py-1.5 pr-2 text-emerald-300">$0.00</td>
                  <td className="py-1.5 pr-2 text-emerald-300">100.0%</td>
                  <td className="py-1.5 pr-2 text-emerald-300">$0.000</td>
                  <td className="py-1.5 text-slate-200">{data.exact_pmf_reference.median_wave_ms}</td>
                </tr>
                {data.saa_convergence.map((row) => (
                  <tr key={row.n_scenarios}>
                    <td className="py-1.5 pr-2 text-slate-200">S = {row.n_scenarios}</td>
                    <td className="py-1.5 pr-2 text-slate-100">
                      {row.completed_days_mean.toFixed(2)} [{row.completed_days_min}-{row.completed_days_max}]
                    </td>
                    <td className="py-1.5 pr-2 text-amber-300">±${row.paired_loss_std_usd.toFixed(2)}</td>
                    <td className="py-1.5 pr-2 text-sky-300">{row.wave1_rem_sd_agreement_pct.toFixed(1)}%</td>
                    <td className="py-1.5 pr-2 text-slate-300">${row.wave1_mean_true_obj_gap_usd.toFixed(3)}</td>
                    <td className="py-1.5 text-slate-400">{row.explicit_saa_median_wave_ms}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
          <h3 className="mb-2 text-xs font-semibold text-slate-100">
            {zh
              ? "30 种子 Pareto 前沿出现频率（S=128）"
              : "30-Seed Pareto Frontier Appearance Frequency (S=128)"}
          </h3>
          <div className="max-h-60 overflow-auto">
            <table className="w-full text-left text-[11px] tabular-nums">
              <thead className="sticky top-0 bg-slate-950 text-[10px] uppercase text-slate-400">
                <tr>
                  <th scope="col" className="py-1.5 pr-2">Policy</th>
                  <th scope="col" className="py-1.5 pr-2">Pareto Freq</th>
                  <th scope="col" className="py-1.5 pr-2">Days Mean [Range]</th>
                  <th scope="col" className="py-1.5">Paired Loss ± σ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                {data.pareto_stability_30_seeds.map((row) => (
                  <tr
                    key={row.id}
                    className={row.pareto_freq_pct >= 50 ? "bg-emerald-500/8" : ""}
                  >
                    <td className="py-1.5 pr-2 font-sans text-slate-200">{row.id}</td>
                    <td
                      className={`py-1.5 pr-2 font-semibold ${
                        row.pareto_freq_pct >= 50
                          ? "text-emerald-300"
                          : row.pareto_freq_pct > 0
                            ? "text-amber-300"
                            : "text-slate-500"
                      }`}
                    >
                      {row.pareto_count}/30 ({row.pareto_freq_pct.toFixed(1)}%)
                    </td>
                    <td className="py-1.5 pr-2 text-slate-200">
                      {row.completed_days_mean.toFixed(2)} [{row.completed_days_range[0]}-
                      {row.completed_days_range[1]}]
                    </td>
                    <td className="py-1.5 text-slate-300">
                      ${row.paired_loss_mean_usd.toLocaleString(undefined, { minimumFractionDigits: 2 })}{" "}
                      ±${row.paired_loss_std_usd.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
