import { Fragment, Suspense, lazy, useEffect, useId, useMemo, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  Cpu,
  Download,
  Gauge,
  Info,
  RotateCcw,
  Search,
  ShieldAlert,
  Upload,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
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
import { KpiCard, Panel, PanelFallback, RiskBadge } from "../components/ui";
import { useI18n } from "../i18n";
import type {
  MetricsResponse,
  OrderInspectResponse,
  OrderRecord,
  RiskLevel,
} from "../types";

const MethodologyDetailsPanel = lazy(() =>
  import("../components/MethodologyDetailsPanel").then((m) => ({
    default: m.MethodologyDetailsPanel,
  }))
);

interface Props {
  metrics: MetricsResponse;
  orders: OrderRecord[];
  selectedOrderId: string;
  customOrders: OrderRecord[] | null;
  customFilename: string | null;
  uploadWarnings: string[];
  onSelectOrder: (id: string) => void;
  onUploadCustomOrders: (payload: {
    items: OrderRecord[];
    filename: string;
    warnings: string[];
  }) => void;
  onResetCustomOrders: () => void;
  onOpenCopilot: (orderId: string) => void;
  onOpenOptimizer: () => void;
}

function shortFeatureLabel(feature: string, isZhCN: boolean, isZhTW: boolean): string {
  const zhMap: Record<string, [string, string]> = {
    "Days for shipment (scheduled)": ["计划发货天数", "計畫發貨天數"],
    "Order Item Discount Rate": ["折扣率", "折扣率"],
    "Order Item Product Price": ["商品单价", "商品單價"],
    "Order Item Quantity": ["件数", "件數"],
    "Customer Segment": ["客户分层", "客戶分層"],
    "Department Name": ["品类部门", "品類部門"],
    "Category Name": ["商品品类", "商品品類"],
    "Order Region": ["订单区域", "訂單區域"],
    "Shipping Mode": ["运输方式", "運輸方式"],
    order_dayofweek: ["下单星期", "下單星期"],
    order_month: ["下单月份", "下單月份"],
    Latitude: ["纬度", "緯度"],
    Longitude: ["经度", "經度"],
    Sales: ["销售额", "銷售額"],
  };
  if (isZhCN || isZhTW) {
    const pair = zhMap[feature];
    if (pair) return isZhTW ? pair[1] : pair[0];
  }
  const enMap: Record<string, string> = {
    "Days for shipment (scheduled)": "Sched. Days",
    "Order Item Discount Rate": "Discount Rate",
    "Order Item Product Price": "Unit Price",
    "Order Item Quantity": "Item Qty",
    "Customer Segment": "Cust. Segment",
    "Department Name": "Department",
    "Category Name": "Category",
    "Order Region": "Order Region",
    "Shipping Mode": "Ship Mode",
    order_dayofweek: "Order Weekday",
    order_month: "Order Month",
  };
  return enMap[feature] ?? (feature.length > 16 ? `${feature.slice(0, 15)}…` : feature);
}

export function RiskIntelligencePage({
  metrics,
  orders,
  selectedOrderId,
  customOrders,
  customFilename,
  uploadWarnings,
  onSelectOrder,
  onUploadCustomOrders,
  onResetCustomOrders,
  onOpenCopilot,
  onOpenOptimizer,
}: Props) {
  const { t, lang } = useI18n();
  const isZhCN = lang === "zh-CN";
  const isZhTW = lang === "zh-TW";
  const tx = (en: string, cn: string, tw: string) => (isZhTW ? tw : isZhCN ? cn : en);

  const tableCaptionId = useId();
  const searchId = useId();
  const searchHintId = useId();
  const riskFilterId = useId();

  const activeOrders = customOrders ?? orders;

  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState<"ALL" | RiskLevel>("ALL");
  const [expandedOrderId, setExpandedOrderId] = useState<string | null>(
    selectedOrderId || (activeOrders[0]?.order_id ?? null)
  );
  const [inspectCache, setInspectCache] = useState<Record<string, OrderInspectResponse>>({});
  const [inspectLoading, setInspectLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [methodologyOpen, setMethodologyOpen] = useState(false);

  // Truthful dataset source label aligned with Overview & backend data_prep_report
  const rawSource = metrics.data_prep_report?.data_source;
  const defaultDatasetLabel =
    rawSource === "kaggle_dataco_real_csv"
      ? tx("Real DataCo Held-Out", "真实 DataCo 留出集", "真實 DataCo 留出集")
      : rawSource != null
        ? tx("Offline Fixture Sample", "离线同构样本", "離線同構樣本")
        : tx("Unknown Dataset", "未知数据集", "未知資料集");

  const activeDatasetBadge = customOrders
    ? `CSV: ${customFilename} (${customOrders.length})`
    : defaultDatasetLabel;

  const resetBtnLabel =
    rawSource === "kaggle_dataco_real_csv"
      ? t.resetDataCoBtn(customFilename ?? "CSV", customOrders?.length ?? 0)
      : tx(
          `Reset to Offline Fixture (${customFilename ?? "CSV"}: ${customOrders?.length ?? 0})`,
          `恢复离线同构样本（${customFilename ?? "CSV"}：${customOrders?.length ?? 0} 单）`,
          `恢復離線同構樣本（${customFilename ?? "CSV"}：${customOrders?.length ?? 0} 單）`
        );

  useEffect(() => {
    if (!expandedOrderId || inspectCache[expandedOrderId]) return;
    let active = true;
    setInspectLoading(true);
    const customMatch = customOrders?.find((o) => o.order_id === expandedOrderId);
    const req = customMatch
      ? api.inspectCustomOrder(customMatch)
      : api.inspectOrder(expandedOrderId);
    req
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
  }, [expandedOrderId, inspectCache, customOrders]);

  const filteredOrders = useMemo(() => {
    const q = search.trim().toLowerCase();
    return activeOrders.filter((o) => {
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
  }, [activeOrders, search, riskFilter]);

  const handleCsvUpload = async (file: File) => {
    setUploading(true);
    setUploadError(null);
    try {
      const csvText = await file.text();
      const res = await api.uploadOrdersCsv({ filename: file.name, csv_text: csvText });
      setInspectCache({});
      setExpandedOrderId(res.items[0]?.order_id ?? null);
      onUploadCustomOrders({
        items: res.items,
        filename: res.filename,
        warnings: res.warnings,
      });
    } catch (err) {
      setUploadError(sanitizeCaughtError(err, lang));
    } finally {
      setUploading(false);
    }
  };

  const toggleExpand = (orderId: string) => {
    onSelectOrder(orderId);
    setExpandedOrderId((prev) => (prev === orderId ? null : orderId));
  };

  const prodModel = metrics.model_metrics?.models.find(
    (m) => m.model === metrics.model_metrics?.selected_model
  );
  const enR3 = metrics.rag_eval?.modes.hybrid_rrf?.EN_paraphrased?.recall_at_3;
  const zhR3 = metrics.rag_eval?.modes.hybrid_rrf?.ZH_crosslingual?.recall_at_3;
  const highRiskCount = activeOrders.filter((o) => o.risk_level === "High").length;

  return (
    <div className="space-y-4">
      {/* Equal-Width 2-KPI Row + Aligned Secondary Action */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-stretch">
        <div className="grid flex-1 grid-cols-1 gap-4 sm:grid-cols-2">
          <KpiCard
            label={t.kpiModelLabel}
            value={prodModel ? `AUC ${prodModel.roc_auc.toFixed(3)}` : "—"}
            subtext={
              prodModel
                ? `Brier ${prodModel.brier_score.toFixed(4)} · ECE ${prodModel.ece.toFixed(4)} (Isotonic)`
                : "—"
            }
            icon={<Gauge className="h-4 w-4" aria-hidden="true" />}
            size="secondary"
          />
          <KpiCard
            label={t.kpiHighRiskLabel}
            value={
              customOrders
                ? `${highRiskCount} / ${activeOrders.length}`
                : `${metrics.kpis.high_risk_count} / ${metrics.kpis.operational_orders}`
            }
            subtext={tx(
              `Calibrated late prob ≥70% (${activeDatasetBadge})`,
              `校准延误概率 ≥70%（${activeDatasetBadge}）`,
              `校準延誤機率 ≥70%（${activeDatasetBadge}）`
            )}
            icon={<ShieldAlert className="h-4 w-4 text-[#FF929C]" aria-hidden="true" />}
            tone="danger"
            size="secondary"
          />
        </div>

        <div className="flex items-center lg:shrink-0">
          <button type="button" onClick={onOpenOptimizer} className="cc-btn-secondary w-full lg:w-auto">
            <Cpu className="h-4 w-4 text-[#38BDF8]" aria-hidden="true" />
            <span>
              {tx("Optimize Cohort in CP-SAT", "带入 CP-SAT 优化器", "帶入 CP-SAT 最佳化器")}
            </span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Unified Triage Panel with Single Consolidated Toolbar */}
      <Panel title={t.triageTitle} subtitle={t.triageSubtitle}>
        {/* Consolidated Data Source, CSV Upload, Search & Risk Tier Filter Bar */}
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#293B4D] bg-[#111927] p-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-[#293B4D] bg-[#0D131F] px-2.5 py-1 font-mono text-xs text-[#ABC0D2]">
              {activeDatasetBadge}
            </span>
            <label className="cc-btn-primary cursor-pointer">
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{uploading ? t.scoringCsvBtn : t.uploadCsvBtn}</span>
              <input
                type="file"
                accept=".csv,text/csv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void handleCsvUpload(f);
                  e.target.value = "";
                }}
              />
            </label>
            <a
              href="/api/orders/template"
              download="chain_copilot_orders_template.csv"
              className="cc-btn-secondary"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t.csvTemplateBtn}</span>
            </a>
            {customOrders && (
              <button
                type="button"
                onClick={() => {
                  setInspectCache({});
                  setExpandedOrderId(orders[0]?.order_id ?? null);
                  onResetCustomOrders();
                }}
                className="cc-btn-secondary border-[#F3BA69] text-[#F3BA69]"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{resetBtnLabel}</span>
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <label htmlFor={searchId} className="sr-only">
                {tx("Search orders", "搜索订单", "搜尋訂單")}
              </label>
              <span id={searchHintId} className="sr-only">
                {tx(
                  "Search by order ID, region, market, category, or shipping mode.",
                  "支持按订单号、区域、市场、品类或运输方式筛选。",
                  "支援依訂單編號、區域、市場、品類或運輸方式篩選。"
                )}
              </span>
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#92A8BC]"
                aria-hidden="true"
              />
              <input
                id={searchId}
                type="search"
                aria-describedby={searchHintId}
                title={tx(
                  "Filter by order ID, region, market, category, or shipping mode",
                  "支持按订单号、区域、市场、品类或运输方式筛选",
                  "支援依訂單編號、區域、市場、品類或運輸方式篩選"
                )}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t.searchPlaceholder}
                className="cc-control w-48 !pl-8 sm:w-56"
              />
            </div>
            <div>
              <label htmlFor={riskFilterId} className="sr-only">
                {tx("Filter by risk level", "按风险等级筛选", "依風險等級篩選")}
              </label>
              <select
                id={riskFilterId}
                value={riskFilter}
                onChange={(e) => setRiskFilter(e.target.value as "ALL" | RiskLevel)}
                className="cc-control"
              >
                <option value="ALL">{t.allRiskTiers}</option>
                <option value="High">{t.riskHighOpt}</option>
                <option value="Medium">{t.riskMedOpt}</option>
                <option value="Low">{t.riskLowOpt}</option>
              </select>
            </div>
          </div>
        </div>

        {uploadError && (
          <div
            role="alert"
            className="mb-3 rounded-lg border border-[#FF929C] bg-[#2B1720] px-3.5 py-2.5 text-xs text-[#ECF2F8]"
          >
            {uploadError}
          </div>
        )}

        {uploadWarnings.length > 0 && (
          <div
            role="status"
            className="mb-3 rounded-lg border border-[#F3BA69] bg-[#261E14] px-3.5 py-2.5 text-xs text-[#ECF2F8]"
          >
            {tx("CSV Auto-Normalization Notes: ", "CSV 自动规整提示：", "CSV 自動規整提示：")}
            {uploadWarnings.slice(0, 4).join(" · ")}
          </div>
        )}

        {filteredOrders.length === 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#293B4D] bg-[#111927] p-4 text-xs text-[#ABC0D2]">
            <span>
              {tx(
                "No orders match the current search or risk filter.",
                "没有匹配当前搜索或风险筛选条件的订单。",
                "沒有符合目前搜尋或風險篩選條件的訂單。"
              )}
            </span>
            <button
              type="button"
              onClick={() => {
                setSearch("");
                setRiskFilter("ALL");
              }}
              className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-xs"
            >
              {tx("Clear filters", "清除筛选", "清除篩選")}
            </button>
          </div>
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby={tableCaptionId}
            className="table-wrapper"
          >
            <table className="cc-table cc-num">
              <caption id={tableCaptionId} className="sr-only">
                {tx(
                  "Scored orders with calibrated late delivery risk probabilities and expandable SHAP diagnostics",
                  "带校准延误概率与可展开 SHAP 诊断的订单风险列表",
                  "帶校準延誤機率與可展開 SHAP 診斷的訂單風險列表"
                )}
              </caption>
              <thead>
                <tr>
                  <th scope="col" className="text-left whitespace-nowrap">
                    {t.colOrderId}
                  </th>
                  <th scope="col" className="text-left whitespace-nowrap">
                    {t.colRegionMarket}
                  </th>
                  <th scope="col" className="text-left whitespace-nowrap">
                    {t.colShippingMode}
                  </th>
                  <th scope="col" className="text-right whitespace-nowrap">
                    {t.colSchedDays}
                  </th>
                  <th scope="col" className="text-right whitespace-nowrap">
                    {t.colSales}
                  </th>
                  <th scope="col" className="text-right whitespace-nowrap">
                    {t.colCalRisk}
                  </th>
                  <th scope="col" className="text-left whitespace-nowrap">
                    {t.colTier}
                  </th>
                  <th scope="col" className="text-right whitespace-nowrap">
                    {t.colAction}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#293B4D]">
                {filteredOrders.slice(0, 30).map((order) => {
                  const isExpanded = expandedOrderId === order.order_id;
                  const detail = inspectCache[order.order_id];
                  const calPct = (order.calibrated_late_prob ?? 0) * 100;
                  const rawPct = (order.raw_late_prob ?? 0) * 100;
                  return (
                    <Fragment key={order.order_id}>
                      <tr className={isExpanded ? "bg-[#172235]" : ""}>
                        <th
                          scope="row"
                          className="whitespace-nowrap px-3 py-2.5 text-left font-mono text-xs font-semibold text-[#ECF2F8]"
                        >
                          <button
                            type="button"
                            aria-expanded={isExpanded}
                            onClick={() => toggleExpand(order.order_id)}
                            className="inline-flex items-center gap-1.5 text-left text-[#ECF2F8] hover:text-[#38BDF8]"
                          >
                            {isExpanded ? (
                              <ChevronDown className="h-3.5 w-3.5 text-[#38BDF8]" aria-hidden="true" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5 text-[#92A8BC]" aria-hidden="true" />
                            )}
                            <span>{order.order_id}</span>
                          </button>
                        </th>
                        <td data-label={t.colRegionMarket} className="whitespace-nowrap px-3 py-2.5 text-xs text-[#ABC0D2]">
                          {order["Order Region"]}
                          <span className="ml-1.5 text-[#92A8BC]">{order.Market}</span>
                        </td>
                        <td data-label={t.colShippingMode} className="whitespace-nowrap px-3 py-2.5 text-xs text-[#ECF2F8]">
                          {order["Shipping Mode"]}
                        </td>
                        <td data-label={t.colSchedDays} className="whitespace-nowrap px-3 py-2.5 text-right font-mono text-xs text-[#ABC0D2]">
                          {order["Days for shipment (scheduled)"]}d
                        </td>
                        <td data-label={t.colSales} className="whitespace-nowrap px-3 py-2.5 text-right font-mono text-xs text-[#ECF2F8]">
                          ${Number(order.Sales).toLocaleString(undefined, { maximumFractionDigits: 0 })}
                        </td>
                        <td data-label={t.colCalRisk} className="whitespace-nowrap px-3 py-2.5 text-right font-mono text-xs">
                          <div className="font-semibold text-[#ECF2F8]">{calPct.toFixed(1)}%</div>
                          <div className="text-xs text-[#92A8BC]">
                            {tx("raw", "原始", "原始")} {rawPct.toFixed(1)}%
                          </div>
                        </td>
                        <td data-label={t.colTier} className="whitespace-nowrap px-3 py-2.5">
                          <RiskBadge
                            level={order.risk_level}
                            labels={
                              isZhTW
                                ? { High: "高風險", Medium: "中風險", Low: "低風險" }
                                : isZhCN
                                  ? { High: "高风险", Medium: "中风险", Low: "低风险" }
                                  : undefined
                            }
                          />
                        </td>
                        <td data-label={t.colAction} className="whitespace-nowrap px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => onOpenCopilot(order.order_id)}
                            className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-xs"
                          >
                            <span>{t.askCopilotBtn}</span>
                            <ArrowRight className="h-3 w-3" aria-hidden="true" />
                          </button>
                        </td>
                      </tr>

                      {isExpanded && (
                        <tr className="bg-[#070B12] hover:!bg-[#070B12]">
                          <td colSpan={8} className="p-0 hover:!bg-[#070B12]">
                            <div className="sticky left-0 max-w-[calc(100vw-3rem)] border-t border-[#293B4D] p-4 lg:max-w-[calc(100vw-18rem)]">
                              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#ABC0D2]">
                                <span>
                                  <strong className="font-mono text-[#ECF2F8]">{order.order_id}</strong>{" "}
                                  · {order["Shipping Mode"]} · {order.Market} ·{" "}
                                  <strong className="font-mono text-[#ECF2F8]">
                                    {calPct.toFixed(1)}%
                                  </strong>
                                </span>
                                <span className="text-[#92A8BC]">
                                  {tx(
                                    "SHAP explains model behavior only — not causal intervention effects.",
                                    "SHAP 仅解释预测模型输出，不代表因果干预效果。",
                                    "SHAP 僅解釋預測模型輸出，不代表因果干預效果。"
                                  )}
                                </span>
                              </div>

                              {inspectLoading && !detail ? (
                                <div role="status" className="py-4 text-center text-xs text-[#92A8BC]">
                                  {t.computingShap}
                                </div>
                              ) : detail ? (
                                <div className="space-y-4">
                                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                                    {/* Actionable SHAP First */}
                                    <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-3.5">
                                      <div className="mb-2.5 flex items-start justify-between gap-2">
                                        <div>
                                          <h3 className="text-xs font-semibold text-[#ECF2F8]">
                                            {t.actionableShapTitle}
                                          </h3>
                                          <p className="text-xs text-[#92A8BC]">
                                            {detail.prediction.actionable_shap.group_label}
                                          </p>
                                        </div>
                                        <span className="cc-num rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5 font-mono text-xs font-semibold text-[#ECF2F8]">
                                          Σ{" "}
                                          {detail.prediction.actionable_shap.combined_shap_value >= 0
                                            ? "+"
                                            : ""}
                                          {detail.prediction.actionable_shap.combined_shap_value.toFixed(
                                            4
                                          )}
                                        </span>
                                      </div>
                                      <div className="space-y-2">
                                        {detail.prediction.actionable_shap.components.map((comp) => (
                                          <div
                                            key={comp.feature}
                                            className="flex items-center justify-between gap-2 rounded-lg border border-[#293B4D] bg-[#111927] px-3 py-2 text-xs"
                                          >
                                            <div className="min-w-0">
                                              <span className="font-medium text-[#ECF2F8]" title={comp.feature}>
                                                {shortFeatureLabel(comp.feature, isZhCN, isZhTW)}
                                              </span>
                                              <span className="ml-2 font-mono text-[#92A8BC]">
                                                = {String(comp.value)}
                                              </span>
                                            </div>
                                            <span
                                              className={`cc-num shrink-0 font-mono font-semibold ${
                                                comp.shap_value >= 0
                                                  ? "text-[#FF929C]"
                                                  : "text-[#6CD5B1]"
                                              }`}
                                            >
                                              {comp.shap_value >= 0 ? "↑ +" : "↓ "}
                                              {comp.shap_value.toFixed(4)}
                                            </span>
                                          </div>
                                        ))}
                                      </div>
                                    </div>

                                    {/* Contextual SHAP Second */}
                                    <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-3.5">
                                      <h3 className="mb-2 text-xs font-semibold text-[#ECF2F8]">
                                        {t.contextualShapTitle}
                                      </h3>
                                      <div className="h-44 w-full rounded bg-[#070C16] p-1">
                                        <ResponsiveContainer width="100%" height="100%">
                                          <BarChart
                                            data={detail.prediction.contextual_shap.map((c) => ({
                                              ...c,
                                              shortFeature: shortFeatureLabel(c.feature, isZhCN, isZhTW),
                                            }))}
                                            layout="vertical"
                                            margin={{ top: 4, right: 16, left: 6, bottom: 4 }}
                                          >
                                            <CartesianGrid
                                              strokeDasharray="3 3"
                                              stroke={CHART_COLORS.grid}
                                              horizontal={false}
                                            />
                                            <XAxis type="number" tick={CHART_AXIS_TICK} />
                                            <YAxis
                                              type="category"
                                              dataKey="shortFeature"
                                              interval={0}
                                              width={108}
                                              tick={CHART_AXIS_TICK}
                                            />
                                            <Tooltip
                                              cursor={{ fill: "rgba(104, 134, 157, 0.14)" }}
                                              {...CHART_TOOLTIP_STYLE}
                                              labelFormatter={(_label, payload) => {
                                                const item = payload?.[0]?.payload as
                                                  | { feature?: string; value?: string | number }
                                                  | undefined;
                                                return item?.feature
                                                  ? `${item.feature} = ${String(item.value ?? "")}`
                                                  : String(_label);
                                              }}
                                              formatter={(v: number) => [
                                                `${v >= 0 ? "+" : ""}${v.toFixed(4)}`,
                                                "SHAP",
                                              ]}
                                            />
                                            <ReferenceLine x={0} stroke="#68869D" />
                                            <Bar
                                              dataKey="shap_value"
                                              radius={[0, 3, 3, 0]}
                                              isAnimationActive={false}
                                            >
                                              {detail.prediction.contextual_shap.map((entry, idx) => (
                                                <Cell
                                                  key={idx}
                                                  fill={
                                                    entry.shap_value >= 0
                                                      ? CHART_COLORS.danger
                                                      : CHART_COLORS.success
                                                  }
                                                />
                                              ))}
                                            </Bar>
                                          </BarChart>
                                        </ResponsiveContainer>
                                      </div>
                                    </div>
                                  </div>

                                  {/* Associational Counterfactual Tier Table */}
                                  <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-3.5">
                                    <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                                      <h3 className="text-xs font-semibold text-[#ECF2F8]">
                                        {t.counterfactualTitle}
                                      </h3>
                                      <span className="inline-flex items-center gap-1 text-xs text-[#F3BA69]">
                                        <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                                        {t.counterfactualWarn}
                                      </span>
                                    </div>
                                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                                      {detail.associational_counterfactuals.map((cf) => {
                                        const isBase =
                                          cf.counterfactual_shipping_mode ===
                                          cf.baseline_shipping_mode;
                                        return (
                                          <div
                                            key={cf.counterfactual_shipping_mode}
                                            className={`rounded-lg border p-2.5 text-xs ${
                                              isBase
                                                ? "border-[#68869D] bg-[#172235]"
                                                : "border-[#293B4D] bg-[#111927]"
                                            }`}
                                          >
                                            <div className="flex items-center justify-between font-semibold text-[#ECF2F8]">
                                              <span>{cf.counterfactual_shipping_mode}</span>
                                              <span className="font-mono text-xs text-[#92A8BC]">
                                                {cf.derived_scheduled_days}
                                                {t.schedSuffix}
                                              </span>
                                            </div>
                                            <div className="cc-num mt-1.5 flex items-baseline justify-between font-mono">
                                              <span className="text-sm font-semibold text-[#ECF2F8]">
                                                {(cf.counterfactual_calibrated_prob * 100).toFixed(1)}%
                                              </span>
                                              <span
                                                className={`text-xs ${
                                                  isBase
                                                    ? "text-[#92A8BC]"
                                                    : cf.calibrated_prob_delta <= 0
                                                      ? "text-[#6CD5B1]"
                                                      : "text-[#FF929C]"
                                                }`}
                                              >
                                                {isBase
                                                  ? t.currentTag
                                                  : `${cf.calibrated_prob_delta >= 0 ? "+" : ""}${(
                                                      cf.calibrated_prob_delta * 100
                                                    ).toFixed(1)} pp`}
                                              </span>
                                            </div>
                                          </div>
                                        );
                                      })}
                                    </div>
                                    <p className="mt-2 text-xs text-[#92A8BC]">
                                      {detail.confounding_caveat}
                                    </p>
                                  </div>
                                </div>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#92A8BC]">
          <span>{t.showingOrders(Math.min(30, filteredOrders.length), filteredOrders.length)}</span>
          <span>
            {t.targetLabel}: <code className="font-mono text-[#ABC0D2]">Late_delivery_risk</code>
          </span>
        </div>
      </Panel>

      {/* Methodology & Calibration Evidence (Default Collapsed with Live Summary Strip) */}
      <details
        open={methodologyOpen}
        className="cc-details rounded-xl border border-[#293B4D] bg-[#0D131F] p-4 sm:p-5"
        onToggle={(e) => setMethodologyOpen(e.currentTarget.open)}
      >
        <summary className="flex flex-wrap items-center justify-between gap-3 text-sm font-semibold text-[#ECF2F8]">
          <span>{t.methodologySummary}</span>
          <span className="cc-num flex flex-wrap items-center gap-2 font-mono text-xs font-normal text-[#ABC0D2]">
            <span className="rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5">
              AUC {prodModel ? prodModel.roc_auc.toFixed(3) : "—"}
            </span>
            <span className="rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5">
              ECE {prodModel ? prodModel.ece.toFixed(4) : "—"}
            </span>
            <span className="rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5">
              EN R@3 {enR3 != null ? enR3.toFixed(2) : "—"}
            </span>
            <span className="rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5">
              ZH R@3 {zhR3 != null ? zhR3.toFixed(2) : "—"}
            </span>
          </span>
        </summary>
        {methodologyOpen && (
          <Suspense
            fallback={
              <div className="mt-4 border-t border-[#293B4D] pt-4">
                <PanelFallback
                  label={tx(
                    "Loading calibration & evaluation audit panel…",
                    "正在加载校准曲线与评估审计面板…",
                    "正在載入校準曲線與評估審計面板…"
                  )}
                  minHeightClass="min-h-[220px]"
                />
              </div>
            }
          >
            <MethodologyDetailsPanel metrics={metrics} />
          </Suspense>
        )}
      </details>
    </div>
  );
}
