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
import { CHART_AXIS_TICK, CHART_COLORS, CHART_TOOLTIP_STYLE } from "./chartTheme";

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
    <div className="mt-4 grid grid-cols-1 gap-5 border-t border-[#293B4D] pt-4 xl:grid-cols-2">
      {/* ML Calibration */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-[#ECF2F8]">{t.mlBenchTitle}</h3>
        <div className="table-wrapper-matrix">
          <table className="cc-table cc-num">
            <thead>
              <tr>
                <th scope="col" className="text-left">
                  {t.colModel}
                </th>
                <th scope="col" className="text-right">
                  AUC
                </th>
                <th scope="col" className="text-right">
                  F1
                </th>
                <th scope="col" className="text-right">
                  Brier
                </th>
                <th scope="col" className="text-right">
                  ECE
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#293B4D] font-mono text-xs">
              {(metrics.model_metrics?.models ?? []).map((m) => (
                <tr
                  key={m.model}
                  className={
                    m.model === metrics.model_metrics?.selected_model ? "bg-[#172235]" : ""
                  }
                >
                  <th scope="row" className="px-3 py-2 text-left font-sans font-medium text-[#ECF2F8]">
                    {m.model}
                  </th>
                  <td className="px-3 py-2 text-right text-[#ECF2F8]">{m.roc_auc.toFixed(4)}</td>
                  <td className="px-3 py-2 text-right text-[#ABC0D2]">{m.f1.toFixed(4)}</td>
                  <td className="px-3 py-2 text-right text-[#ABC0D2]">
                    {m.brier_score.toFixed(4)}
                  </td>
                  <td className="px-3 py-2 text-right font-semibold text-[#ECF2F8]">
                    {m.ece.toFixed(4)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="h-48 w-full rounded-lg border border-[#293B4D] bg-[#070C16] p-2">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={calibrationPlotData}>
              <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
              <XAxis dataKey="bin" tick={CHART_AXIS_TICK} />
              <YAxis domain={[0, 1]} tick={CHART_AXIS_TICK} />
              <Tooltip
                cursor={{ stroke: "#68869D", strokeDasharray: "3 3" }}
                {...CHART_TOOLTIP_STYLE}
              />
              <Legend wrapperStyle={{ fontSize: 12, color: CHART_COLORS.tickInk }} />
              <Line
                type="monotone"
                dataKey="ideal"
                name="Perfect Cal."
                stroke="#68869D"
                strokeDasharray="4 4"
                dot={false}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="raw_actual"
                name="XGB Raw"
                stroke={CHART_COLORS.neutralSeries}
                strokeWidth={2}
                connectNulls
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="cal_actual"
                name="XGB Isotonic"
                stroke={CHART_COLORS.accent}
                strokeWidth={2}
                connectNulls
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <p className="text-xs leading-5 text-[#92A8BC]">{metrics.model_metrics?.calibration_note}</p>
      </div>

      {/* 50-Query Segmented RAG Ablation */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#ECF2F8]">{t.ragAblationTitle}</h3>
          <span className="rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5 font-mono text-xs text-[#ABC0D2]">
            {metrics.rag_eval?.embedding_mode}
          </span>
        </div>
        <div className="table-wrapper-matrix">
          <table className="cc-table cc-num">
            <thead>
              <tr>
                <th scope="col" className="text-left">
                  {t.colMode}
                </th>
                <th scope="col" className="text-right">
                  EN (20) R@3
                </th>
                <th scope="col" className="text-right">
                  ZH (15) R@3
                </th>
                <th scope="col" className="text-right">
                  Multi (5) R@3
                </th>
                <th scope="col" className="text-right">
                  Abstain (10)
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#293B4D] font-mono text-xs">
              {Object.entries(metrics.rag_eval?.modes ?? {}).map(([mode, subsets]) => (
                <tr key={mode} className={mode === "hybrid_rrf" ? "bg-[#172235]" : ""}>
                  <th scope="row" className="px-3 py-2 text-left font-sans font-medium text-[#ECF2F8]">
                    {mode}
                  </th>
                  <td className="px-3 py-2 text-right text-[#ECF2F8]">
                    {(subsets.EN_paraphrased?.recall_at_3 ?? 0).toFixed(2)}
                  </td>
                  <td className="px-3 py-2 text-right text-[#ABC0D2]">
                    {(subsets.ZH_crosslingual?.recall_at_3 ?? 0).toFixed(2)}
                  </td>
                  <td className="px-3 py-2 text-right text-[#ABC0D2]">
                    {(subsets.Multi_SOP?.recall_at_3 ?? 0).toFixed(2)}
                  </td>
                  <td className="px-3 py-2 text-right text-[#ECF2F8]">
                    {(subsets.Abstention?.abstention_rate ?? 0).toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="rounded-lg border border-[#293B4D] bg-[#111927] p-3 text-xs leading-5 text-[#ABC0D2]">
          <div className="mb-1 font-mono text-[#ECF2F8]">
            Fixed a priori gates: vec ≥{" "}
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
            <h3 className="text-sm font-semibold text-[#ECF2F8]">
              Propensity Score (IPW) &amp; Doubly-Robust (AIPW) Confounding Audit (n ={" "}
              {metrics.causal_ipw.test_orders_evaluated.toLocaleString()})
            </h3>
            <span className="rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5 font-mono text-xs text-[#ABC0D2]">
              clip_frac={metrics.causal_ipw.propensity_clip_fraction.toFixed(4)}
            </span>
          </div>
          <div className="table-wrapper-matrix">
            <table className="cc-table cc-num">
              <thead>
                <tr>
                  <th scope="col" className="text-left">
                    Transition
                  </th>
                  <th scope="col" className="text-right">
                    Observed Δ
                  </th>
                  <th scope="col" className="text-right">
                    XGB Assoc.
                  </th>
                  <th scope="col" className="text-right">
                    IPW Adjusted
                  </th>
                  <th scope="col" className="text-right">
                    AIPW (95% CI)
                  </th>
                  <th scope="col" className="text-right">
                    max SMD (Pre→Post)
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#293B4D] font-mono text-xs">
                {metrics.causal_ipw.transitions.map((tr) => (
                  <tr key={`${tr.from_mode}-${tr.to_mode}`}>
                    <th scope="row" className="px-3 py-2 text-left font-sans font-medium text-[#ECF2F8]">
                      {tr.from_mode} → {tr.to_mode}
                    </th>
                    <td className="px-3 py-2 text-right text-[#92A8BC]">
                      {(tr.naive_unadjusted_ate * 100).toFixed(1)} pp
                    </td>
                    <td className="px-3 py-2 text-right text-[#ABC0D2]">
                      {(tr.xgb_associational_ate * 100).toFixed(1)} pp
                    </td>
                    <td className="px-3 py-2 text-right text-[#ABC0D2]">
                      {(tr.ipw_adjusted_ate * 100).toFixed(1)} pp
                    </td>
                    <td className="px-3 py-2 text-right font-semibold text-[#ECF2F8]">
                      {(tr.aipw_doubly_robust_ate * 100).toFixed(1)} pp [
                      {(tr.aipw_ci_95[0] * 100).toFixed(1)}, {(tr.aipw_ci_95[1] * 100).toFixed(1)}]
                    </td>
                    <td className="px-3 py-2 text-right text-[#ABC0D2]">
                      {tr.max_smd_before_ipw.toFixed(3)} → {tr.max_smd_after_ipw.toFixed(3)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs leading-5 text-[#92A8BC]">{metrics.causal_ipw.methodology_caveat}</p>
        </div>
      )}
    </div>
  );
}
