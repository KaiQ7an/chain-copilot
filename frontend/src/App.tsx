import { Suspense, lazy, useEffect, useState } from "react";
import { Activity, Bot, ChevronDown, Globe, Layers } from "lucide-react";
import { api } from "./api";
import { PanelFallback } from "./components/ui";
import { SUPPORTED_LANGUAGES, useI18n, type LangCode } from "./i18n";
import type { HealthStatus, MetricsResponse, OrderRecord } from "./types";
import { APP_VERSION_TAG } from "./version";

const RiskBatchPage = lazy(() =>
  import("./views/RiskBatchPage").then((m) => ({ default: m.RiskBatchPage }))
);
const CopilotPage = lazy(() =>
  import("./views/CopilotPage").then((m) => ({ default: m.CopilotPage }))
);

type PageId = "triage" | "copilot";

export default function App() {
  const { lang, setLang, t } = useI18n();
  const [page, setPage] = useState<PageId>("triage");
  const [selectedOrderId, setSelectedOrderId] = useState<string>("");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [error, setError] = useState<string | null>(null);

  const navItems: { id: PageId; label: string; desc: string; icon: typeof Layers }[] = [
    {
      id: "triage",
      label: t.navTriageLabel,
      desc: t.navTriageDesc,
      icon: Layers,
    },
    {
      id: "copilot",
      label: t.navCopilotLabel,
      desc: t.navCopilotDesc,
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
        setError(err instanceof Error ? err.message : "Failed to reach FastAPI backend.");
      });
  }, []);

  const currentMeta = navItems.find((n) => n.id === page)!;
  const isOnline = health?.llm_effective_mode === "openai";

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <a
        href="#main-heading"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-sky-500 focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-slate-950"
      >
        Skip to main content
      </a>

      {/* Compact 2-Page Sidebar */}
      <aside className="flex w-full shrink-0 flex-col border-b border-slate-800/80 bg-slate-950/90 backdrop-blur lg:w-64 lg:border-b-0 lg:border-r">
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 to-emerald-400 shadow-lg shadow-sky-500/20">
            <Activity className="h-5 w-5 text-slate-950" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-slate-50">
              ChainCopilot{" "}
              <span className="font-mono text-[10px] font-medium text-sky-400">
                {health?.version ? `V${health.version}` : APP_VERSION_TAG}
              </span>
            </div>
            <div className="text-[11px] text-slate-400">
              {t.brandSubtitle}
            </div>
          </div>
        </div>

        <nav aria-label="Primary" className="flex gap-1.5 overflow-x-auto px-3 pb-3 lg:flex-col lg:pb-0">
          {navItems.map(({ id, label, desc, icon: Icon }) => {
            const active = page === id;
            return (
              <button
                key={id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => setPage(id)}
                className={`flex min-w-max items-center gap-3 rounded-xl px-3 py-2.5 text-left transition lg:min-w-0 ${
                  active
                    ? "border border-sky-400/35 bg-sky-500/15 text-sky-100"
                    : "border border-transparent text-slate-400 hover:bg-slate-900 hover:text-slate-200"
                }`}
              >
                <Icon className={`h-4 w-4 shrink-0 ${active ? "text-sky-400" : ""}`} />
                <div className="min-w-0">
                  <div className="text-xs font-semibold">{label}</div>
                  <div className="hidden text-[10px] text-slate-400 lg:block">{desc}</div>
                </div>
              </button>
            );
          })}
        </nav>

        {/* Language Switcher */}
        <div className="mt-3 border-t border-slate-800/80 px-3 pt-4 pb-3">
          <label
            htmlFor="global-lang-select"
            className="mb-2 flex items-center gap-1.5 px-1 text-[11px] font-medium text-slate-400"
          >
            <Globe className="h-3.5 w-3.5 text-sky-400" />
            {t.languageLabel}
          </label>
          <div className="relative">
            <select
              id="global-lang-select"
              value={lang}
              onChange={(e) => setLang(e.target.value as LangCode)}
              className="w-full appearance-none rounded-xl border border-slate-700/90 bg-slate-900 py-2 pl-3 pr-9 text-xs text-slate-100 transition hover:border-slate-600 focus:border-sky-400 focus:outline-none"
            >
              {SUPPORTED_LANGUAGES.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.nativeLabel}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          </div>
        </div>

        <div className="mt-auto hidden space-y-2 border-t border-slate-800/80 p-4 text-[11px] lg:block">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">{t.backendApi}</span>
            <span className="inline-flex items-center gap-1.5 font-mono text-emerald-300">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              {health ? "LIVE" : "…"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">{t.llmMode}</span>
            <span
              className={`inline-flex items-center gap-1.5 font-mono ${
                isOnline ? "text-emerald-300" : "text-amber-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  isOnline ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {health ? (isOnline ? "openai" : "offline fallback") : "—"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">{t.ragEmbed}</span>
            <span
              className="max-w-[130px] truncate font-mono text-sky-300"
              title={health?.embedding_mode}
            >
              {health?.embedding_mode === "online_openai_embedding"
                ? "openai"
                : health
                  ? "offline onnx"
                  : "—"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">{t.dataset}</span>
            <span
              className={`max-w-[130px] truncate font-mono ${
                health?.data_source === "kaggle_dataco_real_csv"
                  ? "text-emerald-300"
                  : "text-amber-300"
              }`}
              title={health?.data_source}
            >
              {health?.data_source === "kaggle_dataco_real_csv"
                ? "real DataCo"
                : health
                  ? "schema fallback"
                  : "—"}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="min-w-0 flex-1 px-4 py-5 sm:px-6 lg:px-8">
        <header className="mb-5 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 id="main-heading" tabIndex={-1} className="text-xl font-bold tracking-tight text-slate-50 focus:outline-none">
              {currentMeta.label}
            </h1>
            <p className="text-xs text-slate-400">
              {currentMeta.desc} · {t.headerSubline}
            </p>
          </div>
          {selectedOrderId && (
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1 font-mono text-[11px] text-slate-300">
              {t.activeOrder}: <strong className="text-sky-300">{selectedOrderId}</strong>
            </div>
          )}
        </header>

        {error && (
          <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
            {error} — Ensure FastAPI is running on <code className="font-mono">http://127.0.0.1:8000</code>.
          </div>
        )}

        {!metrics && !error ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-12 text-center text-sm text-slate-400">
            {t.loadingTelemetry}
          </div>
        ) : metrics ? (
          <Suspense
            fallback={
              <PanelFallback
                label={t.loadingTelemetry}
                minHeightClass={page === "copilot" ? "min-h-[560px]" : "min-h-[320px]"}
              />
            }
          >
            {page === "triage" ? (
              <RiskBatchPage
                metrics={metrics}
                orders={orders}
                selectedOrderId={selectedOrderId}
                onSelectOrder={setSelectedOrderId}
                onOpenCopilot={(orderId) => {
                  setSelectedOrderId(orderId);
                  setPage("copilot");
                }}
              />
            ) : (
              <CopilotPage
                selectedOrderId={selectedOrderId}
                orders={orders}
                onSelectOrder={setSelectedOrderId}
                health={health}
              />
            )}
          </Suspense>
        ) : null}
      </main>
    </div>
  );
}
