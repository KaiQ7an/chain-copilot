import { useMemo } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useI18n } from "../i18n";
import type { MetricsResponse } from "../types";

interface Props {
  metrics: MetricsResponse;
}

export function MethodologyDetailsPanel({ metrics }: Props) {
  const { t } = useI18n();
  const prodModel = metrics.model_metrics?.models.find(
    (m) => m.model === metrics.model_metrics?.selected_model
  );
  const rawXgb = metrics.model_metrics?.models.find((m) => m.model === "XGBoost (Raw)");

  const calibrationPlotData = useMemo(() => {
    if (!rawXgb && !prodModel) return [];
    const bins = new Set<string>();
    rawXgb?.calibration_curve.forEach((p) => bins.add(p.bin));
    prodModel?.calibration_curve.forEach((p) => bins.add(p.bin));
    return Array.from(bins)
      .sort()
      .map((bin) => {
        const r = rawXgb?.calibration_curve.find((p) => p.bin === bin);
        const c = prodModel?.calibration_curve.find((p) => p.bin === bin);
        const center = c?.bin_center ?? r?.bin_center ?? 0.5;
        return {
          bin,
          ideal: center,
          raw_actual: r?.fraction_positive ?? null,
          cal_actual: c?.fraction_positive ?? null,
        };
      });
  }, [rawXgb, prodModel]);

  return (
    <div className="mt-4 grid grid-cols-1 gap-5 border-t border-slate-800/80 pt-4 xl:grid-cols-2">
      {/* ML Calibration */}
      <div className="space-y-3">
        <h3 className="text-xs font-semibold text-slate-200">
          {t.mlBenchTitle}
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th scope="col" className="py-1.5 pr-2">{t.colModel}</th>
                <th scope="col" className="py-1.5 pr-2">AUC</th>
                <th scope="col" className="py-1.5 pr-2">F1</th>
                <th scope="col" className="py-1.5 pr-2">Brier</th>
                <th scope="col" className="py-1.5">ECE</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/50 font-mono text-[11px]">
              {(metrics.model_metrics?.models ?? []).map((m) => (
                <tr key={m.model} className={m.model === metrics.model_metrics?.selected_model ? "bg-sky-500/8" : ""}>
                  <td className="py-1.5 pr-2 font-sans text-slate-200">{m.model}</td>
                  <td className="py-1.5 pr-2 text-slate-100">{m.roc_auc.toFixed(4)}</td>
                  <td className="py-1.5 pr-2 text-slate-300">{m.f1.toFixed(4)}</td>
                  <td className="py-1.5 pr-2 text-emerald-300">{m.brier_score.toFixed(4)}</td>
                  <td className="py-1.5 text-sky-300">{m.ece.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="h-48 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={calibrationPlotData}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
              <XAxis dataKey="bin" tick={{ fill: "#94a3b8", fontSize: 10 }} />
              <YAxis domain={[0, 1]} tick={{ fill: "#94a3b8", fontSize: 10 }} />
              <Tooltip
                cursor={{ stroke: "#64748b", strokeDasharray: "3 3" }}
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#475569",
                  borderRadius: 8,
                  fontSize: 12,
                  color: "#f8fafc",
                }}
                labelStyle={{ color: "#f8fafc", fontWeight: 600, marginBottom: 4 }}
                itemStyle={{ color: "#e2e8f0" }}
              />
              <Legend wrapperStyle={{ fontSize: 10 }} />
              <Line type="monotone" dataKey="ideal" name="Perfect Cal." stroke="#64748b" strokeDasharray="4 4" dot={false} />
              <Line type="monotone" dataKey="raw_actual" name="XGB Raw" stroke="#38bdf8" strokeWidth={2} connectNulls />
              <Line type="monotone" dataKey="cal_actual" name="XGB Isotonic" stroke="#34d399" strokeWidth={2} connectNulls />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <p className="text-[11px] leading-relaxed text-slate-400">
          {metrics.model_metrics?.calibration_note}
        </p>
      </div>

      {/* 50-Query Segmented RAG Ablation */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-slate-200">
            {t.ragAblationTitle}
          </h3>
          <span className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] text-sky-300">
            {metrics.rag_eval?.embedding_mode}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th scope="col" className="py-1.5 pr-2">{t.colMode}</th>
                <th scope="col" className="py-1.5 pr-2">EN (20) R@3</th>
                <th scope="col" className="py-1.5 pr-2">ZH (15) R@3</th>
                <th scope="col" className="py-1.5 pr-2">Multi (5) R@3</th>
                <th scope="col" className="py-1.5">Abstain (10)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/50 font-mono text-[11px]">
              {Object.entries(metrics.rag_eval?.modes ?? {}).map(([mode, subsets]) => (
                <tr key={mode} className={mode === "hybrid_rrf" ? "bg-emerald-500/8" : ""}>
                  <td className="py-1.5 pr-2 font-sans text-slate-200">{mode}</td>
                  <td className="py-1.5 pr-2 text-emerald-300">
                    {(subsets.EN_paraphrased?.recall_at_3 ?? 0).toFixed(2)}
                  </td>
                  <td className="py-1.5 pr-2 text-amber-300">
                    {(subsets.ZH_crosslingual?.recall_at_3 ?? 0).toFixed(2)}
                  </td>
                  <td className="py-1.5 pr-2 text-sky-300">
                    {(subsets.Multi_SOP?.recall_at_3 ?? 0).toFixed(2)}
                  </td>
                  <td className="py-1.5 text-indigo-300">
                    {(subsets.Abstention?.abstention_rate ?? 0).toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-[11px] leading-relaxed text-slate-400">
          <div className="mb-1 font-mono text-slate-300">
            Fixed a priori gates (settings): vec ≥{" "}
            {metrics.rag_eval?.fixed_abstention_thresholds.vector_sim_threshold} · bm25 ≥{" "}
            {metrics.rag_eval?.fixed_abstention_thresholds.bm25_score_threshold}
          </div>
          {metrics.rag_eval?.benchmark_note}
        </div>
      </div>

      {/* Propensity Score / IPW & Doubly-Robust AIPW Confounding Audit */}
      {metrics.causal_ipw && (
        <div className="space-y-3 xl:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold text-slate-200">
              Propensity Score (IPW) &amp; Doubly-Robust (AIPW) Confounding-Adjustment Audit (n ={" "}
              {metrics.causal_ipw.test_orders_evaluated.toLocaleString()})
            </h3>
            <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
              clip_frac={metrics.causal_ipw.propensity_clip_fraction.toFixed(4)}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <tr>
                  <th scope="col" className="py-1.5 pr-2">Transition</th>
                  <th scope="col" className="py-1.5 pr-2">Observed Δ</th>
                  <th scope="col" className="py-1.5 pr-2">XGB Assoc.</th>
                  <th scope="col" className="py-1.5 pr-2">IPW Adjusted</th>
                  <th scope="col" className="py-1.5 pr-2">AIPW (conditional 95% CI)</th>
                  <th scope="col" className="py-1.5">max SMD (Pre→Post)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/50 font-mono text-[11px]">
                {metrics.causal_ipw.transitions.map((tr) => (
                  <tr key={`${tr.from_mode}-${tr.to_mode}`}>
                    <td className="py-1.5 pr-2 font-sans text-slate-200">
                      {tr.from_mode} → {tr.to_mode}
                    </td>
                    <td className="py-1.5 pr-2 text-slate-400">
                      {(tr.naive_unadjusted_ate * 100).toFixed(1)} pp
                    </td>
                    <td className="py-1.5 pr-2 text-sky-300">
                      {(tr.xgb_associational_ate * 100).toFixed(1)} pp
                    </td>
                    <td className="py-1.5 pr-2 text-amber-300">
                      {(tr.ipw_adjusted_ate * 100).toFixed(1)} pp
                    </td>
                    <td className="py-1.5 pr-2 text-emerald-300">
                      {(tr.aipw_doubly_robust_ate * 100).toFixed(1)} pp [{(tr.aipw_ci_95[0] * 100).toFixed(1)},{" "}
                      {(tr.aipw_ci_95[1] * 100).toFixed(1)}]
                    </td>
                    <td className="py-1.5 text-slate-300">
                      {tr.max_smd_before_ipw.toFixed(3)} → {tr.max_smd_after_ipw.toFixed(3)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[11px] leading-relaxed text-slate-400">
            {metrics.causal_ipw.methodology_caveat}
          </p>
        </div>
      )}
    </div>
  );
}
