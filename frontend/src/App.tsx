import { Suspense, lazy, useEffect, useRef, useState } from "react";
import { ChevronDown, Globe, Monitor, Moon, Sun } from "lucide-react";
import { api, sanitizeCaughtError } from "./api";
import { PanelFallback } from "./components/ui";
import { SUPPORTED_LANGUAGES, useI18n, type LangCode } from "./i18n";
import { useTheme, type ThemePreference } from "./theme";
import type { HealthStatus, MetricsResponse, OrderRecord } from "./types";
import { APP_VERSION } from "./version";
import type { OperationsSubTab } from "./views/ShipmentOperationsPage";
import type { SimulationSubTab } from "./views/SimulationLabPage";

const ExecutiveOverviewPage = lazy(() =>
  import("./views/ExecutiveOverviewPage").then((m) => ({ default: m.ExecutiveOverviewPage }))
);
const ShipmentOperationsPage = lazy(() =>
  import("./views/ShipmentOperationsPage").then((m) => ({ default: m.ShipmentOperationsPage }))
);
const RiskIntelligencePage = lazy(() =>
  import("./views/RiskIntelligencePage").then((m) => ({ default: m.RiskIntelligencePage }))
);
const DecisionOptimizerPage = lazy(() =>
  import("./views/DecisionOptimizerPage").then((m) => ({ default: m.DecisionOptimizerPage }))
);
const SimulationLabPage = lazy(() =>
  import("./views/SimulationLabPage").then((m) => ({ default: m.SimulationLabPage }))
);
const CopilotPage = lazy(() =>
  import("./views/CopilotPage").then((m) => ({ default: m.CopilotPage }))
);

export type PageId =
  | "overview"
  | "operations"
  | "risk"
  | "optimizer"
  | "simulation"
  | "copilot";

export interface NavigateOptions {
  subTab?: string;
  matrixScenario?: string;
}

export default function App() {
  const { lang, setLang, t, tx } = useI18n();
  const { preference: themePref, systemTheme, setPreference: setThemePref } = useTheme();
  const isJa = lang === "ja";
  const isEs = lang === "es";

  const systemThemeLabel = systemTheme === "light" ? t.themeLight : t.themeDark;
  const themeOptions: {
    id: ThemePreference;
    label: string;
    title: string;
    icon: typeof Sun;
  }[] = [
    {
      id: "light",
      label: t.themeLight,
      title: t.themeLight,
      icon: Sun,
    },
    {
      id: "dark",
      label: t.themeDark,
      title: t.themeDark,
      icon: Moon,
    },
    {
      id: "system",
      label: t.themeSystem,
      title: `${t.themeSystem} (${systemThemeLabel})`,
      icon: Monitor,
    },
  ];

  const [page, setPage] = useState<PageId>("overview");
  const [operationsTab, setOperationsTab] = useState<OperationsSubTab>("radar");
  const [simulationTab, setSimulationTab] = useState<SimulationSubTab>("cvar");
  const [simulationScenario, setSimulationScenario] = useState<string>("demand_surge");
  const [selectedOrderId, setSelectedOrderId] = useState<string>("");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [customOrders, setCustomOrders] = useState<OrderRecord[] | null>(null);
  const [customFilename, setCustomFilename] = useState<string | null>(null);
  const [uploadWarnings, setUploadWarnings] = useState<string[]>([]);
  const [failure, setFailure] = useState<{ cause: unknown } | null>(null);
  const error = failure && sanitizeCaughtError(failure.cause, lang);
  const headingRef = useRef<HTMLHeadingElement | null>(null);
  const hasMountedRef = useRef(false);

  const navItems: { id: PageId; navLabel: string; label: string; subtitle: string }[] = [
    {
      id: "overview",
      navLabel: isJa ? "概要" : isEs ? "Resumen" : tx("Overview", "总览", "總覽"),
      label: t.navOverviewLabel,
      subtitle: t.pageSubtitleOverview,
    },
    {
      id: "operations",
      navLabel: isJa ? "輸送運用" : isEs ? "Operaciones" : tx("Operations", "货代运营", "貨代營運"),
      label: t.navOperationsLabel,
      subtitle: t.pageSubtitleOperations,
    },
    {
      id: "risk",
      navLabel: isJa ? "リスク" : isEs ? "Riesgo" : tx("Risk", "风险预测", "風險預測"),
      label: t.navRiskLabel,
      subtitle: t.pageSubtitleRisk,
    },
    {
      id: "optimizer",
      navLabel: isJa ? "最適化" : isEs ? "Optimizador" : tx("Optimizer", "决策优化", "決策最佳化"),
      label: t.navOptimizerLabel,
      subtitle: t.pageSubtitleOptimizer,
    },
    {
      id: "simulation",
      navLabel: isJa ? "シミュレーション" : isEs ? "Simulación" : tx("Simulation", "仿真实验", "模擬實驗"),
      label: t.navSimulationLabel,
      subtitle: t.pageSubtitleSimulation,
    },
    {
      id: "copilot",
      navLabel: isJa ? "AI 支援" : isEs ? "Copiloto" : tx("Copilot", "AI 助手", "AI 助手"),
      label: t.navCopilotLabel,
      subtitle: t.pageSubtitleCopilot,
    },
  ];

  useEffect(() => {
    Promise.all([api.health(), api.metrics(), api.orders({ limit: 60 })])
      .then(([h, m, o]) => {
        setHealth(h);
        setMetrics(m);
        setOrders(o.items);
        if (o.items.length > 0) {
          setSelectedOrderId((prev) => prev || o.items[0].order_id);
        }
      })
      .catch((err) => {
        setFailure({ cause: err });
      });
  }, []);

  // Cross-page navigation resets scroll position to top and focuses #main-heading
  useEffect(() => {
    if (!hasMountedRef.current) {
      hasMountedRef.current = true;
      return;
    }
    window.scrollTo({ top: 0, behavior: "auto" });
    headingRef.current?.focus({ preventScroll: true });
  }, [page]);

  // Keep selectedOrderId strictly synchronized with the active order cohort
  const activeOrdersList = customOrders ?? orders;
  useEffect(() => {
    if (activeOrdersList.length === 0) {
      if (selectedOrderId !== "") setSelectedOrderId("");
      return;
    }
    if (!activeOrdersList.some((o) => o.order_id === selectedOrderId)) {
      setSelectedOrderId(activeOrdersList[0].order_id);
    }
  }, [activeOrdersList, selectedOrderId]);

  const navigateTo = (target: PageId, subTabOrOpts?: string | NavigateOptions) => {
    const opts: NavigateOptions =
      typeof subTabOrOpts === "string" ? { subTab: subTabOrOpts } : (subTabOrOpts ?? {});
    if (target === "operations" && (opts.subTab === "radar" || opts.subTab === "lcl")) {
      setOperationsTab(opts.subTab);
    }
    if (
      target === "simulation" &&
      (opts.subTab === "cvar" ||
        opts.subTab === "saa" ||
        opts.subTab === "validation" ||
        opts.subTab === "online")
    ) {
      setSimulationTab(opts.subTab);
    }
    if (target === "simulation" && opts.matrixScenario) {
      setSimulationScenario(opts.matrixScenario);
    }
    setPage(target);
  };

  const currentMeta = navItems.find((n) => n.id === page) ?? navItems[0];
  const needsMetrics = page === "risk" || page === "optimizer";
  const showSingleOrderContext = page === "risk" && Boolean(selectedOrderId);

  const apiStatusText = health ? tx("API LIVE", "API 在线", "API 線上") : "…";
  const datasetTag = !health
    ? ""
    : health.data_source === "kaggle_dataco_real_csv"
      ? "DataCo"
      : tx("Fixture", "样本", "樣本");

  const footerNote = !health ? "—" : health.data_source !== "kaggle_dataco_real_csv"
    ? tx("Offline fixture · Illustrative analysis only · No auto-booking", "离线样本 · 仅供演示 · 不自动订舱", "離線樣本 · 僅供示範 · 不自動訂艙")
    : isJa
    ? "モデル指標（AUC・ECE・注文数）は検証済み DataCo ホールドアウト評価に基づきます。運賃・船腹レーダー・LCL 3D 積付・CVaR95 ストレス試験は過去再分析および例示パラメータであり、自動ブッキングは行いません。"
    : isEs
      ? "Las métricas del modelo (AUC, ECE, pedidos analizados) provienen de la evaluación verificada de DataCo; las tarifas de flete, el radar de espacios, la consolidación LCL 3D y las pruebas CVaR95 son reanálisis históricos y escenarios ilustrativos sin reserva automática."
      : tx(
          "Model metrics (AUC, ECE, analysed orders) reflect verified held-out DataCo evaluation; freight rates, slot radar, LCL 3D stowage, and CVaR95 stress matrices are historical reanalysis and illustrative demo parameters with zero auto-booking.",
          "模型指标（AUC、ECE 与分析订单数）来自已核实的 DataCo 留出集评测；运价、放舱雷达、LCL 3D 排箱与 CVaR95 压力矩阵为历史再分析与示例参数，所有操作均为只读决策建议，严禁自动订舱。",
          "模型指標（AUC、ECE 與分析訂單數）來自已核實的 DataCo 留出集評測；運價、放艙雷達、LCL 3D 排箱與 CVaR95 壓力矩陣為歷史再分析與示例參數，所有操作均為唯讀決策建議，嚴禁自動訂艙。"
        );

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      <a
        href="#main-heading"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-accent focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-accent-ink"
      >
        {tx("Skip to main content", "跳至主内容", "跳至主內容")}
      </a>

      {/* Minimal Sticky Top Header (Single semantic <nav> landmark across all viewports) */}
      <header className="sticky top-0 z-30 border-b border-divider bg-surface">
        <div className="mx-auto flex w-full max-w-[1200px] flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 sm:px-6 lg:flex-nowrap lg:py-4">
          {/* Brand Wordmark */}
          <button
            type="button"
            onClick={() => setPage("overview")}
            className="order-1 shrink-0 text-left text-xl font-semibold leading-none tracking-[-0.01em] text-ink sm:text-[20px]"
          >
            Chain<span className="text-accent">Copilot</span>
          </button>

          {/* Single Horizontal Navigation (inline center on >= 1024px, scrollable row on < 1024px) */}
          <nav
            aria-label={tx("Primary navigation", "主导航", "主導覽")}
            className="order-3 flex w-full min-w-0 items-center gap-4 overflow-x-auto border-t border-divider pt-2 lg:order-2 lg:w-auto lg:flex-1 lg:justify-center-safe lg:gap-4 lg:border-t-0 lg:pt-0"
          >
            {navItems.map(({ id, navLabel, label }) => {
              const active = page === id;
              return (
                <button
                  key={id}
                  type="button"
                  data-testid={`nav-${id}`}
                  title={label}
                  aria-current={active ? "page" : undefined}
                  onClick={() => setPage(id)}
                  className={`shrink-0 border-b-2 py-1 text-sm whitespace-nowrap transition-colors lg:text-[14px] ${
                    active
                      ? "border-accent font-semibold text-ink"
                      : "border-transparent font-normal text-muted hover:text-ink"
                  }`}
                >
                  {navLabel}
                </button>
              );
            })}
          </nav>

          {/* Compact Utility Cluster: Language + Theme Switcher + Status Tag */}
          <div className="order-2 flex shrink-0 items-center gap-2 lg:order-3">
            {/* 5-Language Selector */}
            <div className="relative">
              <label htmlFor="global-lang-select" className="sr-only">
                {t.languageLabel}
              </label>
              <Globe
                className="pointer-events-none absolute left-2 top-1/2 hidden h-3.5 w-3.5 -translate-y-1/2 text-muted sm:block"
                aria-hidden="true"
              />
              <select
                id="global-lang-select"
                value={lang}
                onChange={(e) => setLang(e.target.value as LangCode)}
                className="h-8 max-w-[94px] appearance-none rounded-lg border border-control-line bg-surface pl-2 pr-6 text-[12px] font-medium text-ink transition-colors hover:border-accent sm:max-w-none sm:pl-7"
              >
                {SUPPORTED_LANGUAGES.map((opt) => (
                  <option key={opt.code} value={opt.code}>
                    {lang === "zh-TW" && opt.code === "zh-CN" ? "簡體中文" : opt.nativeLabel}
                  </option>
                ))}
              </select>
              <ChevronDown
                className="pointer-events-none absolute right-1.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted"
                aria-hidden="true"
              />
            </div>

            {/* Light / Dark / System Theme Switcher */}
            <div
              role="radiogroup"
              aria-label={t.themeLabel}
              data-testid="theme-switcher"
              className="inline-flex items-center rounded-lg border border-divider bg-field p-0.5"
            >
              {themeOptions.map(({ id, label, title, icon: Icon }, idx) => {
                const checked = themePref === id;
                return (
                  <button
                    key={id}
                    type="button"
                    role="radio"
                    tabIndex={checked ? 0 : -1}
                    aria-checked={checked}
                    aria-label={title}
                    title={title}
                    data-testid={`theme-option-${id}`}
                    onClick={() => setThemePref(id)}
                    onKeyDown={(e) => {
                      let nextIdx: number | null = null;
                      if (e.key === "ArrowRight" || e.key === "ArrowDown") {
                        nextIdx = (idx + 1) % themeOptions.length;
                      } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
                        nextIdx = (idx - 1 + themeOptions.length) % themeOptions.length;
                      }
                      if (nextIdx !== null) {
                        e.preventDefault();
                        const nextId = themeOptions[nextIdx].id;
                        setThemePref(nextId);
                        const group = e.currentTarget.parentElement;
                        group
                          ?.querySelector<HTMLButtonElement>(`[data-testid="theme-option-${nextId}"]`)
                          ?.focus();
                      }
                    }}
                    className={`flex h-7 w-7 items-center justify-center rounded-md transition-colors ${
                      checked
                        ? "bg-surface text-accent shadow-[var(--card-shadow)] ring-1 ring-divider"
                        : "text-muted hover:text-ink"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span className="sr-only">{label}</span>
                  </button>
                );
              })}
            </div>

            {/* Minimal Status Tag */}
            <div
              className="cc-tag hidden xl:inline-flex"
              title={`${t.backendApi}: ${apiStatusText}${datasetTag ? ` · ${datasetTag}` : ""} · v${APP_VERSION}`}
            >
              <span
                className={`cc-dot ${health ? "bg-success" : "bg-warning"}`}
                aria-hidden="true"
              />
              <span className="cc-num font-medium text-ink">{apiStatusText}</span>
              <span className="cc-num text-muted">v{APP_VERSION}</span>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content Container (1200px centered, 8px/16px/24px spacing rhythm) */}
      <main className="mx-auto w-full max-w-[1200px] min-w-0 flex-1 px-4 py-6 sm:px-6">
        <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1
              ref={headingRef}
              id="main-heading"
              tabIndex={-1}
              className="text-[20px] font-semibold leading-7 tracking-[-0.01em] text-ink focus:outline-none"
            >
              {currentMeta.label}
            </h1>
            <p className="mt-1 text-[12px] leading-4 text-muted">{currentMeta.subtitle}</p>
          </div>

          {showSingleOrderContext && (
            <div className="cc-tag">
              <span>{t.activeOrderContext}:</span>
              <strong className="cc-num font-mono font-semibold text-ink">{selectedOrderId}</strong>
            </div>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="mb-6 rounded-lg border border-danger/40 bg-danger-bg p-4 text-[14px] text-ink"
          >
            {error} —{" "}
            {tx(
              "Ensure FastAPI is running and reachable via /api/health.",
              "请确认 FastAPI 后端已启动且 /api/health 可达。",
              "請確認 FastAPI 後端已啟動且 /api/health 可達。"
            )}
          </div>
        )}

        {needsMetrics && !metrics && !error ? (
          <PanelFallback label={t.loadingTelemetry} minHeightClass="min-h-[380px]" />
        ) : (
          <Suspense
            fallback={
              <PanelFallback
                label={t.loadingTelemetry}
                minHeightClass={page === "copilot" ? "min-h-[520px]" : "min-h-[360px]"}
              />
            }
          >
            {page === "overview" && (
              <ExecutiveOverviewPage
                uploaded={customOrders != null}
                metrics={metrics}
                orders={activeOrdersList}
                health={health}
                onNavigate={navigateTo}
                onInspectOrder={(orderId) => {
                  setSelectedOrderId(orderId);
                  setPage("risk");
                }}
              />
            )}

            {page === "operations" && (
              <ShipmentOperationsPage
                activeSubTab={operationsTab}
                onSubTabChange={setOperationsTab}
              />
            )}

            {page === "risk" && metrics && (
              <RiskIntelligencePage
                metrics={metrics}
                orders={orders}
                selectedOrderId={selectedOrderId}
                customOrders={customOrders}
                customFilename={customFilename}
                uploadWarnings={uploadWarnings}
                onSelectOrder={setSelectedOrderId}
                onUploadCustomOrders={({ items, filename, warnings }) => {
                  setCustomOrders(items);
                  setCustomFilename(filename);
                  setUploadWarnings(warnings);
                  setSelectedOrderId(items[0]?.order_id ?? "");
                }}
                onResetCustomOrders={() => {
                  setCustomOrders(null);
                  setCustomFilename(null);
                  setUploadWarnings([]);
                  setSelectedOrderId(orders[0]?.order_id ?? "");
                }}
                onOpenCopilot={(orderId) => {
                  setSelectedOrderId(orderId);
                  setPage("copilot");
                }}
                onOpenOptimizer={() => setPage("optimizer")}
              />
            )}

            {page === "optimizer" && metrics && (
              <DecisionOptimizerPage
                metrics={metrics}
                customOrders={customOrders}
                customFilename={customFilename}
              />
            )}

            {page === "simulation" && (
              <SimulationLabPage
                activeSubTab={simulationTab}
                onSubTabChange={setSimulationTab}
                matrixScenario={simulationScenario}
                onMatrixScenarioChange={setSimulationScenario}
              />
            )}

            {page === "copilot" && (
              <CopilotPage
                selectedOrderId={selectedOrderId}
                orders={activeOrdersList}
                onSelectOrder={setSelectedOrderId}
                health={health}
              />
            )}
          </Suspense>
        )}
      </main>

      {/* Restrained Minimal Data Provenance Footer */}
      <footer className="mt-auto border-t border-divider bg-surface">
        <div className="mx-auto flex w-full max-w-[1200px] flex-wrap items-center justify-between gap-2 px-4 py-4 text-[12px] leading-5 text-muted sm:px-6">
          <p className="max-w-4xl">{footerNote}</p>
          <span className="cc-num shrink-0 font-mono text-muted">
            ChainCopilot v{APP_VERSION}
          </span>
        </div>
      </footer>
    </div>
  );
}
