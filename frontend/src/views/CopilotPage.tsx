import { useId, useState } from "react";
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
import { api } from "../api";
import type { CopilotResponse, HealthStatus, OrderRecord } from "../types";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: CopilotResponse;
}

const QUICK_PROMPTS = [
  {
    lang: "EN",
    label: "Diagnose active order + reroute",
    text: (id: string) =>
      `Diagnose ${id} under a $60 budget and cite the applicable escalation & rerouting SOPs.`,
  },
  {
    lang: "EN",
    label: "Batch CP-SAT ($250)",
    text: () => "Run batch multi-order shared capacity optimization with a $250 budget.",
  },
  {
    lang: "ZH",
    label: "中文跨语测试（诚实反映离线边界）",
    text: (id: string) => `请诊断订单 ${id}，在预算 60 美元内给出改派建议并说明 SOP 依据。`,
  },
  {
    lang: "EN",
    label: "Out-of-scope abstention test",
    text: () => "What is the best sourdough bread recipe with rosemary and garlic?",
  },
];

interface Props {
  selectedOrderId: string;
  orders: OrderRecord[];
  onSelectOrder: (id: string) => void;
  health: HealthStatus | null;
}

export function CopilotPage({
  selectedOrderId,
  orders,
  onSelectOrder,
  health,
}: Props) {
  const orderSelectId = useId();
  const providerSelectId = useId();
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Welcome to **ChainCopilot V2.1** — a **deterministic-first** fulfillment assistant (`Order Lookup → Calibrated ML & Actionable/Contextual SHAP → Batch CP-SAT → Hybrid RAG Raw-Score Gate → Single LLMProvider`).\n\nAsk in **English or 中文**. When no OpenAI API key is configured (or if a call exceeds the 20s timeout), the system cleanly degrades to the **Deterministic Offline Synthesizer** with full tool outputs preserved.",
    },
  ]);
  const [input, setInput] = useState("");
  const [provider, setProvider] = useState<"auto" | "openai" | "offline">("auto");
  const [sending, setSending] = useState(false);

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
      .filter((m) => m.id !== "welcome")
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);

    try {
      const res = await api.copilotChat({
        message: trimmed,
        history: nextHistory,
        order_id: selectedOrderId || undefined,
        provider: provider === "auto" ? undefined : provider,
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
          content: `Request failed: ${err instanceof Error ? err.message : String(err)}`,
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const traceBadgeClass = (status: string) => {
    switch (status) {
      case "ok":
        return "text-emerald-300";
      case "abstained":
        return "text-indigo-300";
      case "degraded":
      case "warning":
        return "text-amber-300";
      default:
        return "text-rose-300";
    }
  };

  return (
    <div className="flex h-[calc(100vh-8.5rem)] min-h-[560px] flex-col gap-4">
      {/* Status & Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800/80 bg-slate-900/75 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          {/* Explicit Offline Degradation Status Light */}
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[11px] font-medium ${
              effectiveOnline
                ? "border-emerald-500/35 bg-emerald-500/12 text-emerald-300"
                : "border-amber-500/35 bg-amber-500/12 text-amber-300"
            }`}
          >
            {effectiveOnline ? (
              <Wifi className="h-3.5 w-3.5" />
            ) : (
              <WifiOff className="h-3.5 w-3.5" />
            )}
            <span
              className={`h-2 w-2 rounded-full ${
                effectiveOnline ? "bg-emerald-400" : "bg-amber-400 animate-pulse"
              }`}
            />
            {effectiveOnline ? "OpenAI Live (20s timeout)" : "Offline Deterministic Fallback"}
          </span>

          {health && (
            <span className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-[11px] text-sky-300">
              RAG: {health.embedding_mode}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div className="flex items-center gap-1.5">
            <label htmlFor={orderSelectId} className="text-slate-400">
              Order:
            </label>
            <select
              id={orderSelectId}
              value={selectedOrderId}
              onChange={(e) => onSelectOrder(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-slate-100 focus:border-sky-400 focus:outline-none"
            >
              {orders.slice(0, 40).map((o) => (
                <option key={o.order_id} value={o.order_id}>
                  {o.order_id} ({((o.calibrated_late_prob ?? 0) * 100).toFixed(0)}%)
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-1.5">
            <label htmlFor={providerSelectId} className="text-slate-400">
              Provider:
            </label>
            <select
              id={providerSelectId}
              value={provider}
              onChange={(e) => setProvider(e.target.value as "auto" | "openai" | "offline")}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-100 focus:border-sky-400 focus:outline-none"
            >
              <option value="auto">Auto ({health?.llm_effective_mode ?? "offline"})</option>
              <option value="openai">OpenAI (20s timeout)</option>
              <option value="offline">Force Offline Deterministic</option>
            </select>
          </div>
        </div>
      </div>

      {/* Chat Feed */}
      <div className="flex-1 space-y-4 overflow-y-auto rounded-2xl border border-slate-800/80 bg-slate-900/50 p-4">
        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}
          >
            {m.role === "assistant" && (
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-sky-500/30 bg-sky-500/15 text-sky-300">
                <Bot className="h-4 w-4" />
              </div>
            )}

            <div
              className={`max-w-[90%] rounded-2xl p-4 text-sm ${
                m.role === "user"
                  ? "border border-sky-400/35 bg-sky-600/25 text-slate-100"
                  : "border border-slate-800 bg-slate-950/85 text-slate-200"
              }`}
            >
              {/* Status Badges */}
              {m.meta && (m.meta.abstained || m.meta.degraded || m.meta.failure_modes.length > 0) && (
                <div className="mb-2.5 flex flex-wrap gap-1.5 font-mono text-[10px]">
                  {m.meta.abstained && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-indigo-500/35 bg-indigo-500/15 px-2 py-0.5 text-indigo-200">
                      <ShieldOff className="h-3 w-3" />
                      RAW-SCORE GATE ABSTAINED
                    </span>
                  )}
                  {m.meta.degraded && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-amber-200">
                      <WifiOff className="h-3 w-3" />
                      DEGRADED: {m.meta.provider_used}
                    </span>
                  )}
                  {m.meta.failure_modes.map((fm) => (
                    <span
                      key={fm}
                      className="inline-flex items-center gap-1 rounded-full border border-rose-500/35 bg-rose-500/15 px-2 py-0.5 text-rose-200"
                    >
                      <AlertCircle className="h-3 w-3" />
                      {fm}
                    </span>
                  ))}
                </div>
              )}

              <div className="cc-prose">
                <ReactMarkdown>{m.content}</ReactMarkdown>
              </div>

              {m.meta && (
                <div className="mt-3 space-y-2 border-t border-slate-800/80 pt-3">
                  <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-400">
                    <span className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-slate-300">
                      {m.meta.provider_used} ({m.meta.model_used})
                    </span>
                    <span>{m.meta.total_latency_ms.toFixed(0)} ms</span>
                    <span>
                      gate: vec={m.meta.raw_gate_signals.max_vector_sim.toFixed(3)} /{" "}
                      {m.meta.raw_gate_signals.vector_threshold} · bm25=
                      {m.meta.raw_gate_signals.max_bm25.toFixed(2)} /{" "}
                      {m.meta.raw_gate_signals.bm25_threshold}
                    </span>
                  </div>
                  {m.meta.fallback_reason && (
                    <div className="text-[11px] text-amber-300/90">
                      Fallback: {m.meta.fallback_reason}
                    </div>
                  )}

                  {/* Deterministic Execution Trace */}
                  <details className="cc-details rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs">
                    <summary className="font-medium text-sky-300">
                      <Wrench className="h-3.5 w-3.5" />
                      Deterministic Execution Trace ({m.meta.execution_trace.length} stages)
                    </summary>
                    <div className="mt-2 space-y-1.5 border-t border-slate-800/70 pt-2">
                      {m.meta.execution_trace.map((step) => (
                        <div key={step.step} className="rounded-lg bg-slate-950/75 p-2 text-[11px]">
                          <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                            <span className="font-semibold text-slate-100">
                              #{step.step} {step.stage}
                            </span>
                            <span className="flex items-center gap-2">
                              <span className={`uppercase ${traceBadgeClass(step.status)}`}>
                                {step.status}
                              </span>
                              <span className="text-slate-500">{step.latency_ms} ms</span>
                            </span>
                          </div>
                          <div className="mt-0.5 text-slate-300">{step.summary}</div>
                        </div>
                      ))}
                    </div>
                  </details>

                  {/* SOP Citations */}
                  {m.meta.citations.length > 0 && (
                    <details className="cc-details rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs">
                      <summary className="font-medium text-indigo-300">
                        <BookOpen className="h-3.5 w-3.5" />
                        SOP Citations ({m.meta.citations.length} clauses · RRF Ranking + Raw Scores)
                      </summary>
                      <div className="mt-2 space-y-2 border-t border-slate-800/70 pt-2">
                        {m.meta.citations.map((c) => (
                          <div
                            key={c.chunk_id}
                            className="rounded-lg border border-slate-800 bg-slate-950/75 p-2.5 text-[11px]"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-indigo-200">
                                {c.citation} {c.section_title}
                              </span>
                              <span className="font-mono text-slate-400">
                                raw vec={c.vector_similarity?.toFixed(3) ?? "—"} · bm25=
                                {c.bm25_score?.toFixed(2) ?? "—"} · RRF={c.rrf_score.toFixed(4)}
                              </span>
                            </div>
                            <div className="cc-prose mt-1 text-[11px] leading-relaxed text-slate-300">
                              <ReactMarkdown>{c.content}</ReactMarkdown>
                            </div>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              )}
            </div>

            {m.role === "user" && (
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-slate-700 bg-slate-800 text-slate-300">
                <User className="h-4 w-4" />
              </div>
            )}
          </div>
        ))}

        {sending && (
          <div className="flex items-center gap-2 text-xs text-sky-300">
            <Bot className="h-4 w-4 animate-pulse" />
            Executing calibrated ML, CP-SAT optimizer &amp; raw-score RAG pipeline…
          </div>
        )}
      </div>

      {/* Quick Prompts + Composer */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap gap-2">
          {QUICK_PROMPTS.map((q, i) => (
            <button
              key={i}
              type="button"
              onClick={() => void sendMessage(q.text(selectedOrderId || "ORD-10001"))}
              className="rounded-full border border-slate-700/80 bg-slate-900/80 px-3 py-1 text-xs text-slate-300 transition hover:border-sky-400/50 hover:text-sky-200"
            >
              <span className="mr-1.5 font-mono text-[10px] text-sky-400">{q.lang}</span>
              {q.label}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendMessage(input);
          }}
          className="flex gap-2"
        >
          <label htmlFor="copilot-input" className="sr-only">
            Ask ChainCopilot
          </label>
          <input
            id="copilot-input"
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={`Ask in English or 中文 (e.g., Diagnose ${selectedOrderId || "order"} with $60 budget)…`}
            className="flex-1 rounded-xl border border-slate-700/80 bg-slate-950/90 px-4 py-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-sky-400 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-2 rounded-xl bg-sky-500 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-45"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
