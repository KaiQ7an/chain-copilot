import { Suspense, lazy, useEffect, useRef, useState } from "react";
import {
  Bot,
  ChevronDown,
  Compass,
  Cpu,
  FlaskConical,
  Globe,
  Radar,
  ShieldAlert,
  Ship,
} from "lucide-react";
import { api, sanitizeCaughtError } from "./api";
import { PanelFallback } from "./components/ui";
import { SUPPORTED_LANGUAGES, useI18n, type LangCode } from "./i18n";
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
  const { lang, setLang, t } = useI18n();
  const isZhCN = lang === "zh-CN";
  const isZhTW = lang === "zh-TW";
  const tx = (en: string, cn: string, tw: string) => (isZhTW ? tw : isZhCN ? cn : en);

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

  const navItems: { id: PageId; label: string; subtitle: string; icon: typeof Compass }[] = [
    {
      id: "overview",
      label: t.navOverviewLabel,
      subtitle: t.pageSubtitleOverview,
      icon: Compass,
    },
    {
      id: "operations",
      label: t.navOperationsLabel,
      subtitle: t.pageSubtitleOperations,
      icon: Ship,
    },
    {
      id: "risk",
      label: t.navRiskLabel,
      subtitle: t.pageSubtitleRisk,
      icon: ShieldAlert,
    },
    {
      id: "optimizer",
      label: t.navOptimizerLabel,
      subtitle: t.pageSubtitleOptimizer,
      icon: Cpu,
    },
    {
      id: "simulation",
      label: t.navSimulationLabel,
      subtitle: t.pageSubtitleSimulation,
      icon: FlaskConical,
    },
    {
      id: "copilot",
      label: t.navCopilotLabel,
      subtitle: t.pageSubtitleCopilot,
      icon: Bot,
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
  const isOnline = health?.llm_effective_mode === "openai";
  const needsMetrics = page === "risk" || page === "optimizer";
  const showSingleOrderContext = page === "risk" && Boolean(selectedOrderId);

  const apiStatusText = health ? tx("LIVE", "在线", "線上") : "…";
  const llmStatusText = !health
    ? "—"
    : isOnline
      ? "OpenAI"
      : tx("Offline", "离线", "離線");
  const ragStatusText = !health
    ? "—"
    : health.embedding_mode === "online_openai_embedding"
      ? "OpenAI"
      : tx("Local ONNX", "本地 ONNX", "本地 ONNX");
  const datasetStatusText = !health
    ? "—"
    : health.data_source === "kaggle_dataco_real_csv"
      ? "DataCo"
      : tx("Fixture", "离线样本", "離線樣本");

  return (
    <div className="flex min-h-screen flex-col bg-[#070B12] text-[#ECF2F8] lg:flex-row">
      <a
        href="#main-heading"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-[#38BDF8] focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-[#070B12]"
      >
        {tx("Skip to main content", "跳至主内容", "跳至主內容")}
      </a>

      {/* 216px Persistent Maritime Command Sidebar */}
      <aside className="flex w-full shrink-0 flex-col border-b border-[#293B4D] bg-[#0D131F] lg:sticky lg:top-0 lg:h-[100dvh] lg:w-[216px] lg:overflow-y-auto lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-2 px-4 py-3.5 lg:block">
          <div className="flex items-center gap-2.5">
            <div
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#293B4D] bg-[#111927] text-[#38BDF8]"
              aria-hidden="true"
            >
              <Radar className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <div className="text-sm font-semibold tracking-tight text-[#ECF2F8]">
                ChainCopilot
              </div>
              <div className="text-xs leading-4 text-[#92A8BC]">{t.brandSubtitle}</div>
            </div>
          </div>
        </div>

        <nav
          aria-label="Primary"
          className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:overflow-x-visible lg:px-2.5 lg:pb-3"
        >
          {navItems.map(({ id, label, icon: Icon }) => {
            const active = page === id;
            return (
              <button
                key={id}
                type="button"
                data-testid={`nav-${id}`}
                aria-current={active ? "page" : undefined}
                onClick={() => setPage(id)}
                className={`relative flex min-h-[2.5rem] shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-medium whitespace-nowrap transition-colors lg:w-full ${
                  active
                    ? "bg-[#172235] text-[#ECF2F8] before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-r before:bg-[#38BDF8]"
                    : "text-[#ABC0D2] hover:bg-[#111927] hover:text-[#ECF2F8]"
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${active ? "text-[#38BDF8]" : "text-[#92A8BC]"}`}
                  aria-hidden="true"
                />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        {/* Bottom Language & Compact 2x2 Telemetry Strip (>=12px text) */}
        <div className="mt-auto border-t border-[#293B4D] px-3 py-3 lg:px-3 lg:py-3.5">
          <label
            htmlFor="global-lang-select"
            className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-[#92A8BC]"
          >
            <Globe className="h-3.5 w-3.5 text-[#92A8BC]" aria-hidden="true" />
            {t.languageLabel}
          </label>
          <div className="relative">
            <select
              id="global-lang-select"
              value={lang}
              onChange={(e) => setLang(e.target.value as LangCode)}
              className="cc-control w-full appearance-none"
            >
              {SUPPORTED_LANGUAGES.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.nativeLabel}
                </option>
              ))}
            </select>
            <ChevronDown
              className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#92A8BC]"
              aria-hidden="true"
            />
          </div>

          <div className="mt-3 hidden grid-cols-2 gap-1.5 lg:grid">
            <div className="rounded-md border border-[#293B4D] bg-[#111927] px-2 py-1.5">
              <div className="text-xs leading-4 text-[#92A8BC]">{t.backendApi}</div>
              <div className="mt-0.5 flex items-center gap-1.5 font-mono text-xs text-[#ECF2F8]">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${health ? "bg-[#6CD5B1]" : "bg-[#92A8BC]"}`}
                  aria-hidden="true"
                />
                {apiStatusText}
              </div>
            </div>
            <div className="rounded-md border border-[#293B4D] bg-[#111927] px-2 py-1.5">
              <div className="text-xs leading-4 text-[#92A8BC]">{t.llmMode}</div>
              <div className="mt-0.5 flex items-center gap-1.5 font-mono text-xs text-[#ECF2F8]">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    !health ? "bg-[#92A8BC]" : isOnline ? "bg-[#6CD5B1]" : "bg-[#F3BA69]"
                  }`}
                  aria-hidden="true"
                />
                <span className="truncate">{llmStatusText}</span>
              </div>
            </div>
            <div className="rounded-md border border-[#293B4D] bg-[#111927] px-2 py-1.5">
              <div className="text-xs leading-4 text-[#92A8BC]">{t.ragEmbed}</div>
              <div
                className="mt-0.5 truncate font-mono text-xs text-[#ABC0D2]"
                title={health?.embedding_mode}
              >
                {ragStatusText}
              </div>
            </div>
            <div className="rounded-md border border-[#293B4D] bg-[#111927] px-2 py-1.5">
              <div className="text-xs leading-4 text-[#92A8BC]">{t.dataset}</div>
              <div
                className="mt-0.5 truncate font-mono text-xs text-[#ABC0D2]"
                title={health?.data_source}
              >
                {datasetStatusText}
              </div>
            </div>
          </div>

          <div className="mt-2.5 hidden items-center justify-between font-mono text-xs text-[#92A8BC] lg:flex">
            <span>v{APP_VERSION}</span>
            <span>{tx("Read-only UI", "只读界面", "唯讀介面")}</span>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="min-w-0 flex-1 px-4 py-4 md:px-5 lg:px-7 lg:py-5">
        <header className="mb-4 flex flex-wrap items-start justify-between gap-3 border-b border-[#293B4D] pb-3">
          <div className="min-w-0">
            <h1
              ref={headingRef}
              id="main-heading"
              tabIndex={-1}
              className="text-2xl font-semibold leading-8 tracking-tight text-[#ECF2F8] focus:outline-none"
            >
              {currentMeta.label}
            </h1>
            <p className="mt-0.5 text-sm leading-5 text-[#ABC0D2]">{currentMeta.subtitle}</p>
          </div>

          {showSingleOrderContext && (
            <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] px-3 py-1.5 text-xs text-[#ABC0D2]">
              <span className="text-[#92A8BC]">{t.activeOrderContext}: </span>
              <strong className="font-mono font-semibold text-[#ECF2F8]">{selectedOrderId}</strong>
            </div>
          )}
        </header>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-xl border border-[#FF929C] bg-[#2B1720] p-4 text-sm text-[#ECF2F8]"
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
              <ExecutiveOverviewPage metrics={metrics} onNavigate={navigateTo} />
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
    </div>
  );
}
