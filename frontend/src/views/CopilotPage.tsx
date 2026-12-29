import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  Bot,
  Send,
  ShieldOff,
  User,
  Wifi,
  WifiOff,
  Wrench,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import { api, sanitizeCaughtError } from "../api";
import { CopilotStructuredCard } from "../components/CopilotStructuredCard";
import { getStructuredCardCopy } from "../components/copilotStructuredI18n";
import { RiskBadge } from "../components/ui";
import { useI18n } from "../i18n";
import type { CopilotResponse, HealthStatus, OrderRecord } from "../types";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: CopilotResponse;
}

interface Props {
  selectedOrderId: string;
  orders: OrderRecord[];
  onSelectOrder: (id: string) => void;
  health: HealthStatus | null;
}

function sanitizeLlmMarkdown(text: string): string {
  return text
    .replace(/!\[([^\]]*)\]\(\s*(?:https?:|data:)[^)]+\)/gi, "$1")
    .replace(/\[([^\]]+)\]\(\s*(?:javascript|data):[^)]+\)/gi, "$1")
    .replace(/\$\s*\\ge\s*([^$]+)\$/g, "≥ $1")
    .replace(/\$\s*\\le\s*([^$]+)\$/g, "≤ $1")
    .replace(/\$\s*\\rightarrow\s*\$/g, "→")
    .replace(/\$\s*([^$\n]{1,40})\s*\$/g, "$1");
}

function naturalRagMode(mode: string | undefined, isZhCN: boolean, isZhTW: boolean): string {
  if (!mode) return "—";
  if (mode === "online_openai_embedding") {
    return isZhTW ? "線上 OpenAI 向量檢索" : isZhCN ? "在线 OpenAI 向量检索" : "Online OpenAI Embeddings";
  }
  return isZhTW ? "本地 ONNX 混合檢索" : isZhCN ? "本地 ONNX 混合检索" : "Local ONNX Hybrid Retrieval";
}

export function CopilotPage({
  selectedOrderId,
  orders,
  onSelectOrder,
  health,
}: Props) {
  const { lang, t } = useI18n();
  const isZhCN = lang === "zh-CN";
  const isZhTW = lang === "zh-TW";
  const tx = (en: string, cn: string, tw: string) => (isZhTW ? tw : isZhCN ? cn : en);
  const structuredCopy = useMemo(() => getStructuredCardCopy(lang), [lang]);

  const orderSelectId = useId();
  const providerSelectId = useId();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [provider, setProvider] = useState<"auto" | "openai" | "offline">("auto");
  const [sending, setSending] = useState(false);
  const feedRef = useRef<HTMLDivElement | null>(null);

  // Strictly match selectedOrderId against the current active order cohort
  const activeOrder = useMemo(
    () => orders.find((o) => o.order_id === selectedOrderId) ?? null,
    [orders, selectedOrderId]
  );

  // Ensure dropdown ALWAYS includes the active order even if it sits at index 40..59
  const visibleOrders = useMemo(() => {
    const top40 = orders.slice(0, 40);
    if (activeOrder && !top40.some((o) => o.order_id === activeOrder.order_id)) {
      return [activeOrder, ...top40];
    }
    return top40;
  }, [orders, activeOrder]);

  useEffect(() => {
    if (feedRef.current && messages.length > 0) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
    }
  }, [messages, sending]);

  const lastMeta = [...messages].reverse().find((m) => m.meta)?.meta;
  const effectiveOnline =
    provider === "offline"
      ? false
      : lastMeta
        ? !lastMeta.degraded && lastMeta.provider_used === "openai"
        : health?.llm_effective_mode === "openai";

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    const nextHistory = messages
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);

    try {
      const res = await api.copilotChat({
        message: trimmed,
        history: nextHistory,
        order_id: activeOrder?.order_id,
        provider: provider === "auto" ? undefined : provider,
        language: lang,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.answer,
          meta: res,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          content: sanitizeCaughtError(err, lang),
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const traceBadgeClass = (status: string) => {
    switch (status) {
      case "ok":
        return "text-[#6CD5B1]";
      case "abstained":
        return "text-[#38BDF8]";
      case "degraded":
      case "warning":
        return "text-[#F3BA69]";
      default:
        return "text-[#FF929C]";
    }
  };

  return (
    <div className="flex h-[calc(100dvh-10rem)] min-h-[440px] flex-col gap-3.5">
      {/* Compact Active Order Context Strip + Provider & Mode Bar */}
      <div className="rounded-xl border border-[#293B4D] bg-[#0D131F] px-3.5 py-2.5 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          {/* Active Order Selector & Real Telemetry Facts (always synced with sent order_id) */}
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-2">
              <label htmlFor={orderSelectId} className="font-medium text-[#92A8BC] whitespace-nowrap">
                {t.activeOrderContext}
              </label>
              <select
                id={orderSelectId}
                value={activeOrder?.order_id ?? ""}
                onChange={(e) => onSelectOrder(e.target.value)}
                className="cc-control !min-h-[2rem] font-mono !text-xs"
              >
                {!activeOrder && (
                  <option value="">
                    {tx("No order selected", "未选择有效订单", "未選擇有效訂單")}
                  </option>
                )}
                {visibleOrders.map((o) => (
                  <option key={o.order_id} value={o.order_id}>
                    {o.order_id} ({((o.calibrated_late_prob ?? 0) * 100).toFixed(0)}%)
                  </option>
                ))}
              </select>
            </div>

            {activeOrder ? (
              <div className="cc-num flex flex-wrap items-center gap-2 border-l border-[#293B4D] pl-2.5 text-xs text-[#ABC0D2]">
                <span>{activeOrder.Market}</span>
                <span>·</span>
                <span className="text-[#ECF2F8]">{activeOrder["Shipping Mode"]}</span>
                <span>·</span>
                <span className="font-mono text-[#ECF2F8]">
                  ${Number(activeOrder.Sales).toLocaleString(undefined, { maximumFractionDigits: 0 })}
                </span>
                <RiskBadge
                  level={activeOrder.risk_level}
                  labels={
                    isZhTW
                      ? { High: "高風險", Medium: "中風險", Low: "低風險" }
                      : isZhCN
                        ? { High: "高风险", Medium: "中风险", Low: "低风险" }
                        : undefined
                  }
                />
              </div>
            ) : (
              <span className="text-xs text-[#92A8BC]">
                {tx(
                  "General SOP & batch mode (no order attached)",
                  "通用 SOP 与批量问答模式（未绑定订单）",
                  "通用 SOP 與批次問答模式（未綁定訂單）"
                )}
              </span>
            )}
          </div>

          {/* Engine Status & Synthesis Provider */}
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded border px-2 py-1 text-xs font-medium whitespace-nowrap ${
                effectiveOnline
                  ? "border-[#6CD5B1] bg-[#102621] text-[#6CD5B1]"
                  : "border-[#F3BA69] bg-[#261E14] text-[#F3BA69]"
              }`}
            >
              {effectiveOnline ? (
                <Wifi className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {effectiveOnline ? t.onlineStatus : t.offlineStatus}
            </span>

            {health && (
              <span
                title={health.embedding_mode}
                className="hidden rounded border border-[#293B4D] bg-[#111927] px-2 py-1 text-xs text-[#ABC0D2] xl:inline-flex"
              >
                {naturalRagMode(health.embedding_mode, isZhCN, isZhTW)}
              </span>
            )}

            <div className="flex items-center gap-1.5">
              <label htmlFor={providerSelectId} className="sr-only">
                {t.synthesisProvider}
              </label>
              <select
                id={providerSelectId}
                value={provider}
                onChange={(e) => setProvider(e.target.value as "auto" | "openai" | "offline")}
                className="cc-control !min-h-[2rem] !text-xs"
              >
                <option value="auto">{t.providerAuto}</option>
                <option value="openai">{t.providerOnline}</option>
                <option value="offline">{t.providerOffline}</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      {/* Scrollable Chat Feed (Reading Column <= 72ch) */}
      <div
        ref={feedRef}
        className="min-h-0 flex-1 space-y-4 overflow-y-auto rounded-xl border border-[#293B4D] bg-[#0D131F] p-4"
      >
        {/* Localized Welcome Card */}
        <div className="flex justify-start gap-3">
          <div
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#293B4D] bg-[#111927] text-[#38BDF8]"
            aria-hidden="true"
          >
            <Bot className="h-4 w-4" />
          </div>
          <div className="max-w-[min(100%,76ch)] rounded-xl border border-[#293B4D] bg-[#111927] p-4">
            <div className="cc-prose">
              <ReactMarkdown>{t.copilotWelcome}</ReactMarkdown>
            </div>
          </div>
        </div>

        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}
          >
            {m.role === "assistant" && (
              <div
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#293B4D] bg-[#111927] text-[#38BDF8]"
                aria-hidden="true"
              >
                <Bot className="h-4 w-4" />
              </div>
            )}

            <div
              className={`min-w-0 rounded-xl border p-4 ${
                m.role === "user"
                  ? "max-w-[min(100%,76ch)] border-[#38BDF8] bg-[#172235] text-[#ECF2F8]"
                  : m.meta?.structured_answer
                    ? "w-full max-w-[min(100%,92ch)] border-[#293B4D] bg-[#111927] text-[#ECF2F8]"
                    : "max-w-[min(100%,76ch)] border-[#293B4D] bg-[#111927] text-[#ECF2F8]"
              }`}
            >
              {/* Always-Visible Abstention, Degraded & Failure Disclosures */}
              {m.meta &&
                (m.meta.abstained ||
                  m.meta.degraded ||
                  m.meta.fallback_reason ||
                  m.meta.failure_modes.length > 0) && (
                  <div className="mb-3 space-y-1.5">
                    <div className="flex flex-wrap gap-1.5 font-mono text-xs">
                      {m.meta.abstained && (
                        <span className="inline-flex items-center gap-1 rounded border border-[#38BDF8] bg-[#0D131F] px-2 py-0.5 text-[#38BDF8]">
                          <ShieldOff className="h-3.5 w-3.5" aria-hidden="true" />
                          RAW-SCORE GATE ABSTAINED
                        </span>
                      )}
                      {m.meta.degraded && (
                        <span className="inline-flex items-center gap-1 rounded border border-[#F3BA69] bg-[#261E14] px-2 py-0.5 text-[#F3BA69]">
                          <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
                          DEGRADED: {m.meta.provider_used}
                        </span>
                      )}
                      {m.meta.failure_modes.map((fm) => (
                        <span
                          key={fm}
                          className="inline-flex items-center gap-1 rounded border border-[#FF929C] bg-[#2B1720] px-2 py-0.5 text-[#FF929C]"
                        >
                          <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
                          {fm}
                        </span>
                      ))}
                    </div>
                    {m.meta.fallback_reason && (
                      <div className="text-xs text-[#F3BA69] break-words">
                        {tx("Fallback reason: ", "回退原因：", "回退原因：")}
                        {m.meta.fallback_reason}
                      </div>
                    )}
                    {m.meta.abstention_reason && (
                      <div className="text-xs text-[#ABC0D2] break-words">
                        {tx("Abstention gate: ", "拒答依据：", "拒答依據：")}
                        {m.meta.abstention_reason}
                      </div>
                    )}
                  </div>
                )}

              {m.role === "assistant" && m.meta?.structured_answer ? (
                <CopilotStructuredCard
                  structured={m.meta.structured_answer}
                  rawMarkdown={sanitizeLlmMarkdown(m.content)}
                  lang={lang}
                  abstained={m.meta.abstained}
                  abstentionType={m.meta.abstention_type}
                  safetyFlags={m.meta.safety_flags}
                  retrievalMode={m.meta.retrieval_mode}
                />
              ) : (
                <div className="cc-prose break-words">
                  <ReactMarkdown>{sanitizeLlmMarkdown(m.content)}</ReactMarkdown>
                </div>
              )}

              {m.meta && (
                <div className="mt-3.5 space-y-2.5 border-t border-[#293B4D] pt-3">
                  {/* 1. SOP Citations FIRST */}
                  {m.meta.citations.length > 0 ? (
                    <details className="cc-details rounded-lg border border-[#293B4D] bg-[#0D131F] px-3 py-2 text-xs">
                      <summary className="font-semibold text-[#ECF2F8]">
                        <BookOpen className="h-3.5 w-3.5 text-[#38BDF8]" aria-hidden="true" />
                        <span>
                          {t.citationsTitle} ({m.meta.citations.length})
                        </span>
                      </summary>
                      <div className="mt-2.5 space-y-2 border-t border-[#293B4D] pt-2.5">
                        {m.meta.citations.map((c) => (
                          <div
                            key={c.chunk_id}
                            className="rounded-lg border border-[#293B4D] bg-[#111927] p-2.5 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-[#ECF2F8]">
                                {c.citation} {c.section_title}
                              </span>
                              <span className="cc-num font-mono text-xs text-[#92A8BC]">
                                vec={c.vector_similarity?.toFixed(3) ?? "—"} · bm25=
                                {c.bm25_score?.toFixed(2) ?? "—"} · RRF={c.rrf_score.toFixed(4)}
                              </span>
                            </div>
                            <div className="cc-prose mt-1.5 text-xs leading-5 text-[#ABC0D2]">
                              <ReactMarkdown>{c.content}</ReactMarkdown>
                            </div>
                          </div>
                        ))}
                      </div>
                    </details>
                  ) : !m.meta.structured_answer ? (
                    <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] px-3 py-2 text-xs text-[#92A8BC]">
                      {tx(
                        "No SOP citations passed the raw-score retrieval threshold for this reply.",
                        "本次回复未命中通过原始分阈值的 SOP 引用。",
                        "本次回覆未命中通過原始分門檻的 SOP 引用。"
                      )}
                    </div>
                  ) : null}

                  {/* 2. Deterministic Execution Trace & Technical Gate Metadata SECOND */}
                  <details className="cc-details rounded-lg border border-[#293B4D] bg-[#0D131F] px-3 py-2 text-xs">
                    <summary className="font-medium text-[#ABC0D2] hover:text-[#ECF2F8]">
                      <Wrench className="h-3.5 w-3.5 text-[#92A8BC]" aria-hidden="true" />
                      <span>
                        {t.traceTitle} ({m.meta.execution_trace.length}) ·{" "}
                        {m.meta.total_latency_ms.toFixed(0)} ms
                      </span>
                    </summary>
                    <div className="mt-2.5 space-y-2 border-t border-[#293B4D] pt-2.5">
                      <div className="cc-num flex flex-wrap gap-x-3 gap-y-1 font-mono text-xs text-[#92A8BC]">
                        <span>
                          provider: {m.meta.provider_used} ({m.meta.model_used})
                        </span>
                        <span>
                          gate: vec={m.meta.raw_gate_signals.max_vector_sim.toFixed(3)} /{" "}
                          {m.meta.raw_gate_signals.vector_threshold} · bm25=
                          {m.meta.raw_gate_signals.max_bm25.toFixed(2)} /{" "}
                          {m.meta.raw_gate_signals.bm25_threshold}
                        </span>
                      </div>
                      <div className="space-y-1.5">
                        {m.meta.execution_trace.map((step) => (
                          <div
                            key={step.step}
                            className="rounded-lg border border-[#293B4D] bg-[#111927] p-2 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                              <span className="font-semibold text-[#ECF2F8]">
                                #{step.step} {step.stage}
                              </span>
                              <span className="cc-num flex items-center gap-2">
                                <span className={`uppercase ${traceBadgeClass(step.status)}`}>
                                  {step.status}
                                </span>
                                <span className="text-[#92A8BC]">{step.latency_ms} ms</span>
                              </span>
                            </div>
                            <div className="mt-1 text-[#ABC0D2]">{step.summary}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </details>
                </div>
              )}
            </div>

            {m.role === "user" && (
              <div
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#293B4D] bg-[#172235] text-[#ABC0D2]"
                aria-hidden="true"
              >
                <User className="h-4 w-4" />
              </div>
            )}
          </div>
        ))}

        {/* Honest Sending Placeholder Bubble */}
        {sending && (
          <div role="status" aria-live="polite" className="flex justify-start gap-3">
            <div
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#293B4D] bg-[#111927] text-[#38BDF8]"
              aria-hidden="true"
            >
              <Bot className="h-4 w-4" />
            </div>
            <div className="rounded-xl border border-[#293B4D] bg-[#111927] px-4 py-3 text-xs text-[#ABC0D2]">
              {tx(
                "Running backend deterministic lookup, optimization & SOP retrieval…",
                "正在请求后端确定性推理与 SOP 检索管线…",
                "正在請求後端確定性推理與 SOP 檢索管線…"
              )}
            </div>
          </div>
        )}
      </div>

      {/* Quick Prompts + Responsive Composer */}
      <div className="shrink-0 space-y-2.5">
        <div className="flex flex-wrap gap-2">
          {t.quickPrompts.map((q, i) => (
            <button
              key={i}
              type="button"
              onClick={() => void sendMessage(q.build(activeOrder?.order_id || "ORD-10001"))}
              className="cc-btn-secondary !min-h-[2rem] !px-3 !py-1 !text-xs"
            >
              <span className="font-mono text-xs text-[#38BDF8]">{q.tag}</span>
              <span>{q.label}</span>
            </button>
          ))}
          {structuredCopy.v33QuickPrompts.map((q, i) => (
            <button
              key={`v33-${i}`}
              type="button"
              data-testid={`v33-quick-prompt-${i}`}
              onClick={() => void sendMessage(q.query)}
              className="cc-btn-secondary !min-h-[2rem] !px-3 !py-1 !text-xs"
            >
              <span className="font-mono text-xs text-[#38BDF8]">{q.tag}</span>
              <span>{q.label}</span>
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendMessage(input);
          }}
          className="flex min-w-0 gap-2"
        >
          <label htmlFor="copilot-input" className="sr-only">
            {tx("Ask ChainCopilot", "向 ChainCopilot 提问", "向 ChainCopilot 提問")}
          </label>
          <input
            id="copilot-input"
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={t.inputPlaceholder}
            className="cc-control min-h-[2.75rem] min-w-0 flex-1 !px-3.5 text-sm"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="cc-btn-primary min-h-[2.75rem] shrink-0 !px-4 text-sm sm:!px-5"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            <span>{sending ? t.sendingBtn : t.sendBtn}</span>
          </button>
        </form>
      </div>
    </div>
  );
}
