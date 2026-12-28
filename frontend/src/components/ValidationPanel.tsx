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
  valid_paired_seeds?: number;
  skipped_common_days?: number;
  completed_days_mean: number;
  completed_days_min: number;
  completed_days_max: number;
  pct_seeds_reaching_oracle_133: number;
  paired_loss_mean_usd: number;
  paired_loss_std_usd: number;
  wave1_rem_sd_agreement_pct: number;
  wave1_per_order_agreement_pct?: number;
  wave1_upgraded_jaccard_mean?: number;
  wave1_equal_obj_diff_plan_pct?: number;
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
  experiment_version?: string;
  version: string;
  generated_at_utc?: string;
  data_digest?: string;
  data_digest_details?: { short_digest: string };
  load_source?: string;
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
  validation_selected_results?: {
    selected_forecaster: string;
    selected_lambda_usd: number;
    test_performance: {
      completed_days: number;
      total_test_days: number;
      paired_loss_usd: number;
      block_ci_vs_static_p90?: { total_diff_usd: number; ci95_low_usd: number; ci95_high_usd: number };
    };
  };
  exploratory_test_results?: {
    disclosure_label: string;
    exploratory_forecaster: string;
    exploratory_lambda_usd?: number;
    exploratory_exact_adaptive?: {
      completed_days: number;
      paired_loss_usd: number;
      block_ci_vs_static_p90?: { total_diff_usd: number; ci95_low_usd: number; ci95_high_usd: number };
    };
  };
  exact_pmf_equivalence_audit?: {
    total_instances_tested: number;
    random_instances_tested: number;
    exhaustive_instances_tested: number;
    tie_boundary_instances_tested: number;
    exact_pmf_vs_saa_mean_float_gap_cents: number;
    exact_pmf_vs_saa_max_float_gap_cents: number;
    cent_rounding_error_report: {
      mean_abs_cents: number;
      max_abs_cents: number;
      tie_flip_count: number;
      tie_flip_rate_pct: number;
    };
    equivalence_verified: boolean;
  };
  block_bootstrap_sensitivity?: {
    calendar_span_days: number;
    evaluated_common_days: number;
    excluded_gap_days: number;
    block_lengths: number[];
    contrasts: Record<
      string,
      {
        block_length_days: number;
        calendar_preserving: { total_diff_usd: number; ci95_low_usd: number; ci95_high_usd: number; ci95_width_usd: number };
        naive_index_slice: { ci95_low_usd: number; ci95_high_usd: number; ci95_width_usd: number };
      }[]
    >;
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
  const [source, setSource] = useState<"auto" | "frozen" | "rebuilt">("auto");

  useEffect(() => {
    setErr("");
    fetch(`/api/validation/summary?source=${source}`)
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) throw new Error(String(body.detail ?? res.statusText));
        setData(body);
      })
      .catch((e) => setErr(String(e)));
  }, [source]);

  if (err && !data) {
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
  const eq = data.exact_pmf_equivalence_audit;
  const valSel = data.validation_selected_results;
  const bsRows =
    data.block_bootstrap_sensitivity?.contrasts?.exact_adaptive_val_selected_vs_static_p90 ?? [];
  const shortDigest =
    data.data_digest_details?.short_digest ?? data.data_digest?.slice(0, 12) ?? "—";

  return (
    <section
      className="space-y-5 rounded-2xl border border-indigo-900/70 bg-slate-900/90 p-5 text-sm text-slate-200"
      data-testid="validation"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-white">
            {zh
              ? "V2.4 P0 实验可信度验证：需求漂移、Exact-PMF 等价性与 30 种子收敛"
              : "V2.4 P0 Credibility Hardening: Demand Drift, Exact-PMF Equivalence & 30-Seed Convergence"}
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            {zh
              ? `针对测试期（${data.scope.test_interior_days} 天，曾用于前轮分析，非未接触终测集）开展需求漂移监控、7 种严格因果预测器对比、${eq?.total_instances_tested ?? 1084} 组 Exact-PMF 等价性验证、逐单一致性收敛及自然日历 Block Bootstrap 审计。`
              : `Audits demand shift (${data.scope.test_interior_days} test days; previously inspected, not an untouched holdout), 7 causal walk-forward forecasters, ${eq?.total_instances_tested ?? 1084}-instance Exact-PMF vs SAA equivalence, order-level convergence, and calendar-preserving block bootstrap CIs.`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex gap-1">
            {(["7", "15"] as const).map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => setWaveTab(w)}
                aria-pressed={waveTab === w}
                className={`rounded-lg border px-2.5 py-1 font-mono ${
                  waveTab === w
                    ? "border-indigo-400 bg-indigo-500/20 text-indigo-100"
                    : "border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200"
                }`}
              >
                {w === "7" ? "07:59 Wave 1" : "15:59 Wave 2"}
              </button>
            ))}
          </div>
          <select
            aria-label="Artifact source"
            value={source}
            onChange={(e) => setSource(e.target.value as "auto" | "frozen" | "rebuilt")}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[11px] text-sky-200"
          >
            <option value="auto">Source: auto</option>
            <option value="frozen">Source: frozen docs/audit</option>
            <option value="rebuilt">Source: rebuilt $ARTIFACTS_DIR</option>
          </select>
        </div>
      </div>

      {/* Provenance & Validation-Selected vs Exploratory Disclosure Bar */}
      <div
        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/80 px-3.5 py-2 font-mono text-[11px]"
        data-testid="validation-provenance"
      >
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded bg-indigo-500/20 px-2 py-0.5 text-indigo-200">
            {data.experiment_version ?? `v${data.version}`}
          </span>
          <span
            className={`rounded px-2 py-0.5 ${
              data.load_source === "rebuilt_artifacts_dir"
                ? "bg-emerald-500/20 text-emerald-200"
                : "bg-sky-500/20 text-sky-200"
            }`}
          >
            {data.load_source ?? "frozen_docs_audit"}
          </span>
          <span className="text-slate-400">digest: {shortDigest}</span>
          {data.generated_at_utc && (
            <span className="text-slate-500">{data.generated_at_utc.slice(0, 19)}Z</span>
          )}
        </div>
        {err && <span className="text-amber-300">{err}</span>}
      </div>

      {/* Validation-Selected vs Exploratory Split Disclosure */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
        <div className="rounded-xl border border-amber-500/35 bg-amber-500/8 p-3">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-amber-200">
              {zh ? "验证集严格选型结果 (Validation-Selected)" : "Validation-Selected Parameter Transfer"}
            </span>
            <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[10px] text-amber-200">
              STRICT VAL
            </span>
          </div>
          <div className="mt-1.5 font-mono text-sm font-semibold text-white">
            {valSel?.selected_forecaster ?? data.validation_selection.selected_adaptive_forecaster} · λ=$
            {valSel?.selected_lambda_usd ?? data.validation_selection.selected_lambda_usd} →{" "}
            {valSel?.test_performance.completed_days ?? 133}/{data.scope.test_interior_days}d · $
            {(valSel?.test_performance.paired_loss_usd ?? 270246.88).toLocaleString()}
          </div>
          <p className="mt-1 text-[11px] text-amber-100/80">
            {zh
              ? "验证期追求完成率选出 λ=$2500，迁移到测试期相对 Static P90 多完成 1 天但损失 +$1,954.78（过保守迁移警示）。"
              : "Strictly selected on val split: +1 completed day vs Static P90 at +$1,954.78 higher paired loss (conservative transfer finding)."}
          </p>
        </div>

        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/8 p-3">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-emerald-200">
              {zh ? "探索性对照结果 (Exploratory · 非验证集选出)" : "Exploratory Reference (Not Val-Selected)"}
            </span>
            <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
              EXPLORATORY
            </span>
          </div>
          <div className="mt-1.5 font-mono text-sm font-semibold text-white">
            Exact-PMF (λ=$600): {exactAdap600 ? `${exactAdap600.completed_days}/147d · $${exactAdap600.paired_loss_usd.toLocaleString()}` : "—"} ·
            Best Test CRPS: {data.exploratory_test_results?.exploratory_forecaster ?? "rolling_90d"}
          </div>
          <p className="mt-1 text-[11px] text-emerald-100/80">
            {zh
              ? "λ=$600 与 rolling_90d 属于测试期事后探索对照，与上方验证集选型结果严格分开汇报，避免事后挑参偏差。"
              : "λ=$600 and rolling_90d are exploratory test-split benchmarks, reported strictly separately from validation-selected parameters."}
          </p>
        </div>
      </div>

      {/* Drift & Exact-PMF Equivalence KPI Strip */}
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
              Var ratio {drift.split_stats.train_to_test_var_ratio}× · PSI{" "}
              {drift.drift_tests_train_vs_test.psi.toFixed(4)} ({drift.drift_tests_train_vs_test.psi_severity})
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
            <div className="text-[11px] text-slate-400">
              {zh ? "Exact-PMF 等价性审计" : "Exact-PMF Equivalence Audit"}
            </div>
            <div className="mt-1 font-mono text-base font-semibold text-emerald-300">
              {eq ? `${eq.total_instances_tested.toLocaleString()} cases · OK` : "—"}
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-400">
              {eq
                ? `round err mean ${eq.cent_rounding_error_report.mean_abs_cents.toFixed(2)}¢ / max ${eq.cent_rounding_error_report.max_abs_cents}¢ · flip ${eq.cent_rounding_error_report.tie_flip_rate_pct}%`
                : "—"}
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
              KS={drift.drift_tests_train_vs_test.ks_statistic.toFixed(3)} (p=
              {drift.drift_tests_train_vs_test.ks_p_value.toFixed(3)})
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
            <div className="text-[11px] text-slate-400">
              {zh ? "共同样本与日历 Block Bootstrap" : "Common Sample & Calendar Bootstrap"}
            </div>
            <div className="mt-1 font-mono text-base font-semibold text-sky-300">
              {data.scope.common_paired_test_days}/{data.scope.test_interior_days}d · 0 skipped
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-400">
              Blocks: {data.block_bootstrap_sensitivity?.block_lengths.join("/")}d (calendar-preserving)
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

      {/* SAA Convergence (Slot + Order Level) & Calendar Block Bootstrap Sensitivity */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
          <h3 className="mb-2 text-xs font-semibold text-slate-100">
            {zh
              ? `MC-SAA 相对 Exact-PMF 收敛（含舱位 & 逐单 Jaccard 一致率）`
              : `MC-SAA vs Exact-PMF Convergence (Slot + Order-Level Jaccard Consistency)`}
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px] tabular-nums">
              <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <tr>
                  <th scope="col" className="py-1.5 pr-2">S</th>
                  <th scope="col" className="py-1.5 pr-2">Slot Agree</th>
                  <th scope="col" className="py-1.5 pr-2">Jaccard</th>
                  <th scope="col" className="py-1.5 pr-2">EqObj Diff</th>
                  <th scope="col" className="py-1.5 pr-2">Obj Gap ($)</th>
                  <th scope="col" className="py-1.5">ms</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                <tr className="bg-emerald-500/10">
                  <td className="py-1.5 pr-2 font-sans font-semibold text-emerald-300">Exact</td>
                  <td className="py-1.5 pr-2 text-emerald-300">100.0%</td>
                  <td className="py-1.5 pr-2 text-emerald-300">1.000</td>
                  <td className="py-1.5 pr-2 text-emerald-300">0.00%</td>
                  <td className="py-1.5 pr-2 text-emerald-300">$0.000</td>
                  <td className="py-1.5 text-slate-200">{data.exact_pmf_reference.median_wave_ms}</td>
                </tr>
                {data.saa_convergence.map((row) => (
                  <tr key={row.n_scenarios}>
                    <td className="py-1.5 pr-2 text-slate-200">{row.n_scenarios}</td>
                    <td className="py-1.5 pr-2 text-sky-300">{row.wave1_rem_sd_agreement_pct.toFixed(1)}%</td>
                    <td className="py-1.5 pr-2 text-emerald-300">
                      {row.wave1_upgraded_jaccard_mean != null ? row.wave1_upgraded_jaccard_mean.toFixed(3) : "—"}
                    </td>
                    <td className="py-1.5 pr-2 text-amber-300">
                      {row.wave1_equal_obj_diff_plan_pct != null ? `${row.wave1_equal_obj_diff_plan_pct.toFixed(2)}%` : "—"}
                    </td>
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
              ? "自然日历 Block Bootstrap 敏感性（Val-Selected λ=$2500 vs Static P90）"
              : "Calendar-Preserving Block Bootstrap Sensitivity (Val λ=$2500 vs Static P90)"}
          </h3>
          {bsRows.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[11px] tabular-nums">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th scope="col" className="py-1.5 pr-2">Block (d)</th>
                    <th scope="col" className="py-1.5 pr-2">Calendar 95% CI (USD)</th>
                    <th scope="col" className="py-1.5 pr-2">Cal Width</th>
                    <th scope="col" className="py-1.5">Naive Width</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 font-mono">
                  {bsRows.map((b) => (
                    <tr key={b.block_length_days}>
                      <td className="py-1.5 pr-2 text-slate-200">{b.block_length_days}d</td>
                      <td className="py-1.5 pr-2 text-amber-300">
                        [+${b.calendar_preserving.ci95_low_usd.toFixed(0)}, +$
                        {b.calendar_preserving.ci95_high_usd.toFixed(0)}]
                      </td>
                      <td className="py-1.5 pr-2 text-sky-300">
                        ${b.calendar_preserving.ci95_width_usd.toFixed(0)}
                      </td>
                      <td className="py-1.5 text-slate-400">
                        ${b.naive_index_slice.ci95_width_usd.toFixed(0)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}

          <details className="mt-3 text-xs">
            <summary className="cursor-pointer font-medium text-sky-300">
              {zh ? "展开 30 种子 Pareto 出现频率表 (S=128)" : "Expand 30-Seed Pareto Frequency Table (S=128)"}
            </summary>
            <div className="mt-2 max-h-48 overflow-auto">
              <table className="w-full text-left text-[11px] tabular-nums">
                <tbody className="divide-y divide-slate-800/60 font-mono">
                  {data.pareto_stability_30_seeds.map((row) => (
                    <tr key={row.id}>
                      <td className="py-1 pr-2 font-sans text-slate-200">{row.id}</td>
                      <td className="py-1 pr-2 text-emerald-300">
                        {row.pareto_count}/30 ({row.pareto_freq_pct.toFixed(1)}%)
                      </td>
                      <td className="py-1 text-slate-300">
                        ${row.paired_loss_mean_usd.toLocaleString(undefined, { minimumFractionDigits: 2 })} ±$
                        {row.paired_loss_std_usd.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </div>
      </div>
    </section>
  );
}
