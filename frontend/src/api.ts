import { workbenchCopy } from "./workbenchCopy.ts";
import type {
  BatchOptimizeResponse,
  CopilotResponse,
  HealthStatus,
  MetricsResponse,
  OnlineReplayResponse,
  OnlineStudyResponse,
  OrderInspectResponse,
  OrderRecord,
} from "./types";

/** Keep only a recognized repository suffix, never a host directory. */
export function sanitizeAuditPath(raw?: string | null): string | null {
  if (typeof raw !== "string") return null;
  const match = raw.trim().replace(/\\/g, "/").match(
    /(?:^|\/)(docs\/audit|artifacts)\/([A-Za-z0-9_-][A-Za-z0-9._-]*)$/
  );
  if (!match || match[2].includes("..")) return null;
  return `${match[1]}/${match[2]}`;
}

/** Preserve audit provenance text only when it cannot contain a path. */
export function auditMetadata(value?: string): string {
  return value && /^[A-Za-z0-9_ .,;:()%-]+$/.test(value) ? value : "—";
}

function extractJsonDetail(rawText: string): string {
  const trimmed = rawText.trim();
  if (!trimmed) return "";
  try {
    const parsed = JSON.parse(trimmed) as { detail?: unknown; message?: unknown };
    if (typeof parsed.detail === "string") return parsed.detail.trim();
    if (Array.isArray(parsed.detail)) {
      const msgs = parsed.detail
        .map((item) =>
          item && typeof item === "object" && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : ""
        )
        .filter(Boolean);
      if (msgs.length > 0) return msgs.join("; ");
    }
    if (typeof parsed.message === "string") return parsed.message.trim();
  } catch {
    // Non-JSON response body (HTML, plain text, stack trace)
  }
  return "";
}

export class ApiClientError extends Error {
  readonly status: number | null;
  readonly #rawBody: string;

  constructor(status: number | null, rawBody: string, langOrZh: boolean | string = false) {
    super(sanitizeApiError(status, rawBody, langOrZh));
    this.name = "ApiClientError";
    this.status = status;
    this.#rawBody = rawBody;
  }

  localizedMessage(lang: boolean | string) {
    return sanitizeApiError(this.status, this.#rawBody, lang);
  }
}

/**
 * Map HTTP status codes and known safe business validation errors to localized
 * short messages. Never echoes arbitrary backend text, stack traces, or POSIX /
 * Windows filesystem paths (including /Volumes/..., /data/..., spaces, UNC).
 */
export function sanitizeApiError(
  status: number | null,
  rawText: string,
  langOrZh: boolean | string = false
): string {
  const isZhTW = langOrZh === "zh-TW";
  const isZhCN = langOrZh === "zh-CN" || langOrZh === true;
  const tx = (en: string, cn: string, tw: string) => {
    if (isZhTW) return tw;
    if (isZhCN) return cn;
    if (langOrZh === "ja") return workbenchCopy[en]?.[0] ?? en;
    if (langOrZh === "es") return workbenchCopy[en]?.[1] ?? en;
    return en;
  };

  const detail = extractJsonDetail(rawText || "");
  const lower = detail.toLowerCase();
  let reason: string;
  if (status === 400 || status === 422) {
    if (lower.includes("missing required") && lower.includes("column")) {
      reason = tx("CSV is missing required columns", "CSV 缺少必填列", "CSV 缺少必填欄位");
    } else if (
      lower.includes("csv") &&
      (lower.includes("empty") || lower.includes("no valid") || lower.includes("row"))
    ) {
      reason = tx("CSV contains no valid order rows", "CSV 中没有有效订单行", "CSV 中沒有有效訂單列");
    } else if (lower.includes("csv") || lower.includes("utf-8") || lower.includes("parse")) {
      reason = tx(
        "Unable to parse uploaded CSV file",
        "无法解析上传的 CSV 文件",
        "無法解析上傳的 CSV 檔案"
      );
    } else if (
      lower.includes("shock") ||
      lower.includes("severity") ||
      lower.includes("alpha") ||
      lower.includes("mode") ||
      lower.includes("source")
    ) {
      reason = tx(
        "Invalid simulation or audit parameter",
        "仿真或审计参数无效",
        "模擬或審計參數無效"
      );
    } else if (
      lower.includes("budget") ||
      lower.includes("slot") ||
      lower.includes("batch") ||
      lower.includes("penalty")
    ) {
      reason = tx(
        "Invalid optimization constraint value",
        "优化约束参数无效",
        "最佳化約束參數無效"
      );
    } else {
      reason = tx("Invalid request parameters", "请求参数校验未通过", "請求參數校驗未通過");
    }
  } else if (status === 404) {
    if (lower.includes("rebuilt") || lower.includes("artifact")) {
      reason = tx(
        "Rebuilt audit artifact not found",
        "未找到本地重建审计产物",
        "未找到本地重建審計產物"
      );
    } else if (lower.includes("day") || lower.includes("date")) {
      reason = tx(
        "Requested replay day not found",
        "未找到指定的历史回放日期",
        "未找到指定的歷史回放日期"
      );
    } else if (lower.includes("order")) {
      reason = tx("Requested order not found", "未找到指定订单", "未找到指定訂單");
    } else {
      reason = tx(
        "Requested resource not found",
        "未找到请求的资源或审计数据",
        "未找到請求的資源或審計資料"
      );
    }
  } else if (status === 401 || status === 403) {
    reason = tx("Access denied by backend service", "后端服务拒绝访问", "後端服務拒絕存取");
  } else if (status === 408 || status === 504) {
    reason = tx("Backend request timed out", "后端请求超时", "後端請求逾時");
  } else if (status === 429) {
    reason = tx(
      "Too many requests; please retry shortly",
      "请求过于频繁，请稍后重试",
      "請求過於頻繁，請稍後重試"
    );
  } else if (status != null && status >= 500) {
    reason = tx(
      "Backend service error; data temporarily unavailable",
      "后端服务异常，数据暂不可用",
      "後端服務異常，資料暫不可用"
    );
  } else {
    reason = tx(
      "Request failed or backend service unreachable",
      "请求失败或后端服务暂不可达",
      "請求失敗或後端服務暫不可達"
    );
  }

  return status != null ? `HTTP ${status}: ${reason}` : reason;
}

export function sanitizeCaughtError(err: unknown, langOrZh: boolean | string = false): string {
  if (err instanceof ApiClientError) {
    return err.localizedMessage(langOrZh);
  }
  return sanitizeApiError(null, "", langOrZh);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new ApiClientError(res.status, text);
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
  onlineDecisionStudy: () =>
    request<OnlineStudyResponse>("/api/v1/online-decision/study"),
  onlineDecisionReplay: (payload: {
    day_index?: number;
    date?: string;
    policy: string;
    compare_policy: string;
    budget_scale: number;
    capacity_scale: number;
  }) =>
    request<OnlineReplayResponse>("/api/v1/online-decision/replay", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
