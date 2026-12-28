import type {
  BatchOptimizeResponse,
  CopilotResponse,
  HealthStatus,
  MetricsResponse,
  OrderInspectResponse,
  OrderRecord,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthStatus>("/api/health"),
  metrics: () => request<MetricsResponse>("/api/metrics"),
  orders: (params?: { risk_level?: string; market?: string; search?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.risk_level) q.set("risk_level", params.risk_level);
    if (params?.market) q.set("market", params.market);
    if (params?.search) q.set("search", params.search);
    q.set("limit", String(params?.limit ?? 40));
    return request<{ total: number; items: OrderRecord[] }>(`/api/orders?${q.toString()}`);
  },
  inspectOrder: (orderId: string) =>
    request<OrderInspectResponse>(`/api/orders/${encodeURIComponent(orderId)}/inspect`),
  inspectCustomOrder: (order: OrderRecord) =>
    request<OrderInspectResponse>("/api/orders/inspect", {
      method: "POST",
      body: JSON.stringify(order),
    }),
  uploadOrdersCsv: (payload: { filename: string; csv_text: string }) =>
    request<{ filename: string; total: number; warnings: string[]; items: OrderRecord[] }>(
      "/api/orders/upload",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  optimizeBatch: (payload: {
    batch_size: number;
    total_budget: number;
    penalty_multiplier: number;
    selection_strategy?: "top_risk" | "mixed_tier_high_risk";
    capacity_overrides?: Record<string, number>;
    enable_operational_constraints?: boolean;
    same_day_cutoff_hour?: number;
    market_express_cap?: number;
    replay_day?: string;
    custom_orders?: OrderRecord[];
    include_sensitivity?: boolean;
  }) =>
    request<BatchOptimizeResponse>("/api/optimize/batch", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  copilotChat: (payload: {
    message: string;
    history?: { role: string; content: string }[];
    order_id?: string | null;
    provider?: "openai" | "offline";
    language?: "en" | "zh-CN" | "zh-TW" | "ja" | "es";
  }) =>
    request<CopilotResponse>("/api/copilot/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
