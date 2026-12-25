import { Fragment, useEffect, useId, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Cpu,
  Gauge,
  Info,
  Search,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import { KpiCard, Panel, RiskBadge, sliderStyle } from "../components/ui";
import type {
  BatchOptimizeResponse,
  MetricsResponse,
  OrderInspectResponse,
  OrderRecord,
  RiskLevel,
} from "../types";

interface Props {
  metrics: MetricsResponse;
  orders: OrderRecord[];
  selectedOrderId: string;
  onSelectOrder: (id: string) => void;
  onOpenCopilot: (orderId: string) => void;
}

const PENALTY_OPTIONS = [0.05, 0.15, 0.3];

export function RiskBatchPage({
  metrics,
  orders,
  selectedOrderId,
  onSelectOrder,
  onOpenCopilot,
}: Props) {
  const tableCaptionId = useId();
  const searchId = useId();
  const riskFilterId = useId();
  const batchSizeId = useId();
  const budgetId = useId();
  const penaltyId = useId();

  // Order table filter & inline expansion state
  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState<"ALL" | RiskLevel>("ALL");
  const [expandedOrderId, setExpandedOrderId] = useState<string | null>(
    selectedOrderId || (orders[0]?.order_id ?? null)
  );
  const [inspectCache, setInspectCache] = useState<Record<string, OrderInspectResponse>>({});
  const [inspectLoading, setInspectLoading] = useState(false);

  // Batch CP-SAT simulator state
  const [batchSize, setBatchSize] = useState(30);
  const [totalBudget, setTotalBudget] = useState(250);
  const [penaltyMult, setPenaltyMult] = useState(0.15);
  const [selectionStrategy, setSelectionStrategy] = useState<"top_risk" | "mixed_tier_high_risk">(
    "top_risk"
  );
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

  // Load inline inspection when expanded row changes
  useEffect(() => {
    if (!expandedOrderId || inspectCache[expandedOrderId]) return;
    let active = true;
    setInspectLoading(true);
    api
      .inspectOrder(expandedOrderId)
      .then((res) => {
        if (active) {
          setInspectCache((prev) => ({ ...prev, [expandedOrderId]: res }));
        }
      })
      .catch(() => {})
      .finally(() => {
        if (active) setInspectLoading(false);
      });
    return () => {
      active = false;
    };
  }, [expandedOrderId, inspectCache]);

  // Run initial batch CP-SAT on mount
  const runBatchOptimization = async (
    nextBatch = batchSize,
    nextBudget = totalBudget,
    nextMult = penaltyMult,
    nextCaps = capOverrides,
    nextStrategy = selectionStrategy
  ) => {
    setOptLoading(true);
    setOptError(null);
    try {
      const res = await api.optimizeBatch({
        batch_size: nextBatch,
        total_budget: nextBudget,
        penalty_multiplier: nextMult,
        selection_strategy: nextStrategy,
        capacity_overrides: nextCaps,
        include_sensitivity: true,
      });
      setOptResult(res);
    } catch (err) {
      setOptError(err instanceof Error ? err.message : String(err));
    } finally {
      setOptLoading(false);
    }
  };

  useEffect(() => {
    void runBatchOptimization();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const filteredOrders = useMemo(() => {
    const q = search.trim().toLowerCase();
    return orders.filter((o) => {
      if (riskFilter !== "ALL" && o.risk_level !== riskFilter) return false;
      if (!q) return true;
      return (
        o.order_id.toLowerCase().includes(q) ||
        o["Order Region"].toLowerCase().includes(q) ||
        o.Market.toLowerCase().includes(q) ||
        o["Category Name"].toLowerCase().includes(q) ||
        o["Shipping Mode"].toLowerCase().includes(q)
      );
    });
  }, [orders, search, riskFilter]);

  const prodModel = metrics.model_metrics?.models.find(
    (m) => m.model === metrics.model_metrics?.selected_model
  );
  const rawXgb = metrics.model_metrics?.models.find((m) => m.model === "XGBoost (Raw)");
  const isFallbackData = metrics.data_prep_report?.data_source !== "kaggle_dataco_real_csv";

  const baseScenario = metrics.optimizer_sensitivity?.scenarios.find(
    (s) => Math.abs(s.penalty_multiplier - 0.15) < 0.001
  );

  // Merge calibration curve points for Recharts comparison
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

  const optimizerChartData = useMemo(() => {
    if (!optResult || optResult.status === "INFEASIBLE" || !optResult.cp_sat) return [];
    return [
      {
        strategy: "CP-SAT Optimal",
        savings: optResult.cp_sat.expected_savings_usd,
        cost: optResult.cp_sat.total_upgrade_cost_usd,
      },
      {
        strategy: "Bang-for-Buck",
        savings: optResult.bang_for_buck_greedy?.expected_savings_usd ?? 0,
        cost: optResult.bang_for_buck_greedy?.total_upgrade_cost_usd ?? 0,
      },
      {
        strategy: "Risk-First",
        savings: optResult.risk_first_greedy?.expected_savings_usd ?? 0,
        cost: optResult.risk_first_greedy?.total_upgrade_cost_usd ?? 0,
      },
    ];
  }, [optResult]);

  const toggleExpand = (orderId: string) => {
    onSelectOrder(orderId);
    setExpandedOrderId((prev) => (prev === orderId ? null : orderId));
  };

  return (
    <div className="space-y-5">
      {/* Transparent Dataset Source Notice */}
      {isFallbackData && (
        <div className="flex flex-wrap items-start gap-3 rounded-2xl border border-amber-500/35 bg-amber-500/10 p-4 text-xs text-amber-100">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div className="space-y-1">
            <div className="font-semibold">
              Active Dataset: DataCo-Schema Fallback Fixture ({metrics.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} orders)
            </div>
            <p className="text-amber-200/85">
              Real Kaggle CSV not yet placed at{" "}
              <code className="rounded bg-black/30 px-1 py-0.5 font-mono text-[11px]">
                data/raw/DataCoSupplyChainDataset.csv
              </code>
              . Place it there and re-run{" "}
              <code className="rounded bg-black/30 px-1 py-0.5 font-mono text-[11px]">
                python -m src.data.prepare_dataco &amp;&amp; python -m src.ml.train
              </code>{" "}
              to train on full real DataCo records (~180k line items).
            </p>
          </div>
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Production Model (Calibrated XGB)"
          value={prodModel ? `AUC ${prodModel.roc_auc.toFixed(3)}` : "—"}
          subtext={
            prodModel
              ? `Brier ${prodModel.brier_score.toFixed(4)} · ECE ${prodModel.ece.toFixed(4)} (monotonic)`
              : "Model metrics unavailable"
          }
          icon={<Gauge className="h-4 w-4" />}
          tone="sky"
        />
        <KpiCard
          label="High-Risk Operational Orders"
          value={String(metrics.kpis.high_risk_count)}
          subtext={`of ${metrics.kpis.operational_orders} held-out orders (≥70% prob)`}
          icon={<ShieldAlert className="h-4 w-4" />}
          tone="rose"
        />
        <KpiCard
          label="CP-SAT vs Bang-for-Buck Gain"
          value={
            optResult && optResult.cp_sat
              ? `+$${optResult.combinatorial_gain_vs_strong_greedy_usd.toFixed(2)}`
              : baseScenario
                ? `+$${baseScenario.cp_sat_gain_over_strong_greedy_usd.toFixed(2)}`
                : "—"
          }
          subtext={
            optResult && optResult.cp_sat
              ? `Net savings $${optResult.cp_sat.expected_savings_usd.toFixed(0)} vs $${optResult.bang_for_buck_greedy?.expected_savings_usd.toFixed(0)}`
              : "Sensitivity baseline (penalty=0.15, $250)"
          }
          icon={<TrendingUp className="h-4 w-4" />}
          tone="emerald"
        />
        <KpiCard
          label="50-Query RAG Mode"
          value={
            metrics.rag_eval?.embedding_mode === "online_openai_embedding"
              ? "Online"
              : "Offline ONNX"
          }
          subtext={
            metrics.rag_eval
              ? `EN R@3=${(metrics.rag_eval.modes.hybrid_rrf?.EN_paraphrased?.recall_at_3 ?? 0).toFixed(2)} · ZH R@3=${(metrics.rag_eval.modes.hybrid_rrf?.ZH_crosslingual?.recall_at_3 ?? 0).toFixed(2)} (sep.)`
              : "Unbenchmarked"
          }
          icon={<BarChart3 className="h-4 w-4" />}
          tone="indigo"
        />
      </div>

      {/* Order Risk Triage Table with Inline Actionable vs Contextual SHAP */}
      <Panel
        title="Order Risk Triage Table (Click Row for Inline Actionable vs Contextual SHAP)"
        subtitle="Chronological held-out test orders scored by calibrated XGBoost. Downgrades are prohibited; scheduled days are deterministically derived from Shipping Mode."
        right={
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <label htmlFor={searchId} className="sr-only">
                Search orders
              </label>
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                id={searchId}
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Order ID, region, mode…"
                className="w-48 rounded-lg border border-slate-700/80 bg-slate-950/80 py-1.5 pl-8 pr-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-400 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor={riskFilterId} className="sr-only">
                Filter by risk level
              </label>
              <select
                id={riskFilterId}
                value={riskFilter}
                onChange={(e) => setRiskFilter(e.target.value as "ALL" | RiskLevel)}
                className="rounded-lg border border-slate-700/80 bg-slate-950/80 px-2.5 py-1.5 text-xs text-slate-100 focus:border-sky-400 focus:outline-none"
              >
                <option value="ALL">All Risk Tiers</option>
                <option value="High">High Risk (≥70%)</option>
                <option value="Medium">Medium (40–69%)</option>
                <option value="Low">Low (&lt;40%)</option>
              </select>
            </div>
          </div>
        }
      >
        <div
          tabIndex={0}
          role="region"
          aria-labelledby={tableCaptionId}
          className="table-wrapper border border-slate-800/80"
        >
          <table className="cc-table">
            <caption id={tableCaptionId} className="sr-only">
              Held-out test orders scored with calibrated late delivery risk probabilities and expandable SHAP diagnostics
            </caption>
            <thead>
              <tr className="border-b border-slate-800 text-left text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                <th scope="col" className="px-3 py-2.5">Order ID</th>
                <th scope="col" className="px-3 py-2.5">Region / Market</th>
                <th scope="col" className="px-3 py-2.5">Shipping Mode</th>
                <th scope="col" className="px-3 py-2.5">Sched. Days</th>
                <th scope="col" className="px-3 py-2.5">Sales</th>
                <th scope="col" className="px-3 py-2.5">Calibrated Risk</th>
                <th scope="col" className="px-3 py-2.5">Tier</th>
                <th scope="col" className="px-3 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredOrders.slice(0, 30).map((order) => {
                const isExpanded = expandedOrderId === order.order_id;
                const detail = inspectCache[order.order_id];
                const calPct = (order.calibrated_late_prob ?? 0) * 100;
                const rawPct = (order.raw_late_prob ?? 0) * 100;
                return (
                  <Fragment key={order.order_id}>
                    <tr
                      className={`transition ${
                        isExpanded ? "bg-sky-500/8" : "hover:bg-slate-800/35"
                      }`}
                    >
                      <th scope="row" className="whitespace-nowrap px-3 py-2.5 font-mono text-xs font-semibold text-slate-100">
                        <button
                          type="button"
                          aria-expanded={isExpanded}
                          onClick={() => toggleExpand(order.order_id)}
                          className="inline-flex items-center gap-1.5 text-left hover:text-sky-300 focus:outline-none focus-visible:underline"
                        >
                          {isExpanded ? (
                            <ChevronDown className="h-3.5 w-3.5 text-sky-400" />
                          ) : (
                            <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                          )}
                          {order.order_id}
                        </button>
                      </th>
                      <td data-label="Region" className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-300">
                        {order["Order Region"]}
                        <span className="ml-1.5 text-[11px] text-slate-500">{order.Market}</span>
                      </td>
                      <td data-label="Mode" className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-200">
                        {order["Shipping Mode"]}
                      </td>
                      <td data-label="Sched. Days" className="whitespace-nowrap px-3 py-2.5 font-mono text-xs text-slate-300">
                        {order["Days for shipment (scheduled)"]}d
                      </td>
                      <td data-label="Sales" className="whitespace-nowrap px-3 py-2.5 font-mono text-xs text-slate-200">
                        ${Number(order.Sales).toLocaleString(undefined, { maximumFractionDigits: 0 })}
                      </td>
                      <td data-label="Risk" className="whitespace-nowrap px-3 py-2.5 font-mono text-xs font-semibold text-slate-100">
                        {calPct.toFixed(1)}%
                        <span className="ml-1.5 text-[10px] font-normal text-slate-500">
                          (raw {rawPct.toFixed(1)}%)
                        </span>
                      </td>
                      <td data-label="Tier" className="whitespace-nowrap px-3 py-2.5">
                        <RiskBadge level={order.risk_level} />
                      </td>
                      <td data-label="Action" className="whitespace-nowrap px-3 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => onOpenCopilot(order.order_id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-500/35 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-200 transition hover:bg-sky-500/20"
                        >
                          Copilot <ArrowRight className="h-3 w-3" />
                        </button>
                      </td>
                    </tr>

                    {isExpanded && (
                      <tr className="bg-slate-950/75">
                        <td colSpan={8} className="p-4">
                          {inspectLoading && !detail ? (
                            <div className="py-4 text-center text-xs text-slate-400">
                              Computing Actionable vs Contextual SHAP &amp; associational counterfactuals for {order.order_id}…
                            </div>
                          ) : detail ? (
                            <div className="space-y-4">
                              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                                {/* Actionable SHAP */}
                                <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-3.5">
                                  <div className="mb-2 flex items-center justify-between gap-2">
                                    <div>
                                      <h3 className="text-xs font-semibold text-emerald-200">
                                        Actionable SHAP (Intervenable Lever)
                                      </h3>
                                      <p className="text-[11px] text-slate-400">
                                        {detail.prediction.actionable_shap.group_label}
                                      </p>
                                    </div>
                                    <span className="rounded-md border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-200">
                                      Σ {detail.prediction.actionable_shap.combined_shap_value >= 0 ? "+" : ""}
                                      {detail.prediction.actionable_shap.combined_shap_value.toFixed(4)}
                                    </span>
                                  </div>
                                  <div className="space-y-2">
                                    {detail.prediction.actionable_shap.components.map((comp) => (
                                      <div key={comp.feature} className="flex items-center justify-between rounded-lg bg-slate-950/70 px-3 py-2 text-xs">
                                        <div>
                                          <span className="font-medium text-slate-200">{comp.feature}</span>
                                          <span className="ml-2 font-mono text-[11px] text-slate-400">
                                            = {String(comp.value)}
                                          </span>
                                        </div>
                                        <span
                                          className={`font-mono font-semibold ${
                                            comp.shap_value >= 0 ? "text-rose-300" : "text-emerald-300"
                                          }`}
                                        >
                                          {comp.shap_value >= 0 ? "+" : ""}
                                          {comp.shap_value.toFixed(4)}
                                        </span>
                                      </div>
                                    ))}
                                  </div>
                                </div>

                                {/* Contextual SHAP */}
                                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
                                  <h3 className="mb-2 text-xs font-semibold text-slate-200">
                                    Contextual SHAP (Non-Intervenable Top-6)
                                  </h3>
                                  <div className="h-44 w-full">
                                    <ResponsiveContainer width="100%" height="100%">
                                      <BarChart
                                        data={detail.prediction.contextual_shap}
                                        layout="vertical"
                                        margin={{ top: 2, right: 16, left: 10, bottom: 2 }}
                                      >
                                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" horizontal={false} />
                                        <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                                        <YAxis
                                          type="category"
                                          dataKey="feature"
                                          width={118}
                                          tick={{ fill: "#cbd5e1", fontSize: 10 }}
                                        />
                                        <Tooltip
                                          contentStyle={{
                                            backgroundColor: "#0f172a",
                                            borderColor: "#334155",
                                            borderRadius: 8,
                                            fontSize: 11,
                                          }}
                                          formatter={(v: number) => [v.toFixed(4), "SHAP"]}
                                        />
                                        <ReferenceLine x={0} stroke="#64748b" />
                                        <Bar dataKey="shap_value" radius={[0, 4, 4, 0]}>
                                          {detail.prediction.contextual_shap.map((entry, idx) => (
                                            <Cell
                                              key={idx}
                                              fill={entry.shap_value >= 0 ? "#fb7185" : "#34d399"}
                                            />
                                          ))}
                                        </Bar>
                                      </BarChart>
                                    </ResponsiveContainer>
                                  </div>
                                </div>
                              </div>

                              {/* Associational Counterfactual Tier Table (Upgrade-Only) */}
                              <div className="rounded-xl border border-sky-500/20 bg-sky-500/5 p-3.5">
                                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                                  <h3 className="text-xs font-semibold text-sky-200">
                                    Associational Counterfactual Rescoring (Upgrade-Only, Derived Scheduled Days)
                                  </h3>
                                  <span className="inline-flex items-center gap-1 text-[11px] text-amber-300">
                                    <Info className="h-3.5 w-3.5" />
                                    Observational correlation — not causal effect
                                  </span>
                                </div>
                                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                                  {detail.associational_counterfactuals.map((cf) => {
                                    const isBase = cf.counterfactual_shipping_mode === cf.baseline_shipping_mode;
                                    return (
                                      <div
                                        key={cf.counterfactual_shipping_mode}
                                        className={`rounded-lg border p-2.5 text-xs ${
                                          isBase
                                            ? "border-slate-700 bg-slate-900/80"
                                            : "border-sky-500/30 bg-slate-950/70"
                                        }`}
                                      >
                                        <div className="flex items-center justify-between font-semibold text-slate-100">
                                          <span>{cf.counterfactual_shipping_mode}</span>
                                          <span className="font-mono text-[10px] text-slate-400">
                                            {cf.derived_scheduled_days}d sched
                                          </span>
                                        </div>
                                        <div className="mt-1.5 flex items-baseline justify-between font-mono">
                                          <span className="text-sm font-bold text-slate-50">
                                            {(cf.counterfactual_calibrated_prob * 100).toFixed(1)}%
                                          </span>
                                          <span
                                            className={`text-[11px] ${
                                              isBase
                                                ? "text-slate-400"
                                                : cf.calibrated_prob_delta <= 0
                                                  ? "text-emerald-300"
                                                  : "text-rose-300"
                                            }`}
                                          >
                                            {isBase
                                              ? "current"
                                              : `${cf.calibrated_prob_delta >= 0 ? "+" : ""}${(cf.calibrated_prob_delta * 100).toFixed(1)} pp`}
                                          </span>
                                        </div>
                                      </div>
                                    );
                                  })}
                                </div>
                                <p className="mt-2 text-[11px] text-slate-400">
                                  {detail.confounding_caveat}
                                </p>
                              </div>
                            </div>
                          ) : null}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400">
          <span>Showing {Math.min(30, filteredOrders.length)} of {filteredOrders.length} filtered orders</span>
          <span>Target: <code className="font-mono text-slate-300">Late_delivery_risk</code></span>
        </div>
      </Panel>

      {/* Batch CP-SAT Simulator */}
      <Panel
        title="Multi-Order Batch CP-SAT Simulator (Shared Capacity + Total Budget)"
        subtitle="Integer-scaled ×100 cents objective comparing Exact CP-SAT vs Bang-for-Buck Greedy (strong baseline, excludes cost=0) vs Risk-First Greedy (naive baseline)."
        right={
          <button
            type="button"
            disabled={optLoading}
            onClick={() => void runBatchOptimization()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
          >
            <Cpu className="h-3.5 w-3.5" />
            {optLoading ? "Solving…" : "Run CP-SAT Solver"}
          </button>
        }
      >
        {/* Controls */}
        <div className="mb-5 grid grid-cols-1 gap-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4 md:grid-cols-3">
          <div>
            <div className="flex items-center justify-between text-xs">
              <label htmlFor={batchSizeId} className="font-medium text-slate-300">
                Batch Size (Top-N Risk Orders)
              </label>
              <span className="font-mono text-sky-300">{batchSize}</span>
            </div>
            <input
              id={batchSizeId}
              type="range"
              min={10}
              max={50}
              step={5}
              value={batchSize}
              style={sliderStyle(batchSize, 10, 50)}
              onChange={(e) => setBatchSize(Number(e.target.value))}
              className="cc-slider mt-1"
            />
          </div>

          <div>
            <div className="flex items-center justify-between text-xs">
              <label htmlFor={budgetId} className="font-medium text-slate-300">
                Total Upgrade Budget ($ USD)
              </label>
              <span className="font-mono text-emerald-300">${totalBudget}</span>
            </div>
            <input
              id={budgetId}
              type="range"
              min={0}
              max={600}
              step={10}
              value={totalBudget}
              style={sliderStyle(totalBudget, 0, 600)}
              onChange={(e) => setTotalBudget(Number(e.target.value))}
              className="cc-slider mt-1"
            />
          </div>

          <div>
            <label htmlFor={penaltyId} className="mb-1.5 block text-xs font-medium text-slate-300">
              SLA Penalty Multiplier (× Order Sales)
            </label>
            <select
              id={penaltyId}
              value={penaltyMult}
              onChange={(e) => setPenaltyMult(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100 focus:border-sky-400 focus:outline-none"
            >
              {PENALTY_OPTIONS.map((m) => (
                <option key={m} value={m}>
                  {m.toFixed(2)}× order sales ({m === 0.05 ? "Low" : m === 0.15 ? "Base" : "High"} SLA cost)
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2 text-[11px]">
            <span className="text-slate-400">
              Cohort Regime Boundary (compare tie vs combinatorial contention):
            </span>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => {
                  setSelectionStrategy("top_risk");
                  setBatchSize(30);
                  setTotalBudget(250);
                  setPenaltyMult(0.15);
                  void runBatchOptimization(30, 250, 0.15, capOverrides, "top_risk");
                }}
                className={`rounded-md border px-2.5 py-1 font-medium transition ${
                  selectionStrategy === "top_risk"
                    ? "border-sky-400/60 bg-sky-500/20 text-sky-200"
                    : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500"
                }`}
              >
                Top-30 Homogeneous High-Risk ($250)
              </button>
              <button
                type="button"
                onClick={() => {
                  setSelectionStrategy("mixed_tier_high_risk");
                  setBatchSize(30);
                  setTotalBudget(110);
                  setPenaltyMult(0.3);
                  void runBatchOptimization(30, 110, 0.3, capOverrides, "mixed_tier_high_risk");
                }}
                className={`rounded-md border px-2.5 py-1 font-medium transition ${
                  selectionStrategy === "mixed_tier_high_risk"
                    ? "border-emerald-400/60 bg-emerald-500/20 text-emerald-200"
                    : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500"
                }`}
              >
                Mixed-Tier Tight Contention ($110)
              </button>
            </div>
          </div>

          <div className="md:col-span-3">
            <div className="mb-2 text-[11px] font-medium text-slate-400">
              Shared Daily Tier Capacities (reduce below baseline demand to test INFEASIBLE diagnostics)
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {metrics.shipping_options.map((opt) => {
                const inputId = `cap-${opt.shipping_mode.replace(/\s+/g, "-")}`;
                return (
                  <div key={opt.shipping_mode} className="rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2">
                    <label htmlFor={inputId} className="block text-[11px] text-slate-300">
                      {opt.shipping_mode}
                    </label>
                    <input
                      id={inputId}
                      type="number"
                      min={0}
                      max={100}
                      value={capOverrides[opt.shipping_mode] ?? opt.daily_capacity}
                      onChange={(e) =>
                        setCapOverrides((prev) => ({
                          ...prev,
                          [opt.shipping_mode]: Math.max(0, Number(e.target.value)),
                        }))
                      }
                      className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-slate-100 focus:border-sky-400 focus:outline-none"
                    />
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {optError && (
          <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
            {optError}
          </div>
        )}

        {optResult?.status === "INFEASIBLE" ? (
          <div className="rounded-xl border border-rose-500/45 bg-rose-500/10 p-4 text-xs text-rose-100">
            <div className="mb-1 flex items-center gap-2 font-semibold text-rose-300">
              <AlertTriangle className="h-4 w-4" />
              CP-SAT Status: INFEASIBLE ({optResult.solver_metadata.solve_time_ms} ms)
            </div>
            <ul className="list-disc space-y-1 pl-5 text-rose-200/90">
              {optResult.conflict_diagnosis.map((c, i) => (
                <li key={i}>{c}</li>
              ))}
            </ul>
          </div>
        ) : optResult && optResult.cp_sat ? (
          <div className="space-y-4">
            {/* Summary Comparison Cards */}
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-xl border border-emerald-500/35 bg-emerald-500/8 p-3.5 text-xs">
                <div className="flex items-center justify-between font-semibold text-emerald-200">
                  <span className="inline-flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    CP-SAT Exact Optimal
                  </span>
                  <span className="font-mono text-[10px] text-emerald-300">
                    {optResult.solver_metadata.solve_time_ms} ms
                  </span>
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-slate-50">
                  ${optResult.cp_sat.expected_savings_usd.toFixed(2)}
                </div>
                <div className="mt-1 text-slate-300">
                  {optResult.cp_sat.upgraded_orders} upgraded ({optResult.cp_sat.reroute_rate_pct}%) · Spend ${optResult.cp_sat.total_upgrade_cost_usd.toFixed(2)}
                </div>
              </div>

              <div className="rounded-xl border border-slate-700/80 bg-slate-950/60 p-3.5 text-xs">
                <div className="font-semibold text-slate-200">
                  Bang-for-Buck Greedy (Strong)
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-sky-300">
                  ${optResult.bang_for_buck_greedy?.expected_savings_usd.toFixed(2)}
                </div>
                <div className="mt-1 text-slate-400">
                  CP-SAT combinatorial gain:{" "}
                  <strong className="text-emerald-300">
                    +${optResult.combinatorial_gain_vs_strong_greedy_usd.toFixed(2)}
                  </strong>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
                <div className="font-semibold text-slate-300">
                  Risk-First Greedy (Naive)
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-slate-300">
                  ${optResult.risk_first_greedy?.expected_savings_usd.toFixed(2)}
                </div>
                <div className="mt-1 text-slate-400">
                  CP-SAT gain vs naive:{" "}
                  <strong className="text-emerald-300">
                    +${(optResult.combinatorial_gain_vs_naive_greedy_usd ?? 0).toFixed(2)}
                  </strong>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                <h3 className="mb-2 text-xs font-semibold text-slate-200">
                  Expected Savings vs Upgrade Spend ($ USD)
                </h3>
                <div className="h-52 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={optimizerChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis dataKey="strategy" tick={{ fill: "#cbd5e1", fontSize: 11 }} />
                      <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0f172a",
                          borderColor: "#334155",
                          borderRadius: 8,
                          fontSize: 11,
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="savings" name="Expected Savings ($)" fill="#34d399" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="cost" name="Upgrade Spend ($)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                <h3 className="mb-2 text-xs font-semibold text-slate-200">
                  Penalty Multiplier Sensitivity Sweep (0.05 / 0.15 / 0.30)
                </h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                      <tr>
                        <th scope="col" className="py-2 pr-2">Penalty ×</th>
                        <th scope="col" className="py-2 pr-2">CP-SAT</th>
                        <th scope="col" className="py-2 pr-2">Bang-for-Buck</th>
                        <th scope="col" className="py-2 pr-2">Gain</th>
                        <th scope="col" className="py-2">Reroute</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                      {(optResult.sensitivity?.scenarios ?? metrics.optimizer_sensitivity?.scenarios ?? []).map((s) => (
                        <tr key={s.penalty_multiplier}>
                          <td className="py-2 pr-2 text-slate-200">{s.penalty_multiplier.toFixed(2)}×</td>
                          <td className="py-2 pr-2 text-emerald-300">${s.cp_sat_savings_usd?.toFixed(2) ?? "—"}</td>
                          <td className="py-2 pr-2 text-sky-300">${s.bang_for_buck_savings_usd?.toFixed(2) ?? "—"}</td>
                          <td className="py-2 pr-2 text-emerald-200">+${s.cp_sat_gain_over_strong_greedy_usd.toFixed(2)}</td>
                          <td className="py-2 text-slate-300">{s.cp_sat_reroute_rate_pct ?? 0}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-2.5 text-[11px] text-slate-400">
                  Integer scaling: <code className="font-mono">COST_SCALE = {optResult.solver_metadata.cost_scale}</code> (exact USD cents). Keep-current (cost=$0) is always included so budget=$0 remains valid.
                </p>
              </div>
            </div>

            {/* Top Upgraded Allocations */}
            {optResult.allocations.some((a) => a.upgraded) && (
              <details className="cc-details rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs">
                <summary className="font-semibold text-slate-200">
                  View Upgraded Batch Allocations ({optResult.cp_sat.upgraded_orders} orders)
                </summary>
                <div className="mt-2.5 overflow-x-auto border-t border-slate-800/70 pt-2">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                      <tr>
                        <th scope="col" className="py-1.5 pr-3">Order</th>
                        <th scope="col" className="py-1.5 pr-3">Transition</th>
                        <th scope="col" className="py-1.5 pr-3">Cost</th>
                        <th scope="col" className="py-1.5 pr-3">Prob Shift</th>
                        <th scope="col" className="py-1.5">Net Saving</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/50 font-mono text-[11px]">
                      {optResult.allocations
                        .filter((a) => a.upgraded)
                        .map((a) => (
                          <tr key={a.order_id}>
                            <td className="py-1.5 pr-3 text-slate-200">{a.order_id}</td>
                            <td className="py-1.5 pr-3 text-slate-300">
                              {a.current_mode} → <span className="text-emerald-300">{a.recommended_mode}</span>
                            </td>
                            <td className="py-1.5 pr-3 text-sky-300">+${a.upgrade_cost_usd.toFixed(2)}</td>
                            <td className="py-1.5 pr-3 text-slate-300">
                              {(a.baseline_calibrated_prob * 100).toFixed(1)}% → {(a.new_calibrated_prob * 100).toFixed(1)}%
                            </td>
                            <td className="py-1.5 text-emerald-300">+${a.expected_loss_reduction_usd.toFixed(2)}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </details>
            )}
          </div>
        ) : null}
      </Panel>

      {/* Collapsible Calibration + Segmented 50-Query RAG Ablation */}
      <details className="cc-details rounded-2xl border border-slate-800/80 bg-slate-900/70 p-5">
        <summary className="text-sm font-semibold text-slate-100">
          Methodology Evidence: Calibration Curve &amp; 50-Query Segmented RAG Ablation
        </summary>
        <div className="mt-4 grid grid-cols-1 gap-5 border-t border-slate-800/80 pt-4 xl:grid-cols-2">
          {/* ML Calibration */}
          <div className="space-y-3">
            <h3 className="text-xs font-semibold text-slate-200">
              Chronological Test Split Benchmark (4 Models)
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th scope="col" className="py-1.5 pr-2">Model</th>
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
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: 8,
                      fontSize: 11,
                    }}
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
                50-Query Self-Authored Ablation (Subsets Never Pooled)
              </h3>
              <span className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] text-sky-300">
                {metrics.rag_eval?.embedding_mode}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th scope="col" className="py-1.5 pr-2">Mode</th>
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
        </div>
      </details>
    </div>
  );
}
