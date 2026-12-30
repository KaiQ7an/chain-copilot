import { Suspense, lazy, useEffect, useId, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Cpu,
  Download,
  FileText,
  UserCheck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, sanitizeCaughtError } from "../api";
import {
  CHART_AXIS_TICK,
  CHART_COLORS,
  CHART_TOOLTIP_STYLE,
} from "../components/chartTheme";
import { Review, usd } from "../components/Review";
import {
  FieldControl,
  Panel,
  PanelFallback,
  PanelSkeleton,
  sliderStyle,
} from "../components/ui";
import { useI18n } from "../i18n";
import type { BatchOptimizeResponse, MetricsResponse, OrderRecord } from "../types";

const Dispatch = lazy(() =>
  import("../components/Dispatch").then((m) => ({ default: m.Dispatch }))
);

interface Props {
  metrics: MetricsResponse;
  customOrders: OrderRecord[] | null;
  customFilename: string | null;
}

const PENALTY_OPTIONS = [0.05, 0.15, 0.3];

export function DecisionOptimizerPage({ metrics, customOrders, customFilename }: Props) {
  const { t, lang, tx } = useI18n();
  const zh = lang.startsWith("zh");
  const batchSizeId = useId();
  const budgetId = useId();
  const penaltyId = useId();

  const requestId = useRef(0);
  const [replayDay, setReplayDay] = useState("");
  const [batchSize, setBatchSize] = useState(30);
  const [totalBudget, setTotalBudget] = useState(250);
  const [penaltyMult, setPenaltyMult] = useState(0.15);
  const [selectionStrategy, setSelectionStrategy] = useState<"top_risk" | "mixed_tier_high_risk">(
    "top_risk"
  );
  const [sameDayCutoff, setSameDayCutoff] = useState(14);
  const [marketExpressCap, setMarketExpressCap] = useState(3);
  const [capOverrides, setCapOverrides] = useState<Record<string, number>>(() => {
    const out: Record<string, number> = {};
    for (const opt of metrics.shipping_options) {
      out[opt.shipping_mode] = opt.daily_capacity;
    }
    return out;
  });
  const [optResult, setOptResult] = useState<BatchOptimizeResponse | null>(null);
  const [optLoading, setOptLoading] = useState(false);
  const [optError, setOptError] = useState<string | null>(null);
  const [isDirty, setIsDirty] = useState(false);

  const isFallbackData = metrics.data_prep_report?.data_source !== "kaggle_dataco_real_csv";

  const runBatchOptimization = async (
    nextBatch = batchSize,
    nextBudget = totalBudget,
    nextMult = penaltyMult,
    nextCaps = capOverrides,
    nextStrategy = selectionStrategy,
    nextCutoff = sameDayCutoff,
    nextMarketCap = marketExpressCap,
    nextCustomOrders = customOrders,
    day = replayDay
  ) => {
    const token = ++requestId.current;
    setOptResult(null);
    setOptLoading(true);
    setOptError(null);
    setIsDirty(false);
    try {
      const res = await api.optimizeBatch({
        batch_size: nextCustomOrders ? Math.min(nextBatch, nextCustomOrders.length) : nextBatch,
        total_budget: nextBudget,
        penalty_multiplier: nextMult,
        selection_strategy: nextStrategy,
        capacity_overrides: nextCaps,
        enable_operational_constraints: true,
        same_day_cutoff_hour: nextCutoff,
        market_express_cap: nextMarketCap,
        replay_day: nextCustomOrders ? undefined : day || undefined,
        custom_orders: nextCustomOrders ?? undefined,
        include_sensitivity: true,
      });
      if (token === requestId.current) setOptResult(res);
    } catch (err) {
      if (token === requestId.current) {
        setOptError(sanitizeCaughtError(err, lang));
      }
    } finally {
      if (token === requestId.current) setOptLoading(false);
    }
  };

  useEffect(() => {
    void runBatchOptimization();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [customOrders]);

  const triggerDownload = (filename: string, content: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportDispatchCsv = () => {
    if (!optResult?.allocations?.length) return;
    const header = [
      "order_id",
      "market",
      "order_region",
      "sales_usd",
      "current_mode",
      "recommended_mode",
      "greedy_mode",
      "scenario_only",
      "upgraded",
      "upgrade_cost_usd",
      "baseline_calibrated_prob",
      "new_calibrated_prob",
      "expected_loss_reduction_usd",
    ];
    const lines = [
      header.join(","),
      ...optResult.allocations.map((a) =>
        [
          a.order_id,
          `"${a.market}"`,
          `"${a.order_region}"`,
          a.sales_usd,
          `"${a.current_mode}"`,
          `"${a.recommended_mode}"`,
          a.greedy_mode,
          true,
          a.upgraded,
          a.upgrade_cost_usd,
          a.baseline_calibrated_prob,
          a.new_calibrated_prob,
          a.expected_loss_reduction_usd,
        ].join(",")
      ),
    ];
    triggerDownload("chaincopilot_dispatch_plan.csv", lines.join("\n"), "text/csv;charset=utf-8");
  };

  const exportExecutiveBrief = () => {
    if (!optResult || !optResult.cp_sat) return;
    const upgradedRows = optResult.allocations.filter((a) => a.upgraded);
    const md = [
      `# ChainCopilot Executive Fulfillment Decision Brief`,
      `- **Generated**: ${new Date().toISOString()}`,
      `- **Dataset**: ${customFilename ? `Custom CSV (${customFilename}, ${customOrders?.length ?? 0} orders)` : metrics.data_prep_report?.data_source}`,
      `- **Batch**: ${optResult.replay_day ?? "Selected cohort"} · ${optResult.batch_size} orders`,
      `- **Constraints Enforced**: ${optResult.constraints.constraint_families_count ?? 4} families (Shared Tier Cap · Global Budget $${optResult.constraints.total_budget_usd} · Same-Day Cut-Off hour ≤ ${optResult.constraints.cutoff_hours?.["Same Day"]} · Regional Hub Cap ${optResult.constraints.market_express_cap}/Market)`,
      `- **Cut-Off Blocked Candidates**: ${optResult.constraints.cutoff_blocked_candidates ?? 0}`,
      ``,
      `Scenario only. No savings verified. Baseline feasible: ${optResult.baseline.feasible}. Penalty = sales × ${optResult.constraints.penalty_multiplier}.`,
      `## Optimization Summary (CP-SAT vs Baselines)`,
      `| Strategy | Upgraded Orders | Upgrade Spend | Modeled difference vs keep |`,
      `| :--- | :---: | :---: | :---: |`,
      `| **CP-SAT ${optResult.status}** | ${optResult.cp_sat.upgraded_orders} (${optResult.cp_sat.reroute_rate_pct}%) | $${optResult.cp_sat.total_upgrade_cost_usd.toFixed(2)} | **$${optResult.cp_sat.expected_savings_usd.toFixed(2)}** |`,
      !optResult.bang_for_buck_greedy?.feasible
        ? "| bang_for_buck_greedy | Invalid | — | — |"
        : `| Bang-for-Buck Greedy | ${optResult.bang_for_buck_greedy?.upgraded_orders ?? 0} | $${optResult.bang_for_buck_greedy?.total_upgrade_cost_usd.toFixed(2) ?? "0.00"} | $${optResult.bang_for_buck_greedy?.expected_savings_usd.toFixed(2) ?? "0.00"} |`,
      !optResult.risk_first_greedy?.feasible
        ? "| risk_first_greedy | Invalid | — | — |"
        : `| Risk-First Greedy | ${optResult.risk_first_greedy?.upgraded_orders ?? 0} | $${optResult.risk_first_greedy?.total_upgrade_cost_usd.toFixed(2) ?? "0.00"} | $${optResult.risk_first_greedy?.expected_savings_usd.toFixed(2) ?? "0.00"} |`,
      ``,
      `## Proposed changes for manual review (${upgradedRows.length} Orders)`,
      `| Order ID | Market | Transition | Cost | Calibrated Prob Shift | Net Savings |`,
      `| :--- | :--- | :--- | :---: | :---: | :---: |`,
      ...upgradedRows.map(
        (a) =>
          `| ${a.order_id} | ${a.market} | ${a.current_mode} → ${a.recommended_mode} | +$${a.upgrade_cost_usd.toFixed(2)} | ${(a.baseline_calibrated_prob * 100).toFixed(1)}% → ${(a.new_calibrated_prob * 100).toFixed(1)}% | +$${a.expected_loss_reduction_usd.toFixed(2)} |`
      ),
    ].join("\n");
    triggerDownload("chaincopilot_executive_brief.md", md, "text/markdown;charset=utf-8");
  };

  const optimizerChartData = useMemo(() => {
    if (!optResult || optResult.status === "INFEASIBLE" || !optResult.cp_sat) return [];
    return [
      {
        strategy: "CP-SAT",
        savings: Number(optResult.cp_sat.expected_savings_usd.toFixed(2)),
        cost: Number(optResult.cp_sat.total_upgrade_cost_usd.toFixed(2)),
      },
      {
        strategy: tx("Bang-for-Buck", "性价比优先", "性價比優先"),
        savings: Number((optResult.bang_for_buck_greedy?.expected_savings_usd ?? 0).toFixed(2)),
        cost: Number((optResult.bang_for_buck_greedy?.total_upgrade_cost_usd ?? 0).toFixed(2)),
      },
      {
        strategy: tx("Risk-First", "风险优先", "風險優先"),
        savings: Number((optResult.risk_first_greedy?.expected_savings_usd ?? 0).toFixed(2)),
        cost: Number((optResult.risk_first_greedy?.total_upgrade_cost_usd ?? 0).toFixed(2)),
      },
    ].filter(
      (_, i) =>
        [true, optResult.bang_for_buck_greedy?.feasible, optResult.risk_first_greedy?.feasible][i]
    );
  }, [optResult, tx]);

  const activeScopeLabel = customOrders
    ? `CSV (${customFilename})`
    : replayDay
      ? `${tx("Replay day", "历史回放日", "歷史回放日")} ${replayDay}`
      : isFallbackData
        ? tx("Offline fixture cohort", "同构离线样本队列", "同構離線樣本佇列")
        : tx("Public DataCo cohort", "公开 DataCo 高风险队列", "公開 DataCo 高風險佇列");

  return (
    <div className="space-y-6">
      {/* Multi-Order Batch CP-SAT Optimizer */}
      <Panel
        title={t.batchTitle}
        subtitle={t.batchSubtitle}
        right={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!optResult?.allocations?.length}
              onClick={exportDispatchCsv}
              className="cc-btn-secondary"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t.exportDispatchBtn}</span>
            </button>
            <button
              type="button"
              disabled={!optResult?.cp_sat}
              onClick={exportExecutiveBrief}
              className="cc-btn-secondary"
            >
              <FileText className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t.exportBriefBtn}</span>
            </button>
            <button
              type="button"
              disabled={optLoading}
              onClick={() => void runBatchOptimization()}
              className="cc-btn-primary"
            >
              <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{optLoading ? t.solvingBtn : t.runCpsatBtn}</span>
            </button>
          </div>
        }
      >
        {/* Batch Scope & Human Approval Notice */}
        <div className="mb-4 flex flex-wrap items-center justify-between gap-4 rounded-lg border border-divider bg-field px-3.5 py-2.5 text-xs lg:flex-nowrap">
          <div className="min-w-0 flex-1 text-secondary">
            <strong className="text-ink">{activeScopeLabel}</strong> —{" "}
            {tx(
              "One slot per order scenario with illustrative rates (no DSV internal data). Batch output reflects the selected cohort or replay day.",
              "按一单一舱位情景模拟，示例费用与运力与 DSV 内部数据无关。批量结果由队列/回放日决定。",
              "按一單一艙位情景模擬，示例費用與運力與 DSV 內部資料無關。批次結果由佇列／回放日決定。"
            )}
          </div>
          <span className="inline-flex max-w-full items-center gap-2 rounded border border-warning bg-warning-bg px-2.5 py-1 text-xs font-medium text-warning sm:whitespace-nowrap">
            <UserCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {tx(
              "Human Sign-Off Required · Zero Auto-Booking",
              "人工审批边界 · 严禁自动订舱",
              "人工審批邊界 · 嚴禁自動訂艙"
            )}
          </span>
        </div>

        {/* 3-Column Grouped Controls */}
        <div className="mb-5 grid grid-cols-1 gap-4 rounded-lg border border-divider bg-field p-4 lg:grid-cols-3">
          {/* Group 1: Cohort / Replay Day & Regime Presets */}
          <div className="space-y-3">
            <div className="text-xs font-semibold text-ink">
              {tx(
                "1. Cohort, Replay Day & Presets",
                "1. 批次范围与情景预设",
                "1. 批次範圍與情景預設"
              )}
            </div>
            {!customOrders && !isFallbackData && (
              <div className="flex flex-wrap gap-2">
                {["", "2017-09-11", "2017-09-26"].map((day, i) => (
                  <button
                    key={day}
                    type="button"
                    data-testid={`day-${i}`}
                    disabled={optLoading}
                    aria-pressed={replayDay === day}
                    onClick={() => {
                      setReplayDay(day);
                      void runBatchOptimization(
                        batchSize,
                        totalBudget,
                        penaltyMult,
                        capOverrides,
                        selectionStrategy,
                        sameDayCutoff,
                        marketExpressCap,
                        null,
                        day
                      );
                    }}
                    className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                      replayDay === day
                        ? "border-accent bg-raised text-ink"
                        : "border-divider bg-surface text-secondary hover:border-control-line"
                    }`}
                  >
                    {day || tx("Selected cohort", "自选批次", "自選批次")}
                  </button>
                ))}
              </div>
            )}

            <div
              style={{ display: replayDay || customOrders ? "none" : undefined }}
              className="space-y-2 pt-1"
            >
              <div className="text-xs text-muted">{t.regimeBoundaryLabel}</div>
              <div className="flex flex-col gap-2">
                <button
                  type="button"
                  aria-pressed={selectionStrategy === "top_risk"}
                  onClick={() => {
                    setSelectionStrategy("top_risk");
                    setBatchSize(30);
                    setTotalBudget(250);
                    setPenaltyMult(0.15);
                    void runBatchOptimization(30, 250, 0.15, capOverrides, "top_risk");
                  }}
                  className={`rounded-lg border px-2.5 py-1.5 text-left text-xs font-medium transition-colors ${
                    selectionStrategy === "top_risk"
                      ? "border-accent bg-raised text-ink"
                      : "border-divider bg-surface text-secondary hover:border-control-line"
                  }`}
                >
                  {t.presetTopRisk}
                </button>
                <button
                  type="button"
                  aria-pressed={selectionStrategy === "mixed_tier_high_risk"}
                  onClick={() => {
                    setSelectionStrategy("mixed_tier_high_risk");
                    setBatchSize(30);
                    setTotalBudget(110);
                    setPenaltyMult(0.3);
                    void runBatchOptimization(30, 110, 0.3, capOverrides, "mixed_tier_high_risk");
                  }}
                  className={`rounded-lg border px-2.5 py-1.5 text-left text-xs font-medium transition-colors ${
                    selectionStrategy === "mixed_tier_high_risk"
                      ? "border-accent bg-raised text-ink"
                      : "border-divider bg-surface text-secondary hover:border-control-line"
                  }`}
                >
                  {t.presetMixedTier}
                </button>
              </div>
            </div>
          </div>

          {/* Group 2: Scale, Budget & SLA Penalty */}
          <div className="space-y-3 border-t border-divider pt-3 lg:border-l lg:border-t-0 lg:pl-4 lg:pt-0">
            <div className="text-xs font-semibold text-ink">
              {tx(
                "2. Batch Scale, Budget & Penalty",
                "2. 规模、预算与违约系数",
                "2. 規模、預算與違約係數"
              )}
            </div>
            <FieldControl
              id={batchSizeId}
              label={t.batchSizeLabel}
              hint={String(replayDay ? (optResult?.batch_size ?? "…") : batchSize)}
            >
              <input
                id={batchSizeId}
                type="range"
                min={10}
                max={50}
                step={5}
                value={batchSize}
                style={sliderStyle(batchSize, 10, 50)}
                disabled={!!replayDay}
                onChange={(e) => {
                  setBatchSize(Number(e.target.value));
                  setIsDirty(true);
                }}
                className="cc-slider"
              />
            </FieldControl>

            <FieldControl id={budgetId} label={t.budgetLabel} hint={`$${totalBudget}`}>
              <input
                id={budgetId}
                type="range"
                min={0}
                max={600}
                step={10}
                value={totalBudget}
                style={sliderStyle(totalBudget, 0, 600)}
                onChange={(e) => {
                  setTotalBudget(Number(e.target.value));
                  setIsDirty(true);
                }}
                className="cc-slider"
              />
            </FieldControl>

            <FieldControl id={penaltyId} label={t.penaltyLabel}>
              <select
                id={penaltyId}
                value={penaltyMult}
                onChange={(e) => {
                  setPenaltyMult(Number(e.target.value));
                  setIsDirty(true);
                }}
                className="cc-control w-full"
              >
                {PENALTY_OPTIONS.map((m) => (
                  <option key={m} value={m}>
                    {m.toFixed(2)}× (
                    {m === 0.05 ? t.penaltyOptLow : m === 0.15 ? t.penaltyOptBase : t.penaltyOptHigh}
                    )
                  </option>
                ))}
              </select>
            </FieldControl>
          </div>

          {/* Group 3: Shared Capacities & Hard Constraints (Expandable Details) */}
          <div className="space-y-3 border-t border-divider pt-3 lg:border-l lg:border-t-0 lg:pl-4 lg:pt-0">
            <div className="text-xs font-semibold text-ink">
              {tx(
                "3. Capacity & Cut-Off Constraints",
                "3. 运力与截单硬性约束",
                "3. 運力與截單硬性約束"
              )}
            </div>
            <div className="grid grid-cols-2 gap-2">
              <FieldControl
                id="cutoff-hour-input"
                label={tx("Same-Day Cut-Off (h)", "当日达截单 (h)", "當日達截單 (h)")}
              >
                <input
                  id="cutoff-hour-input"
                  type="number"
                  min={0}
                  max={23}
                  value={sameDayCutoff}
                  onChange={(e) => {
                    setSameDayCutoff(Math.max(0, Math.min(23, Number(e.target.value))));
                    setIsDirty(true);
                  }}
                  className="cc-control w-full font-mono"
                />
              </FieldControl>
              <FieldControl
                id="market-cap-input"
                label={tx("Hub Express Cap", "区域快运上限", "區域快運上限")}
              >
                <input
                  id="market-cap-input"
                  type="number"
                  min={0}
                  max={30}
                  value={marketExpressCap}
                  onChange={(e) => {
                    setMarketExpressCap(Math.max(0, Number(e.target.value)));
                    setIsDirty(true);
                  }}
                  className="cc-control w-full font-mono"
                />
              </FieldControl>
            </div>

            <details className="cc-details rounded-lg border border-divider bg-surface p-2.5 text-xs">
              <summary className="font-medium text-secondary hover:text-ink">
                {tx(
                  "Edit Shared Daily Tier Capacities",
                  "编辑每日共享档位运力上限",
                  "編輯每日共享檔位運力上限"
                )}
              </summary>
              <div className="mt-2.5 grid grid-cols-2 gap-2 border-t border-divider pt-2.5">
                {metrics.shipping_options.map((opt) => {
                  const inputId = `cap-${opt.shipping_mode.replace(/\s+/g, "-")}`;
                  return (
                    <FieldControl key={opt.shipping_mode} id={inputId} label={opt.shipping_mode}>
                      <input
                        id={inputId}
                        type="number"
                        min={0}
                        max={100}
                        value={capOverrides[opt.shipping_mode] ?? opt.daily_capacity}
                        onChange={(e) => {
                          setCapOverrides((prev) => ({
                            ...prev,
                            [opt.shipping_mode]: Math.max(0, Number(e.target.value)),
                          }));
                          setIsDirty(true);
                        }}
                        className="cc-control w-full !min-h-[2rem] font-mono !text-xs"
                      />
                    </FieldControl>
                  );
                })}
              </div>
            </details>

            {optResult?.constraints && (
              <div className="font-mono text-xs text-muted">
                {t.activeConstraintsLine(
                  optResult.constraints.constraint_families_count ?? 4,
                  optResult.constraints.cutoff_blocked_candidates ?? 0
                )}
              </div>
            )}
          </div>
        </div>

        {/* Pending Recompute Notice when Parameters Edited */}
        {isDirty && optResult && !optLoading && (
          <div
            role="status"
            className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning bg-warning-bg px-3.5 py-2.5 text-xs text-ink"
          >
            <span>
              {tx(
                "Parameters edited — results below reflect the previous run (pending re-run). Click Run CP-SAT Solver to update.",
                "参数已修改，下方仍展示上一轮求解结果（待重算）。请点击「运行 CP-SAT 求解」刷新。",
                "參數已修改，下方仍顯示上一輪求解結果（待重算）。請點擊「執行 CP-SAT 求解」更新。"
              )}
            </span>
            <button
              type="button"
              onClick={() => void runBatchOptimization()}
              className="cc-btn-primary !min-h-[2rem] !px-3 !py-1 !text-xs"
            >
              {t.runCpsatBtn}
            </button>
          </div>
        )}

        {optError && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-danger bg-danger-bg p-3 text-xs text-ink"
          >
            {optError}
          </div>
        )}

        {/* Equal-Height Skeleton While Solving (no layout collapse or faded stale cards) */}
        {optLoading ? (
          <PanelSkeleton
            label={tx(
              "Solving exact OR-Tools CP-SAT batch allocation…",
              "正在运行 OR-Tools CP-SAT 整数求解…",
              "正在執行 OR-Tools CP-SAT 整數求解…"
            )}
            minHeightClass="min-h-[340px]"
            rows={5}
          />
        ) : optResult ? (
          <div className="space-y-4">
            {/* Infeasible Conflict Diagnosis First */}
            {!optResult.cp_sat && (
              <div
                role="alert"
                className="rounded-lg border border-danger/40 bg-danger-bg p-4 text-xs text-ink"
              >
                <div className="mb-1.5 flex items-center gap-2 font-semibold text-danger">
                  <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    CP-SAT Status: {optResult.status} ({optResult.solver_metadata.solve_time_ms} ms)
                  </span>
                </div>
                <ul className="list-disc space-y-1 pl-5 text-ink">
                  {optResult.conflict_diagnosis.map((c, i) => (
                    <li key={i}>{c}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Authoritative Run Review & Strategy Comparison Table (data-testid="review") */}
            <Review r={optResult} zh={zh} />

            {/* Distinct Visuals Below Review (No Duplicate 3-Card Repetition) */}
            {optResult.cp_sat && (
              <>
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-lg border border-divider bg-field p-4">
                    <h3 className="mb-2 text-xs font-semibold text-ink">
                      {t.savingsChartTitle}
                    </h3>
                    <div className="h-56 w-full rounded-lg bg-plot p-2">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={optimizerChartData}
                          margin={{ top: 18, right: 12, left: 0, bottom: 4 }}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
                          <XAxis dataKey="strategy" interval={0} tick={CHART_AXIS_TICK} />
                          <YAxis tick={CHART_AXIS_TICK} />
                          <Tooltip
                            cursor={{ fill: "rgba(29, 78, 216, 0.06)" }}
                            {...CHART_TOOLTIP_STYLE}
                          />
                          <Legend wrapperStyle={{ fontSize: 12, color: CHART_COLORS.tickInk }} />
                          <Bar
                            dataKey="savings"
                            name={t.barSavingsName}
                            fill={CHART_COLORS.accent}
                            radius={[3, 3, 0, 0]}
                            isAnimationActive={false}
                          >
                            <LabelList
                              dataKey="savings"
                              position="top"
                              fill={CHART_COLORS.tickInk}
                              fontSize={12}
                              formatter={(v: number) => `$${v}`}
                            />
                          </Bar>
                          <Bar
                            dataKey="cost"
                            name={t.barSpendName}
                            fill={CHART_COLORS.neutralSeries}
                            radius={[3, 3, 0, 0]}
                            isAnimationActive={false}
                          >
                            <LabelList
                              dataKey="cost"
                              position="top"
                              fill={CHART_COLORS.tick}
                              fontSize={12}
                              formatter={(v: number) => `$${v}`}
                            />
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="rounded-lg border border-divider bg-field p-4">
                    <h3 className="mb-2 text-xs font-semibold text-ink">
                      {t.sensitivityTitle}
                    </h3>
                    <div className="table-wrapper-matrix">
                      <table className="cc-table cc-num">
                        <thead>
                          <tr>
                            <th scope="col" className="text-left">
                              {t.colPenaltyMult}
                            </th>
                            <th scope="col" className="text-right">
                              CP-SAT
                            </th>
                            <th scope="col" className="text-right">
                              {tx("Bang-for-Buck", "性价比优先", "性價比優先")}
                            </th>
                            <th scope="col" className="text-right">
                              {t.colGain}
                            </th>
                            <th scope="col" className="text-right">
                              {t.colReroute}
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-divider font-mono text-xs">
                          {(
                            optResult.sensitivity?.scenarios ??
                            metrics.optimizer_sensitivity?.scenarios ??
                            []
                          ).map((s) => (
                            <tr key={s.penalty_multiplier}>
                              <th scope="row" className="px-3 py-2 text-left text-ink">
                                {s.penalty_multiplier.toFixed(2)}×
                              </th>
                              <td className="px-3 py-2 text-right font-semibold text-ink">
                                ${s.cp_sat_savings_usd?.toFixed(2) ?? "—"}
                              </td>
                              <td className="px-3 py-2 text-right text-secondary">
                                ${s.bang_for_buck_savings_usd?.toFixed(2) ?? "—"}
                              </td>
                              <td className="px-3 py-2 text-right text-success">
                                {usd(s.cp_sat_gain_over_strong_greedy_usd)}
                              </td>
                              <td className="px-3 py-2 text-right text-secondary">
                                {s.cp_sat_reroute_rate_pct ?? 0}%
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="mt-2.5 text-xs leading-5 text-muted">
                      {tx("Integer scaling", "整数缩放", "整數縮放", "整数換算", "Escala entera")} ·{" "}
                      <code className="font-mono text-secondary">
                        COST_SCALE = {optResult.solver_metadata.cost_scale}
                      </code>{" "}
                      {tx("(exact USD cents). Keeping the current plan costs $0, so a $0 budget is valid.", "精确到美分。保留原方案成本为零，允许零预算。", "精確至美分。保留原方案成本為零，允許零預算。", "米セント単位。現状維持は無料のため予算ゼロも有効です。", "En centavos. Mantener el plan no cuesta nada y admite un presupuesto de cero.")}
                    </p>
                  </div>
                </div>

                {optResult.allocations.some((a) => a.upgraded) && (
                  <details className="cc-details rounded-lg border border-divider bg-field px-4 py-3 text-xs">
                    <summary className="font-semibold text-ink">
                      {t.viewAllocations(optResult.cp_sat.upgraded_orders)}
                    </summary>
                    <div className="mt-3 table-wrapper-matrix">
                      <table className="cc-table cc-num">
                        <thead>
                          <tr>
                            <th scope="col" className="text-left">
                              {t.colOrder}
                            </th>
                            <th scope="col" className="text-left">
                              {t.colTransition}
                            </th>
                            <th scope="col" className="text-right">
                              {t.colCost}
                            </th>
                            <th scope="col" className="text-right">
                              {t.colProbShift}
                            </th>
                            <th scope="col" className="text-right">
                              {t.colNetSaving}
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-divider font-mono text-xs">
                          {optResult.allocations
                            .filter((a) => a.upgraded)
                            .map((a) => (
                              <tr key={a.order_id}>
                                <th scope="row" className="px-3 py-2 text-left text-ink">
                                  {a.order_id}
                                </th>
                                <td className="px-3 py-2 text-left text-secondary">
                                  {a.current_mode} →{" "}
                                  <span className="font-medium text-ink">
                                    {a.recommended_mode}
                                  </span>
                                </td>
                                <td className="px-3 py-2 text-right text-secondary">
                                  +${a.upgrade_cost_usd.toFixed(2)}
                                </td>
                                <td className="px-3 py-2 text-right text-secondary">
                                  {(a.baseline_calibrated_prob * 100).toFixed(1)}% →{" "}
                                  {(a.new_calibrated_prob * 100).toFixed(1)}%
                                </td>
                                <td className="px-3 py-2 text-right font-semibold text-success">
                                  ${a.expected_loss_reduction_usd.toFixed(2)}
                                </td>
                              </tr>
                            ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                )}
              </>
            )}
          </div>
        ) : null}
      </Panel>

      {/* Shift-Level Dispatch Replay */}
      {!customOrders && !isFallbackData && (
        <Suspense
          fallback={
            <PanelFallback
              label={tx(
                "Loading shift planning module…",
                "正在加载分班订舱模块…",
                "正在載入分班訂艙模組…"
              )}
              minHeightClass="min-h-[160px]"
            />
          }
        >
          <Dispatch zh={zh} />
        </Suspense>
      )}
    </div>
  );
}
