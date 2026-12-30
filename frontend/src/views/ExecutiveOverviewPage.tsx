import { Suspense, lazy, useId, useMemo } from "react";
import { AlertTriangle, ArrowRight } from "lucide-react";
import type { NavigateOptions } from "../App";
import { KpiCard, Panel, PanelFallback, RiskBadge } from "../components/ui";
import { useI18n } from "../i18n";
import type { HealthStatus, MetricsResponse, OrderRecord } from "../types";

const CarrierSlotRadarPanel = lazy(() =>
  import("../components/CarrierSlotRadarPanel").then((m) => ({
    default: m.CarrierSlotRadarPanel,
  }))
);

export type DeepLinkPage = "operations" | "risk" | "optimizer" | "simulation" | "copilot";

interface Props {
  metrics: MetricsResponse | null;
  uploaded: boolean;
  orders?: OrderRecord[];
  health?: HealthStatus | null;
  onNavigate: (page: DeepLinkPage, opts?: string | NavigateOptions) => void;
  onInspectOrder?: (orderId: string) => void;
}

export function ExecutiveOverviewPage({
  metrics,
  uploaded,
  orders = [],
  health = null,
  onNavigate,
  onInspectOrder,
}: Props) {
  const { t, lang, tx } = useI18n();
  const isZhCN = lang === "zh-CN";
  const isZhTW = lang === "zh-TW";
  const isJa = lang === "ja";
  const isEs = lang === "es";
  const queueCaptionId = useId();

  const prodModel = metrics?.model_metrics?.models.find(
    (m) => m.model === metrics.model_metrics?.selected_model
  );
  const rawXgb = metrics?.model_metrics?.models.find((m) => m.model === "XGBoost (Raw)");
  const isFallbackData =
    metrics?.data_prep_report?.data_source != null &&
    metrics.data_prep_report.data_source !== "kaggle_dataco_real_csv";

  const cleanOrders = metrics?.data_prep_report?.aggregation_stats.clean_orders ?? null;
  const testOrders = metrics?.data_prep_report?.splits?.test?.orders ?? null;

  const enR3 = metrics?.rag_eval?.modes.hybrid_rrf?.EN_paraphrased?.recall_at_3;
  const zhR3 = metrics?.rag_eval?.modes.hybrid_rrf?.ZH_crosslingual?.recall_at_3;

  const priorityOrders = useMemo(() => {
    return [...orders]
      .sort((a, b) => (b.calibrated_late_prob ?? 0) - (a.calibrated_late_prob ?? 0))
      .slice(0, 6);
  }, [orders]);

  const options = metrics?.shipping_options;
  const totalDailySlots = options?.length && options.every(o => o.daily_capacity != null)
    ? options.reduce((sum, o) => sum + o.daily_capacity, 0) : null;
  const budget = metrics?.optimizer_sensitivity?.total_budget_usd;
  const highRiskCount = metrics?.kpis.high_risk_count;
  const operationalOrders = metrics?.kpis.operational_orders;
  const assumedUnitCost = 12;
  const demand = highRiskCount == null ? null : highRiskCount * assumedUnitCost;
  const excess = demand == null || budget == null ? null : Math.max(0, demand - budget);
  const usd = (amount?: number | null) => amount == null ? "—" : "$" + amount.toLocaleString(lang);
  const source = !metrics?.data_prep_report?.data_source ? "—" : isFallbackData
    ? tx("Fixture", "样本", "樣本") : "DataCo";

  const riskLabels = isZhTW
    ? { High: "高風險", Medium: "中風險", Low: "低風險" }
    : isZhCN
      ? { High: "高风险", Medium: "中风险", Low: "低风险" }
      : isJa
        ? { High: "高", Medium: "中", Low: "低" }
        : isEs
          ? { High: "Alto", Medium: "Medio", Low: "Bajo" }
          : { High: "High", Medium: "Medium", Low: "Low" };

  const shippingCostMap = useMemo(() => {
    const map = new Map<string, { tier_rank: number; cost: number }>();
    for (const opt of metrics?.shipping_options ?? []) {
      map.set(opt.shipping_mode, {
        tier_rank: opt.tier_rank,
        cost: opt.base_upgrade_cost_usd,
      });
    }
    return map;
  }, [metrics]);

  const suggestedActionFor = (order: OrderRecord): { label: string; costHint: string } => {
    const mode = order["Shipping Mode"];
    const prob = order.calibrated_late_prob ?? 0;
    const currentOpt = shippingCostMap.get(mode);
    const nextTierOpt = (metrics?.shipping_options ?? [])
      .filter((opt) => currentOpt != null && opt.tier_rank === currentOpt.tier_rank + 1)[0];
    const deltaCost =
      currentOpt && nextTierOpt
        ? Math.max(0, nextTierOpt.base_upgrade_cost_usd - currentOpt.cost)
        : 0;

    if (prob >= 0.7) {
      if (nextTierOpt) {
        return {
          label: isJa
            ? `${nextTierOpt.shipping_mode} 昇格`
            : isEs
              ? `Subir a ${nextTierOpt.shipping_mode}`
              : tx(
                  `Upgrade → ${nextTierOpt.shipping_mode}`,
                  `升级 → ${nextTierOpt.shipping_mode}`,
                  `升級 → ${nextTierOpt.shipping_mode}`
                ),
          costHint: `+$${deltaCost.toFixed(0)}`,
        };
      }
      return {
        label: isJa
          ? "優先エスカレーション"
          : isEs
            ? "Escalar SLA"
            : tx("Escalate / expedite", "优先加急复核", "優先加急複核"),
        costHint: "$0",
      };
    }
    if (prob >= 0.4) {
      return {
        label: isJa
          ? "監視強化"
          : isEs
            ? "Vigilar SLA"
            : tx("Watch cut-off", "关注截单窗口", "關注截單視窗"),
        costHint: "$0",
      };
    }
    return {
      label: isJa
        ? "通常進行"
        : isEs
          ? "Mantener plan"
          : tx("Keep current", "维持原档", "維持原檔"),
      costHint: "$0",
    };
  };

  return (
    <div className="space-y-6">
      {/* Compact Transparent Dataset Source Notice */}
      {isFallbackData && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-warning/40 bg-warning-bg px-4 py-2.5 text-[12px] text-ink"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
          <span className="font-semibold text-warning">
            {tx(
              `Offline Fixture (${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} orders)`,
              `离线同构样本（${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} 单）`,
              `離線同構樣本（${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} 單）`,
              `オフライン標本（${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} 件）`,
              `Muestra local (${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} pedidos)`
            )}
          </span>
          <span className="text-secondary">
            {tx(
              "Local Kaggle CSV not mounted; operational risk telemetry runs on the schema fixture while 147-day CVaR95/SAA audits load frozen evidence from docs/audit/.",
              "本地未挂载 Kaggle CSV；实时风险基于同构样本，147 天 CVaR95 / SAA 读取已冻结的 docs/audit/ 审计证据。",
              "本地未掛載 Kaggle CSV；即時風險基於同構樣本，147 天 CVaR95 / SAA 讀取已凍結的 docs/audit/ 審計證據。"
            )}
          </span>
        </div>
      )}

      <p className="text-xs text-secondary">
        {tx("Global metrics", "全局指标", "全域指標")} · {source} · /api/metrics
      </p>
      {/* 4-Column Minimal KPI Row (2-col on narrow screens) */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label={
            isJa
              ? "遅延リスク AUC"
              : isEs
                ? "AUC riesgo retraso"
                : tx("Delay-risk AUC", "延误风险 AUC", "延誤風險 AUC")
          }
          value={prodModel ? prodModel.roc_auc.toFixed(4) : "—"}
          subtext={
            prodModel
              ? `${rawXgb ? `${tx("raw", "校准前", "校準前")} ${rawXgb.roc_auc.toFixed(4)} · ` : ""}Brier ${prodModel.brier_score.toFixed(4)}`
              : t.loadingTelemetry
          }
        />

        <KpiCard
          label={
            isJa
              ? "較正誤差 ECE"
              : isEs
                ? "Calibración ECE"
                : tx("Calibration ECE", "概率校准 ECE", "機率校準 ECE")
          }
          value={prodModel ? prodModel.ece.toFixed(4) : "—"}
          subtext={
            rawXgb
              ? tx(
                  `down from ${rawXgb.ece.toFixed(4)} uncalibrated`,
                  `校准前 ${rawXgb.ece.toFixed(4)} → Isotonic 校准`,
                  `校準前 ${rawXgb.ece.toFixed(4)} → Isotonic 校準`,
                  `較正前 ${rawXgb.ece.toFixed(4)}`,
                  `Antes de calibrar ${rawXgb.ece.toFixed(4)}`
                )
              : tx("Isotonic calibration", "等渗校准", "等滲校準")
          }
        />

        <KpiCard
          label={
            isJa
              ? "分析注文件数"
              : isEs
                ? "Pedidos analizados"
                : tx("Orders analysed", "分析订单总量", "分析訂單總量")
          }
          value={cleanOrders != null ? cleanOrders.toLocaleString() : "—"}
          subtext={
            testOrders != null
              ? tx(
                  `train / val / test (${testOrders.toLocaleString()} test)`,
                  `时序切分（留出测试集 ${testOrders.toLocaleString()} 单）`,
                  `時序切分（留出測試集 ${testOrders.toLocaleString()} 單）`,
                  `時系列分割（テスト ${testOrders.toLocaleString()} 件）`,
                  `División temporal (${testOrders.toLocaleString()} de prueba)`
                )
              : tx("Chronological split", "时序切分", "時序切分")
          }
        />

        <KpiCard
          label={
            isJa
              ? "高リスク注文"
              : isEs
                ? "Pedidos alto riesgo"
                : tx("High-risk orders", "在途高风险订单", "在途高風險訂單")
          }
          value={highRiskCount != null && operationalOrders != null ? `${highRiskCount} / ${operationalOrders}` : "—"}
          subtext={
            metrics
              ? tx(
                  `≥70% late prob · $${metrics.kpis.revenue_at_risk_usd.toLocaleString(undefined, {
                    maximumFractionDigits: 0,
                  })} exposure`,
                  `≥70% 延误概率 · $${metrics.kpis.revenue_at_risk_usd.toLocaleString(undefined, {
                    maximumFractionDigits: 0,
                  })} 敞口`,
                  `≥70% 延誤機率 · $${metrics.kpis.revenue_at_risk_usd.toLocaleString(undefined, {
                    maximumFractionDigits: 0,
                  })} 敞口`,
          `遅延確率 ≥70% · リスク額 $${metrics.kpis.revenue_at_risk_usd.toLocaleString(undefined, {
                    maximumFractionDigits: 0,
                  })}`,
          `Prob. de retraso ≥70% · $${metrics.kpis.revenue_at_risk_usd.toLocaleString(undefined, {
                    maximumFractionDigits: 0,
                  })} en riesgo`
                )
              : t.loadingTelemetry
          }
          tone="danger"
        />
      </div>

      {/* 2:1 Control Tower Primary/Secondary Split */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[2fr_1fr]">
        {/* Left: High-Risk Orders Priority Table */}
        <Panel
          title={
            isJa
              ? "高リスク注文・優先キュー"
              : isEs
                ? "Pedidos de alto riesgo · cola prioritaria"
                : tx(
                    "High-risk orders · priority queue",
                    "高风险订单 · 优先分诊队列",
                    "高風險訂單 · 優先分診佇列"
                  )
          }
          subtitle={`${uploaded ? tx("Uploaded CSV", "已上传 CSV", "已上傳 CSV") : source} · ${priorityOrders.length} / ${orders.length} · ${tx(
            "Ranked by calibrated delay risk. Select an order ID or suggestion for SHAP.",
            "按校准延误风险排序。点击单号或建议查看 SHAP。",
            "依校準延誤風險排序。點選單號或建議查看 SHAP。"
          )}`}
          right={
            <button
              type="button"
              onClick={() => onNavigate("risk")}
              className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-[12px]"
            >
              <span>{tx("Full queue", "全部订单", "全部訂單")}</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          }
        >
          {priorityOrders.length === 0 ? (
            <div className="rounded-lg border border-divider bg-field p-6 text-center text-[12px] text-muted">
              {t.loadingTelemetry}
            </div>
          ) : (
            <div
              tabIndex={0}
              role="region"
              aria-labelledby={queueCaptionId}
              className="table-wrapper"
            >
              <table className="cc-table cc-num">
                <caption id={queueCaptionId} className="sr-only">
                  {tx(
                    "Top high-risk orders sorted by calibrated late delivery probability",
                    "按校准延误概率排序的高风险订单队列",
                    "依校準延誤機率排序的高風險訂單佇列"
                  )}
                </caption>
                <thead>
                  <tr>
                    <th scope="col" className="text-left">
                      {t.colOrderId}
                    </th>
                    <th scope="col" className="text-left">
                      {tx("Route / Mode", "区域 / 运输", "區域 / 運輸")}
                    </th>
                    <th scope="col" className="text-left">
                      {tx("Status", "状态", "狀態")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Risk", "延误率", "延誤率")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Action Cost", "预估成本", "預估成本")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Suggestion", "建议动作", "建議動作")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {priorityOrders.map((order) => {
                    const probPct = (order.calibrated_late_prob ?? 0) * 100;
                    const action = suggestedActionFor(order);
                    return (
                      <tr key={order.order_id}>
                        <th
                          scope="row"
                          className="whitespace-nowrap px-3 py-2.5 text-left font-mono text-sm font-medium text-ink"
                        >
                          <button
                            type="button"
                            onClick={() =>
                              onInspectOrder ? onInspectOrder(order.order_id) : onNavigate("risk")
                            }
                            className="text-left text-ink hover:text-accent hover:underline"
                          >
                            {order.order_id}
                          </button>
                        </th>
                        <td
                          data-label={tx("Route / Mode", "区域 / 运输", "區域 / 運輸")}
                          className="whitespace-nowrap px-3 py-2.5 text-sm text-secondary"
                        >
                          <span>{order["Order Region"]}</span>
                          <span className="ml-1.5 text-[12px] text-muted">
                            {" "}· {order["Shipping Mode"]}
                          </span>
                        </td>
                        <td
                          data-label={tx("Status", "状态", "狀態")}
                          className="whitespace-nowrap px-3 py-2.5"
                        >
                          <RiskBadge level={order.risk_level} labels={riskLabels} />
                        </td>
                        <td
                          data-label={tx("Risk", "延误率", "延誤率")}
                          className="whitespace-nowrap px-3 py-2.5 text-right font-mono text-sm font-semibold text-ink"
                        >
                          {probPct.toFixed(1)}%
                        </td>
                        <td
                          data-label={tx("Action Cost", "预估成本", "預估成本")}
                          className="whitespace-nowrap px-3 py-2.5 text-right font-mono text-sm text-secondary"
                        >
                          {action.costHint}
                        </td>
                        <td
                          data-label={tx("Suggestion", "建议动作", "建議動作")}
                          className="whitespace-nowrap px-3 py-2.5 text-right"
                        >
                          <button
                            type="button"
                            onClick={() =>
                              onInspectOrder ? onInspectOrder(order.order_id) : onNavigate("risk")
                            }
                            aria-label={`${action.label} · ${order.order_id}`}
                            className="cc-badge transition-colors hover:bg-accent hover:text-accent-ink"
                          >
                            {action.label}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        {/* Right: Today's Resource Constraints & Engines */}
        <Panel
          title={
            isJa
              ? "本日のリソース制約とエンジン"
              : isEs
                ? "Restricciones de recursos hoy"
                : tx(
                    "Today's resource constraints",
                    "今日资源约束与决策引擎",
                    "今日資源約束與決策引擎"
                  )
          }
          subtitle={`${source} · ${tx("Global metrics", "全局指标", "全域指標")} · /api/metrics`}
        >
          <div className="space-y-4">
            <dl className="cc-num space-y-2 text-sm">
              {[
                [tx("Daily budget cap", "每日预算上限", "每日預算上限"), usd(budget)],
                [tx("Estimated demand", "预计需求", "預估需求"), usd(demand)],
                [tx("Estimated excess", "预计超额", "預估超額"), usd(excess)],
                [tx("Daily slot capacity", "每日舱位上限", "每日艙位上限"), totalDailySlots ?? "—"],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-2">
                  <dt>{label}</dt><dd className="font-mono">{value}</dd>
                </div>
              ))}
            </dl>
            <p className="text-xs leading-5 text-secondary">
              {tx("Assumption per high-risk order, not actual spend", "按高风险订单估算，非实际支出", "依高風險訂單估算，非實際支出")}
              {" · "}{highRiskCount ?? "—"} × {usd(assumedUnitCost)} = {usd(demand)}
            </p>
            <div className="space-y-2 border-t border-divider pt-4 text-xs text-secondary">
              <p>{tx("Optimizer", "优化器", "最佳化器")} · OR-Tools CP-SAT</p>
              <p>Hybrid RAG · {health?.embedding_mode === "offline_english_onnx" ? "ONNX" : health?.embedding_mode === "online_openai_embedding" ? "OpenAI" : health?.embedding_mode ?? "—"}</p>
              <p className="cc-num">EN R@3 {enR3?.toFixed(2) ?? "—"} · ZH R@3 {zhR3?.toFixed(2) ?? "—"}</p>
            </div>

            {/* Quick Links to Optimizer & Copilot */}
            <div className="flex flex-wrap gap-2 border-t border-divider pt-3">
              <button
                type="button"
                onClick={() => onNavigate("optimizer")}
                className="cc-btn-primary flex-1 !min-h-[2rem] !px-3 !py-1 !text-[12px]"
              >
                <span>{tx("Run CP-SAT", "运行 CP-SAT", "執行 CP-SAT")}</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() => onNavigate("copilot")}
                className="cc-btn-secondary flex-1 !min-h-[2rem] !px-3 !py-1 !text-[12px]"
              >
                <span>{tx("Ask Copilot", "询问 Copilot", "詢問 Copilot")}</span>
              </button>
            </div>
          </div>
        </Panel>
      </div>

      {/* 3 One-Click Disruption Scenarios + 5-Part Decision Packet + 10-Step Workflow (Zero Info Loss) */}
      <Suspense
        fallback={
          <PanelFallback
            label={tx(
              "Loading 3 one-click demo scenarios & 10-step freight workflow…",
              "正在加载三大一键演示案例与十步货代流程…",
              "正在載入三大一鍵演示案例與十步貨代流程…"
            )}
            minHeightClass="min-h-[420px]"
          />
        }
      >
        <CarrierSlotRadarPanel viewMode="overview" onNavigate={onNavigate} />
      </Suspense>
    </div>
  );
}
