import { ApiClientError, auditMetadata, sanitizeAuditPath, sanitizeCaughtError } from "../api";
import { useEffect, useId, useMemo, useState } from "react";
import { AlertTriangle } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useI18n } from "../i18n";
import { CHART_AXIS_TICK, CHART_COLORS, CHART_TOOLTIP_STYLE } from "./chartTheme";
import { FieldControl, Panel, PanelSkeleton } from "./ui";

interface RemediationAudit {
  experiment_version?: string;
  load_source?: string;
  data_digest_details?: { short_digest: string };
  is_sample_business_parameters: boolean;
  parameter_source: string;
  sample_parameters_notice?: string;
  lane: string;
  days_evaluated: number;
  skipped_days: number;
  summary: {
    total_orders: number;
    normal_count: number;
    remediated_count: number;
    unresolved_count: number;
    fulfillment_rate_pct: number;
    unfulfilled_order_ratio: number;
    total_selling_revenue_usd: number;
    total_buying_cost_usd: number;
    total_remediation_cost_usd: number;
    total_sla_penalty_usd: number;
    total_unresolved_penalty_usd: number;
    total_cost_usd: number;
    net_gross_profit_usd: number;
    gross_margin_pct: number;
    gross_margin_change_pct: number;
  };
  action_counts: Record<string, number>;
  approval_counts: Record<string, number>;
  baseline_comparison: {
    optimal_vs_no_remediation: {
      total_cost_savings_usd: number;
      net_gross_profit_gain_usd: number;
      gross_margin_gain_pct: number;
      unresolved_orders_reduced: number;
      fulfillment_rate_gain_pct: number;
    };
  };
}

interface StressCell {
  net_gross_margin_pct?: number;
  mean_total_cost_usd: number;
  p95_total_cost_usd: number;
  cvar95_total_cost_usd: number;
  unfulfilled_order_ratio: number;
  gross_margin_change_pct: number;
}

interface CvarStressAudit {
  audit_mode?: string;
  scope?: string;
  selected?: { alpha: number };
  resolved_path?: string;
  splits?: Record<string, { days: number; orders: number; first_day: string; last_day: string }>;
  experiment_version?: string;
  load_source?: string;
  data_digest_details?: { short_digest: string };
  is_sample_business_parameters: boolean;
  parameter_source: string;
  days_evaluated: number;
  matrix: Record<string, Record<string, StressCell>>;
}

interface CustomSimResult {
  shock_type: string;
  severity: number;
  cvar_alpha: number;
  days_evaluated: number;
  baseline_no_remediation: StressCell;
  static_heuristic_remediation: StressCell;
  custom_cvar_policy: StressCell;
}

const ACTION_LABELS: Record<string, { en: string; zh: string }> = {
  A: { en: "A: Wait Release", zh: "A: 等待原舱位释放" },
  B: { en: "B: Switch Carrier", zh: "B: 更换承运人" },
  C: { en: "C: Spot Slots", zh: "C: 采购现货舱位" },
  D: { en: "D: Next Sailing", zh: "D: 延至下一航次" },
  E: { en: "E: Split Cargo", zh: "E: 拆分货物运输" },
  F: { en: "F: Sea-to-Air", zh: "F: 海运转空运" },
};

const SCENARIO_LABELS: Record<string, { en: string; zh: string }> = {
  nominal: { en: "Nominal (Baseline)", zh: "常规基准" },
  demand_surge: { en: "Demand Surge (1.56×/2.20×)", zh: "需求激增 (1.56×/2.20×)" },
  slot_reduction: { en: "Slot Reduction (-50%)", zh: "舱位缩减 (-50%)" },
  freight_rate_spike: { en: "Freight Rate Spike", zh: "运价飙升" },
  sailing_cancellation: { en: "Sailing Cancellation", zh: "航次取消" },
};

const POLICY_LABELS: Record<string, { en: string; zh: string }> = {
  baseline_no_remediation: { en: "No Remediation (Baseline)", zh: "无补救基线" },
  static_heuristic_remediation: { en: "Static Heuristic", zh: "固定顺序启发式" },
  risk_neutral_expected: { en: "Risk-Neutral Expected", zh: "风险中性期望优化" },
  cvar95_balanced: { en: "CVaR95 Balanced", zh: "CVaR95 均衡风险厌恶" },
  cvar95_conservative: { en: "CVaR95 Conservative", zh: "CVaR95 保守风险厌恶" },
  validation_selected: { en: "Validation-Selected Policy", zh: "验证集选定策略" },
};

function formatPolicyName(
  key: string,
  tx: (en: string, cn: string, tw?: string) => string
): string {
  const found = POLICY_LABELS[key];
  if (found) return tx(found.en, found.zh);
  return key;
}

function readableSourceLabel(src: string | undefined, tx: ReturnType<typeof useI18n>["tx"]): string {
  if (!src) return tx("Audit Source", "审计来源", "審計來源");
  if (src === "frozen_docs_audit" || src === "frozen") {
    return tx("Frozen Audit", "已冻结审计", "已凍結審計");
  }
  if (src === "rebuilt_artifacts_dir" || src === "rebuilt") {
    return tx("Rebuilt Artifacts", "本地重建产物", "本地重建產物");
  }
  if (src === "auto") return tx("Auto Resolved", "自动解析", "自動解析");
  return tx("Audit Snapshot", "审计快照", "審計快照");
}

function readableParamSource(src: string | undefined, tx: ReturnType<typeof useI18n>["tx"]): string {
  if (!src) return tx("Sample Parameters", "示例参数", "示例參數");
  if (src === "illustrative_tianjin_europe_sample") {
    return tx("Sample Tianjin–Europe Rates", "天津–欧洲示例费率", "天津–歐洲示例費率");
  }
  return tx("Sample Business Parameters", "示例业务参数", "示例業務參數");
}

export function RemediationStressPanel({
  zh: _zh,
  selectedScenario,
  onScenarioChange,
}: {
  zh: boolean;
  selectedScenario?: string;
  onScenarioChange?: (scenario: string) => void;
}) {
  const { lang, tx } = useI18n();

  const modeId = useId();
  const sourceId = useId();
  const shockId = useId();
  const sevId = useId();
  const alphaId = useId();

  const [rem, setRem] = useState<RemediationAudit | null>(null);
  const [cvar, setCvar] = useState<CvarStressAudit | null>(null);
  const [cvarLoading, setCvarLoading] = useState(true);
  const [mode, setMode] = useState("isolated");
  const [source, setSource] = useState("frozen");
  const [auditError, setAuditError] = useState("");
  const [simError, setSimError] = useState("");
  const [localScenario, setLocalScenario] = useState<string>(selectedScenario ?? "demand_surge");

  // Independent 37-day explorer controls (strictly decoupled from matrix scenario!)
  const [simShock, setSimShock] = useState<string>("demand_surge");
  const [simSev, setSimSev] = useState<string>("1.0");
  const [simAlpha, setSimAlpha] = useState<string>("0.5");
  const [simRes, setSimRes] = useState<CustomSimResult | null>(null);
  const [simRunMode, setSimRunMode] = useState<string>("isolated");
  const [simBusy, setSimBusy] = useState(false);

  useEffect(() => {
    if (selectedScenario) setLocalScenario(selectedScenario);
  }, [selectedScenario]);

  const scenario = selectedScenario ?? localScenario;
  const setScenario = (next: string) => {
    setLocalScenario(next);
    onScenarioChange?.(next);
  };

  useEffect(() => {
    fetch("/api/remediation/summary")
      .then((r) => (r.ok ? r.json() : null))
      .then(setRem)
      .catch(() => {});
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setCvar(null);
    setCvarLoading(true);
    setAuditError("");
    setSimRes(null);
    setSimError("");
    fetch(
      `/api/${mode === "isolated" ? "cvar-isolation" : "cvar-stress"}/summary?source=${source}`,
      { signal: controller.signal }
    )
      .then(async (r) => {
        if (!r.ok) {
          const text = await r.text().catch(() => r.statusText);
          throw new ApiClientError(r.status, text, lang);
        }
        return r.json();
      })
      .then(setCvar)
      .catch((e) => {
        if (e instanceof Error && e.name === "AbortError") return;
        setAuditError(sanitizeCaughtError(e, lang));
      })
      .finally(() => {
        if (!controller.signal.aborted) setCvarLoading(false);
      });
    return () => controller.abort();
  }, [mode, source, lang]);

  const actionChartData = useMemo(() => {
    if (!rem) return [];
    return (["A", "B", "C", "D", "E", "F"] as const).map((code) => ({
      code,
      label: tx(ACTION_LABELS[code].en, ACTION_LABELS[code].zh),
      orders: rem.action_counts[code] ?? 0,
    }));
  }, [rem, lang]);

  async function runCustomStress() {
    setSimBusy(true);
    setSimRes(null);
    setSimError("");
    try {
      const qs = new URLSearchParams({
        shock_type: simShock,
        severity: simSev,
        cvar_alpha: simAlpha,
        mode,
      });
      const res = await fetch(`/api/cvar-stress/simulate?${qs.toString()}`);
      if (!res.ok) {
        const text = await res.text().catch(() => res.statusText);
        throw new ApiClientError(res.status, text, lang);
      }
      const body = (await res.json()) as CustomSimResult;
      setSimRes(body);
      setSimRunMode(mode);
    } catch (e) {
      setSimError(sanitizeCaughtError(e, lang));
    } finally {
      setSimBusy(false);
    }
  }

  const availableScenarios = cvar ? Object.keys(cvar.matrix) : [];
  const activeScenarioKey =
    availableScenarios.length > 0 && !cvar?.matrix[scenario]
      ? availableScenarios[0]
      : scenario;
  const scenarioMatrix = cvar?.matrix?.[activeScenarioKey] ?? {};

  const simParamsChanged =
    simRes != null &&
    (simRes.shock_type !== simShock ||
      Number(simRes.severity) !== Number(simSev) ||
      Number(simRes.cvar_alpha) !== Number(simAlpha) ||
      simRunMode !== mode);

  const modeTitleLabel =
    mode === "isolated"
      ? tx("Isolated Retrospective", "严格隔离历史重分析", "嚴格隔離歷史重分析")
      : tx("Legacy Test-Informed Simulation", "历史测试模拟", "歷史測試模擬");

  const activeScenarioDisplay = SCENARIO_LABELS[activeScenarioKey]
    ? tx(SCENARIO_LABELS[activeScenarioKey].en, SCENARIO_LABELS[activeScenarioKey].zh)
    : activeScenarioKey;

  const cleanResolvedPath = sanitizeAuditPath(cvar?.resolved_path);

  return (
    <div className="space-y-6" data-testid="remediation-cvar">
      {/* 1. Header + Styled Audit Mode & Source Controls + Always-Visible Findings + P2 Matrix FIRST */}
      <Panel
        title={tx(
          `CVaR95 Extreme Stress Matrix (${modeTitleLabel} · ${activeScenarioDisplay})`,
          `CVaR95 极端压力测试矩阵（${modeTitleLabel} · ${activeScenarioDisplay}）`,
          `CVaR95 極端壓力測試矩陣（${modeTitleLabel} · ${activeScenarioDisplay}）`,
          `CVaR95 極端ストレス行列（${modeTitleLabel} · ${activeScenarioDisplay}）`,
          `Matriz de estrés extremo CVaR95 (${modeTitleLabel} · ${activeScenarioDisplay})`
        )}
        subtitle={tx(
          "147-day retrospective public DataCo stress audit using sample freight cost parameters (not corporate P&L or fresh external validation).",
          "147 天公开 DataCo 历史重分析，使用示例货代成本参数（非企业收益或全新外部验证）。",
          "147 天公開 DataCo 歷史重分析，使用示例貨代成本參數（非企業收益或全新外部驗證）。"
        )}
        right={
          <div className="flex flex-wrap items-end gap-4">
            <FieldControl id={modeId} label={tx("Audit Mode", "审计模式", "審計模式")}>
              <select
                id={modeId}
                aria-label={tx("Audit Mode", "审计模式", "審計模式")}
                className="cc-control"
                value={mode}
                disabled={simBusy}
                onChange={(e) => setMode(e.target.value)}
              >
                <option value="isolated">
                  {tx("Isolated retrospective", "严格隔离历史重分析", "嚴格隔離歷史重分析")}
                </option>
                <option value="legacy">
                  {tx(
                    "Legacy test-informed simulation",
                    "历史测试模拟（Legacy）",
                    "歷史測試模擬（Legacy）"
                  )}
                </option>
              </select>
            </FieldControl>

            <FieldControl id={sourceId} label={tx("Artifact Source", "审计来源", "審計來源")}>
              <select
                id={sourceId}
                aria-label={tx("Artifact Source", "资料来源", "資料來源")}
                className="cc-control"
                value={source}
                onChange={(e) => setSource(e.target.value)}
              >
                <option value="frozen">
                  {tx("Frozen (docs/audit)", "已冻结审计 (Frozen)", "已凍結審計 (Frozen)")}
                </option>
                <option value="rebuilt">
                  {tx("Rebuilt ($ARTIFACTS_DIR)", "本地重建 (Rebuilt)", "本地重建 (Rebuilt)")}
                </option>
                <option value="auto">
                  {tx("Auto (explicit resolution)", "自动解析 (Auto)", "自動解析 (Auto)")}
                </option>
              </select>
            </FieldControl>
          </div>
        }
      >
        {auditError && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-danger bg-danger-bg p-3 text-xs text-ink"
          >
            {auditError} — {tx("No legacy fallback.", "不会回退到 Legacy 模拟。", "不會回退至 Legacy 模擬。")}
          </div>
        )}

        {/* 2. Always-Visible Evidence Boundary & Key Negative Findings (path & splits collapsible inside) */}
        {cvar && (
          <div
            data-testid="audit-provenance"
            className="mb-4 rounded-lg border border-warning/40 bg-warning-bg p-3.5 text-xs text-ink"
          >
            <div className="flex flex-wrap items-start justify-between gap-4 md:flex-nowrap">
              <div className="flex min-w-0 flex-1 items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
                <div className="min-w-0 space-y-1">
                  <div className="font-semibold text-warning">
                    {mode === "isolated"
                      ? tx(
                          "Isolated Audit Findings & Methodological Boundaries",
                          "隔离审计核心发现与口径边界（常显）",
                          "隔離審計核心發現與口徑邊界（常顯）"
                        )
                      : tx(
                          "Legacy Simulation Disclosure (Test-Informed Reference)",
                          "历史测试模拟口径警示（Legacy · 含测试期信息）",
                          "歷史測試模擬口徑警示（Legacy · 含測試期資訊）"
                        )}
                  </div>
                  <p className="leading-5 text-ink">
                    {tx(
                      "Retrospective public DataCo reanalysis with illustrative costs (not realized enterprise profit). Fulfillment is not on-time delivery; margin delta is in percentage points (pp).",
                      "公开 DataCo 历史重分析；示例业务成本，非真实企业收益。履约率 (Fulfillment) 不等于准时签收，毛利变动单位为百分点 (pp)。",
                      "公開 DataCo 歷史重分析；示例業務成本，非真實企業收益。履約率 (Fulfillment) 不等於準時簽收，毛利變動單位為百分點 (pp)。"
                    )}
                  </p>
                  {mode === "isolated" && (
                    <p className="leading-5 text-warning">
                      {cvar.selected && (
                        <>
                          {tx(
                            `Validation-selected α=${cvar.selected.alpha} (identical bookings; no added benefit from risk weights). `,
                            `验证集选定 α=${cvar.selected.alpha}（与基线预订完全一致，风险权重无额外增益）；`,
                            `驗證集選定 α=${cvar.selected.alpha}（與基線預訂完全一致，風險權重無額外增益）；`,
                            `検証で選択した α=${cvar.selected.alpha}（予約は同一、リスク重みによる改善なし）。`,
                            `α=${cvar.selected.alpha} según validación (mismas reservas, sin mejora por ponderación de riesgo).`
                          )}
                        </>
                      )}
                      {tx(
                        "Under sailing cancellation, the locked policy costs more than the static heuristic; under demand surge, net margin remains negative.",
                        "航次取消冲击下，锁定策略成本高于固定启发式；需求激增下净毛利仍为负。",
                        "航次取消衝擊下，鎖定策略成本高於固定啟發式；需求激增下淨毛利仍為負。"
                      )}
                    </p>
                  )}
                </div>
              </div>
              <span
                title={auditMetadata(cvar.load_source ?? source)}
                className="shrink-0 rounded border border-divider bg-surface px-2.5 py-0.5 text-xs font-medium text-secondary"
              >
                {readableSourceLabel(cvar.load_source ?? source, tx)}
              </span>
            </div>

            <details className="cc-details mt-2.5 border-t border-divider pt-2 text-xs text-secondary">
              <summary className="font-medium text-ink">
                {tx(
                  "Expand audit artifact path & chronological split details",
                  "展开审计文件来源与时间切分明细",
                  "展開審計檔案來源與時間切分明細"
                )}
              </summary>
              <div className="mt-2 space-y-1 font-mono text-xs text-secondary">
                <div>
                  mode: {auditMetadata(cvar.audit_mode)} · source: {auditMetadata(cvar.load_source)} · scope: {auditMetadata(cvar.scope)}
                </div>
                {cleanResolvedPath ? (
                  <div className="break-all">path: {cleanResolvedPath}</div>
                ) : (
                  <div>
                    source_category: {readableSourceLabel(cvar.load_source ?? source, tx)}
                  </div>
                )}
                {cvar.splits &&
                  Object.entries(cvar.splits).map(([name, split]) => (
                    <div key={name}>
                      {name}: {split.first_day} → {split.last_day} ({split.days} days /{" "}
                      {split.orders.toLocaleString()} orders)
                    </div>
                  ))}
              </div>
            </details>
          </div>
        )}

        {/* 3. Five-Scenario Selector + P2 Stress Matrix (Visible Above the Fold) */}
        {cvarLoading ? (
          <PanelSkeleton
            label={tx(
              "Loading 147-day CVaR95 stress matrix…",
              "正在加载 147 天 CVaR95 压力矩阵…",
              "正在載入 147 天 CVaR95 壓力矩陣…"
            )}
            minHeightClass="min-h-[260px]"
            rows={5}
          />
        ) : cvar ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div
                className="flex flex-wrap gap-2"
                role="group"
                aria-label={tx("Stress scenarios", "极端冲击场景", "極端衝擊場景")}
              >
                {availableScenarios.map((sn) => {
                  const active = activeScenarioKey === sn;
                  return (
                    <button
                      key={sn}
                      type="button"
                      onClick={() => setScenario(sn)}
                      aria-pressed={active}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                        active
                          ? "border-accent bg-raised text-ink"
                          : "border-divider bg-field text-secondary hover:border-control-line"
                      }`}
                    >
                      {SCENARIO_LABELS[sn]
                        ? tx(SCENARIO_LABELS[sn].en, SCENARIO_LABELS[sn].zh)
                        : sn}
                    </button>
                  );
                })}
              </div>
              <span className="cc-num font-mono text-xs text-muted">
                {cvar.days_evaluated}d · {Object.keys(scenarioMatrix).length}{" "}
                {tx("policies", "个策略", "個策略")}
              </span>
            </div>

            <div
              tabIndex={0}
              role="region"
              aria-label={tx(
                "CVaR95 policy stress comparison matrix",
                "CVaR95 策略压力比较矩阵",
                "CVaR95 策略壓力比較矩陣"
              )}
              className="table-wrapper-matrix"
            >
              <table className="cc-table cc-num min-w-[780px]">
                <thead>
                  <tr>
                    <th scope="col" className="text-left">
                      {tx("Policy", "策略", "策略")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Mean Cost/d", "日均成本", "日均成本")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("P95 Cost/d", "P95 成本/d", "P95 成本/d")}
                    </th>
                    <th scope="col" className="text-right">
                      CVaR95/d
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Unfulfilled %", "未履约率", "未履約率")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Fulfilled %", "履约率", "履約率")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Net Margin %", "净毛利率", "淨毛利率")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Gross Margin Δ", "毛利变化 (pp)", "毛利變化 (pp)")}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-divider font-mono text-xs">
                  {Object.entries(scenarioMatrix).map(([pname, cell]) => {
                    const isValSelected = pname === "validation_selected";
                    return (
                      <tr key={pname}>
                        <th
                          scope="row"
                          title={pname}
                          className="px-3 py-2.5 text-left font-sans font-medium text-ink"
                        >
                          <span>{formatPolicyName(pname, tx)}</span>
                          {isValSelected && (
                            <span className="ml-2 inline-flex items-center gap-2 font-mono text-xs text-secondary">
                              <i className="cc-dot bg-accent" aria-hidden="true" />
                              VAL α={cvar.selected?.alpha ?? 0}
                            </span>
                          )}
                        </th>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap text-ink">
                          $
                          {cell.mean_total_cost_usd.toLocaleString(undefined, {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}
                        </td>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap text-secondary">
                          $
                          {cell.p95_total_cost_usd.toLocaleString(undefined, {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold whitespace-nowrap text-ink">
                          $
                          {cell.cvar95_total_cost_usd.toLocaleString(undefined, {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}
                        </td>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap text-secondary">
                          {(cell.unfulfilled_order_ratio * 100).toFixed(2)}%
                        </td>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap text-secondary">
                          {((1 - cell.unfulfilled_order_ratio) * 100).toFixed(2)}%
                        </td>
                        <td
                          className={`px-3 py-2.5 text-right whitespace-nowrap ${
                            (cell.net_gross_margin_pct ?? 0) < 0
                              ? "text-danger"
                              : "text-ink"
                          }`}
                        >
                          {cell.net_gross_margin_pct != null
                            ? `${cell.net_gross_margin_pct.toFixed(2)}%`
                            : "—"}
                        </td>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap text-secondary">
                          {cell.gross_margin_change_pct.toFixed(2)} pp
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}
      </Panel>

      {/* 4. P1 6-Action Freight Remediation Summary & Action Distribution (Own Provenance Label) */}
      {rem && (
        <Panel
          title={tx(
            "P1 6-Action Freight Remediation Summary (Actions A–F · 147-Day Nominal)",
            "P1 六类货代异常补救决策分布 (A–F · 147 天常规基准)",
            "P1 六類貨代異常補救決策分佈 (A–F · 147 天常規基準)"
          )}
          subtitle={tx(
            "Models 9,766 orders with sample Tianjin–Europe parameters (reported separately from the P2 stress matrix above).",
            "基于天津→欧洲示例参数核算 9,766 单（与上方 P2 冲击矩阵分属独立审计表，不代表上方所选冲击结果）。",
            "基於天津→歐洲示例參數核算 9,766 單（與上方 P2 衝擊矩陣分屬獨立審計表，不代表上方所選衝擊結果）。"
          )}
          right={
            <span
              title={`${auditMetadata(rem.parameter_source)} · ${auditMetadata(rem.load_source)}`}
              className="rounded border border-divider bg-field px-2.5 py-1 text-xs text-secondary"
            >
              {readableParamSource(rem.parameter_source, tx)} ·{" "}
              {readableSourceLabel(rem.load_source, tx)}
            </span>
          }
        >
          <div className="cc-num mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4 text-xs">
            <div className="rounded-lg border border-divider bg-field p-3">
              <div className="text-muted">
                {tx("Full 147-Day Fulfillment", "全量 147 天履约覆盖", "全量 147 天履約覆蓋")}
              </div>
              <div className="mt-1 font-mono text-xl font-semibold text-ink">
                {rem.summary.fulfillment_rate_pct.toFixed(2)}% ({rem.days_evaluated}d,{" "}
                {rem.skipped_days} {tx("skipped", "跳过", "略過", "除外", "omitidos")})
              </div>
              <div className="mt-1 font-mono text-xs text-muted">
                {tx("Normal", "正常", "正常", "通常", "Normal")} {rem.summary.normal_count.toLocaleString()} · {tx("Remediated", "已补救", "已補救", "対応済み", "Atendidos")}{" "}
                {rem.summary.remediated_count.toLocaleString()} · {tx("Unresolved", "未解决", "未解決", "未解決", "Pendientes")}{" "}
                {rem.summary.unresolved_count}
              </div>
            </div>

            <div className="rounded-lg border border-divider bg-field p-3">
              <div className="text-muted">
                {tx(
                  "Total Cost Savings vs No-Remediation",
                  "较无补救基线总成本节省",
                  "較無補救基線總成本節省"
                )}
              </div>
              <div className="mt-1 font-mono text-xl font-semibold text-success">
                +${rem.baseline_comparison.optimal_vs_no_remediation.total_cost_savings_usd.toLocaleString()}
              </div>
              <div className="mt-1 font-mono text-xs text-secondary">
                {tx("Fulfillment", "履约率", "履約率")} +
                {rem.baseline_comparison.optimal_vs_no_remediation.fulfillment_rate_gain_pct.toFixed(
                  2
                )}{" "}
                pp
              </div>
            </div>

            <div className="rounded-lg border border-divider bg-field p-3">
              <div className="text-muted">
                {tx("Net Gross Profit & Margin", "净毛利与毛利率变化", "淨毛利與毛利率變化")}
              </div>
              <div className="mt-1 font-mono text-xl font-semibold text-ink">
                ${rem.summary.net_gross_profit_usd.toLocaleString()} (
                {rem.summary.gross_margin_pct.toFixed(2)}%)
              </div>
              <div className="mt-1 font-mono text-xs text-success">
                +{rem.baseline_comparison.optimal_vs_no_remediation.gross_margin_gain_pct.toFixed(2)}{" "}
                pp · {tx("No Remediation", "无补救基准", "無補救基準")}
              </div>
            </div>

            <div className="rounded-lg border border-divider bg-field p-3">
              <div className="text-muted">
                {tx(
                  `Approval Authority (${rem.summary.remediated_count.toLocaleString()} Remediated)`,
                  `审批权限分布 (${rem.summary.remediated_count.toLocaleString()} 补救单)`,
                  `審批權限分佈 (${rem.summary.remediated_count.toLocaleString()} 補救單)`,
                  `承認権限（${rem.summary.remediated_count.toLocaleString()} 件対応）`,
                  `Autorización (${rem.summary.remediated_count.toLocaleString()} medidas)`
                )}
              </div>
              <div className="mt-1 space-y-0.5 font-mono text-xs text-secondary">
                {Object.entries(rem.approval_counts).map(([role, cnt]) => (
                  <div key={role} className="flex justify-between gap-2">
                    <span className="break-words">{tx(role, role)}</span>
                    <span className="text-ink">{cnt}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-divider bg-plot p-3">
            <div className="mb-2 text-xs font-medium text-secondary">
              {tx(
                "Remediated Orders by Action (Zero Baseline)",
                "补救订单动作分布（零基线，直接标值）",
                "補救訂單動作分佈（零基線，直接標值）"
              )}
            </div>
            <div className="h-48 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={actionChartData} margin={{ top: 18, right: 16, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="label" tick={CHART_AXIS_TICK} />
                  <YAxis domain={[0, "auto"]} tick={CHART_AXIS_TICK} />
                  <Tooltip {...CHART_TOOLTIP_STYLE} />
                  <Bar
                    dataKey="orders"
                    name={tx("Remediated Orders", "补救订单数", "補救訂單數")}
                    fill={CHART_COLORS.accent}
                    radius={[3, 3, 0, 0]}
                    isAnimationActive={false}
                  >
                    <LabelList
                      dataKey="orders"
                      position="top"
                      fill={CHART_COLORS.tickInk}
                      fontSize={12}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Panel>
      )}

      {/* 5. Independent 37-Day Exploratory Custom Stress Simulator */}
      <Panel
        title={tx(
          "Independent 37-Day Custom Stress Explorer",
          "独立 37 天自定义压力探索（不更新 147 天审计）",
          "獨立 37 天自訂壓力探索（不更新 147 天審計）"
        )}
        subtitle={tx(
          `Exploratory mode: ${modeTitleLabel}. Custom shock, severity, and α run on an isolated 37-day slice without updating the 147-day audit or validation selection.`,
          `当前探索模式：${modeTitleLabel}。自定义冲击、强度与 α 仅用于 37 天切片探索，不改变上方 147 天冻结审计或验证集选型。`,
          `目前探索模式：${modeTitleLabel}。自訂衝擊、強度與 α 僅用於 37 天切片探索，不改變上方 147 天凍結審計或驗證集選型。`,
          `探索モード：${modeTitleLabel}。衝撃・強度・α は独立 37 日間で計算し、147 日間の監査や検証結果は変更しません。`,
          `Exploración ${modeTitleLabel}. El evento, intensidad y α se aplican a 37 días aislados sin alterar la auditoría de 147 días ni la selección validada.`
        )}
      >
        {simError && (
          <p
            role="alert"
            className="mb-3 rounded-lg border border-danger bg-danger-bg p-3 text-xs text-ink"
          >
            {simError}
          </p>
        )}

        <form
          className="flex flex-wrap items-end gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void runCustomStress();
          }}
        >
          <FieldControl id={shockId} label={tx("Shock Type", "冲击类型", "衝擊類型")}>
            <select
              id={shockId}
              value={simShock}
              onChange={(e) => setSimShock(e.target.value)}
              className="cc-control"
            >
              <option value="demand_surge">
                {tx("Demand surge (demand_surge)", "需求激增 (demand_surge)", "需求激增 (demand_surge)")}
              </option>
              <option value="slot_reduction">
                {tx("Slot reduction (slot_reduction)", "舱位缩减 (slot_reduction)", "艙位縮減 (slot_reduction)")}
              </option>
              <option value="freight_rate_spike">
                {tx("Freight rate spike (freight_rate_spike)", "运价飙升 (freight_rate_spike)", "運價飆升 (freight_rate_spike)")}
              </option>
              <option value="sailing_cancellation">
                {tx("Sailing cancellation (sailing_cancellation)", "航次取消 (sailing_cancellation)", "航次取消 (sailing_cancellation)")}
              </option>
            </select>
          </FieldControl>

          <FieldControl id={sevId} label={tx("Severity (0.25–2.0)", "冲击强度 (0.25–2.0)", "衝擊強度 (0.25–2.0)")}>
            <input
              id={sevId}
              type="number"
              step="0.25"
              min="0.25"
              max="2.0"
              value={simSev}
              onChange={(e) => setSimSev(e.target.value)}
              className="cc-control w-28 font-mono"
            />
          </FieldControl>

          <FieldControl id={alphaId} label="CVaR α (0–1)">
            <input
              id={alphaId}
              type="number"
              step="0.1"
              min="0"
              max="1"
              value={simAlpha}
              onChange={(e) => setSimAlpha(e.target.value)}
              className="cc-control w-24 font-mono"
            />
          </FieldControl>

          <button
            type="submit"
            disabled={simBusy}
            data-testid="run-cvar-sim"
            className="cc-btn-primary"
          >
            {simBusy ? "…" : tx("Simulate Stress", "运行 37 天探索仿真", "執行 37 天探索模擬")}
          </button>
        </form>

        {simRes && (
          <div className="mt-4 space-y-3" data-testid="cvar-sim-result">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-secondary">
              <span className="font-mono">
                {tx("Executed params: ", "实测运行参数：", "實測執行參數：")}
                shock={simRes.shock_type} · severity={simRes.severity} · α={simRes.cvar_alpha} ·{" "}
                {simRes.days_evaluated}d ({simRunMode})
              </span>
              {simParamsChanged && (
                <span className="rounded border border-warning bg-warning-bg px-2 py-0.5 text-xs text-warning">
                  {tx("Inputs edited · stale result", "参数已修改 · 结果待重算", "參數已修改 · 結果待重算")}
                </span>
              )}
            </div>

            <div className="cc-num grid grid-cols-1 gap-4 sm:grid-cols-3 font-mono text-xs">
              {(
                [
                  [tx("No Remediation", "无补救基线", "無補救基線"), simRes.baseline_no_remediation],
                  [tx("Static Heuristic", "固定启发式", "固定啟發式"), simRes.static_heuristic_remediation],
                  [
                    `${tx("Custom CVaR", "自定义 CVaR", "自訂 CVaR")} (α=${simRes.cvar_alpha})`,
                    simRes.custom_cvar_policy,
                  ],
                ] as const
              ).map(([lbl, c]) => (
                <div
                  key={lbl}
                  className="rounded-lg border border-divider bg-field p-3"
                >
                  <div className="font-sans font-semibold text-ink">{lbl}</div>
                  <div className="mt-1.5 text-ink">
                    Mean ${c.mean_total_cost_usd.toFixed(0)} ·{" "}
                    <strong>CVaR95 ${c.cvar95_total_cost_usd.toFixed(0)}</strong>
                  </div>
                  <div className="mt-1 text-secondary">
                    Unfulfilled {(c.unfulfilled_order_ratio * 100).toFixed(2)}% · Margin Δ{" "}
                    {c.gross_margin_change_pct.toFixed(2)} pp
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}
