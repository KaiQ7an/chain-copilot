import { Suspense, lazy } from "react";
import {
  AlertTriangle,
  BarChart3,
  Gauge,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import type { NavigateOptions } from "../App";
import { KpiCard, PanelFallback } from "../components/ui";
import { useI18n } from "../i18n";
import type { MetricsResponse } from "../types";

const CarrierSlotRadarPanel = lazy(() =>
  import("../components/CarrierSlotRadarPanel").then((m) => ({
    default: m.CarrierSlotRadarPanel,
  }))
);

export type DeepLinkPage = "operations" | "risk" | "optimizer" | "simulation" | "copilot";

interface Props {
  metrics: MetricsResponse | null;
  onNavigate: (page: DeepLinkPage, opts?: string | NavigateOptions) => void;
}

export function ExecutiveOverviewPage({ metrics, onNavigate }: Props) {
  const { t, lang } = useI18n();
  const isZhCN = lang === "zh-CN";
  const isZhTW = lang === "zh-TW";
  const tx = (en: string, cn: string, tw: string) => (isZhTW ? tw : isZhCN ? cn : en);

  const prodModel = metrics?.model_metrics?.models.find(
    (m) => m.model === metrics.model_metrics?.selected_model
  );
  const isFallbackData =
    metrics?.data_prep_report?.data_source != null &&
    metrics.data_prep_report.data_source !== "kaggle_dataco_real_csv";

  const ragEvalModeDisplay =
    metrics?.rag_eval?.embedding_mode === "online_openai_embedding"
      ? tx("Eval: Online", "评测：在线向量", "評測：線上向量")
      : metrics?.rag_eval
        ? tx("Eval: Local ONNX", "评测：本地 ONNX", "評測：本地 ONNX")
        : "—";

  const enR3 = metrics?.rag_eval?.modes.hybrid_rrf?.EN_paraphrased?.recall_at_3;
  const zhR3 = metrics?.rag_eval?.modes.hybrid_rrf?.ZH_crosslingual?.recall_at_3;

  return (
    <div className="space-y-3.5">
      {/* Compact Transparent Dataset Source Notice (keeps 1366x768 fold intact without hiding disclosure) */}
      {isFallbackData && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-2.5 rounded-xl border border-[#F3BA69] bg-[#261E14] px-3.5 py-2.5 text-xs text-[#ECF2F8]"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-[#F3BA69]" aria-hidden="true" />
          <span className="font-semibold text-[#F3BA69]">
            {tx(
              `Offline Fixture (${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} orders)`,
              `离线同构样本（${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} 单）`,
              `離線同構樣本（${metrics?.data_prep_report?.aggregation_stats.clean_orders.toLocaleString()} 單）`
            )}
          </span>
          <span className="text-[#ABC0D2]">
            {tx(
              "Local Kaggle CSV not mounted; operational risk telemetry runs on the schema fixture while 147-day CVaR95/SAA audits load frozen evidence from docs/audit/.",
              "本地未挂载 Kaggle CSV；实时风险基于同构样本，147 天 CVaR95 / SAA 读取已冻结的 docs/audit/ 审计证据。",
              "本地未掛載 Kaggle CSV；即時風險基於同構樣本，147 天 CVaR95 / SAA 讀取已凍結的 docs/audit/ 審計證據。"
            )}
          </span>
        </div>
      )}

      {/* 3:3:2:2 Weighted KPI Strip — Business Risk Left, Model & Eval RAG Right */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-10">
        <KpiCard
          className="xl:col-span-3 !p-3.5"
          label={t.kpiHighRiskLabel}
          value={
            metrics
              ? `${metrics.kpis.high_risk_count} / ${metrics.kpis.operational_orders}`
              : "—"
          }
          subtext={
            metrics
              ? tx(
                  `Orders ≥70% calibrated late prob (${metrics.kpis.avg_calibrated_risk_pct.toFixed(1)}% avg)`,
                  `延误概率 ≥70%（均值 ${metrics.kpis.avg_calibrated_risk_pct.toFixed(1)}%）`,
                  `延誤機率 ≥70%（均值 ${metrics.kpis.avg_calibrated_risk_pct.toFixed(1)}%）`
                )
              : t.loadingTelemetry
          }
          icon={<ShieldAlert className="h-4 w-4 text-[#FF929C]" aria-hidden="true" />}
          tone="danger"
          size="primary"
        />

        <KpiCard
          className="xl:col-span-3 !p-3.5"
          label={tx("High-Risk Revenue Exposure", "高风险敞口销售额", "高風險敞口銷售額")}
          value={
            metrics
              ? `$${metrics.kpis.revenue_at_risk_usd.toLocaleString(undefined, {
                  maximumFractionDigits: 0,
                })}`
              : "—"
          }
          subtext={tx(
            "Sales exposed to ≥70% late risk (exposure ≠ realized loss)",
            "订单销售总额敞口（非已实现损失，用于评估优先级）",
            "訂單銷售總額敞口（非已實現損失，用於評估優先級）"
          )}
          icon={<TrendingUp className="h-4 w-4" aria-hidden="true" />}
          tone="neutral"
          size="primary"
        />

        <KpiCard
          className="xl:col-span-2 !p-3.5"
          label={t.kpiModelLabel}
          value={prodModel ? `AUC ${prodModel.roc_auc.toFixed(3)}` : "—"}
          subtext={
            prodModel
              ? `Brier ${prodModel.brier_score.toFixed(4)} · ECE ${prodModel.ece.toFixed(4)}`
              : "—"
          }
          icon={<Gauge className="h-4 w-4" aria-hidden="true" />}
          tone="neutral"
          size="secondary"
        />

        <KpiCard
          className="xl:col-span-2 !p-3.5"
          label={tx("50-Query RAG Benchmark", "50 题 RAG 评测基准", "50 題 RAG 評測基準")}
          value={ragEvalModeDisplay}
          subtext={
            metrics?.rag_eval
              ? `EN R@3=${enR3 != null ? enR3.toFixed(2) : "—"} · ZH R@3=${zhR3 != null ? zhR3.toFixed(2) : "—"}`
              : tx("Raw-score abstention gate", "原始分拒答门", "原始分拒答門")
          }
          icon={<BarChart3 className="h-4 w-4" aria-hidden="true" />}
          tone="neutral"
          size="secondary"
        />
      </div>

      {/* Above-the-Fold 3 One-Click Disruption Scenarios + 5-Part Decision Packet + 10-Step Workflow */}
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
