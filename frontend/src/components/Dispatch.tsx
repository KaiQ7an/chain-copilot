import { useId, useState } from "react";
import { ApiClientError, sanitizeApiError, sanitizeCaughtError } from "../api";
import { useI18n } from "../i18n";
import { FieldControl, Panel } from "./ui";

type Decision = {
  id: string;
  original: string;
  selected: string;
  promise_days: number;
  fee: number;
  risk: number;
  base_risk: number;
  support: number;
};
type Wave = {
  end: number;
  orders: number;
  reserved: number;
  budget_before: number;
  budget_after?: number;
  slots_before: Record<string, number>;
  slots_after?: Record<string, number>;
  reason?: string[];
  decisions: Decision[];
  status: string;
};
type Plan = {
  complete: boolean;
  waves: Wave[];
  loss_cents: number | null;
  committed_cents: number;
  mean_risk: number | null;
};

const keys = ["cp", "greedy", "protected", "protected_greedy", "oracle"] as const;
type Key = (typeof keys)[number];
type Report = Record<Key, Plan> & {
  day: string;
  orders: number;
  config: { budget_cents: number; tiers: Record<string, { slots: number }> };
};

const money = (c?: number | null) => (c == null ? "—" : "$" + (c / 100).toFixed(2));
const pct = (p: number | null) => (p == null ? "—" : (p * 100).toFixed(2) + "%");

export function Dispatch({ zh: _zh }: { zh: boolean }) {
  const { lang, tx } = useI18n();
  const dayId = useId();
  const budgetId = useId();
  const slotsId = useId();

  const [day, setDay] = useState("2017-10-24");
  const [slots, setSlots] = useState("8");
  const [budget, setBudget] = useState("250");
  const [key, setKey] = useState<Key>("cp");
  const [result, setResult] = useState<Report>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const labels = [
    tx("Wave CP-SAT", "按班 CP-SAT", "按班 CP-SAT"),
    tx("Wave greedy", "按班贪心", "按班貪心"),
    tx("Reserve CP-SAT", "预留 CP-SAT", "預留 CP-SAT"),
    tx("Reserve greedy", "预留贪心", "預留貪心"),
    tx("Full day · hindsight", "全天已知 · 参考", "全天已知 · 參考"),
  ];

  async function run() {
    setBusy(true);
    setError("");
    setResult(undefined);
    try {
      const response = await fetch(`/api/dispatch/${day}?budget=${budget}&slots=${slots}`);
      if (!response.ok) {
        const text = await response.text().catch(() => response.statusText);
        throw new ApiClientError(response.status, text, lang);
      }
      const body = (await response.json()) as Report;
      setResult(body);
      setKey("cp");
    } catch (e) {
      setError(sanitizeCaughtError(e, lang) || sanitizeApiError(null, "", lang));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel
      testId="dispatch"
      title={tx(
        "Shift Planning Replay · Original Deadline Held Fixed",
        "分班订舱回放 · 固定原始承诺",
        "分班訂艙回放 · 固定原始承諾"
      )}
      subtitle={tx(
        "Independent public DataCo experiment with illustrative rates. Risk measures shipping past original promised days or cancellation; each shift locks its bookings using training P90 reserves.",
        "独立公开 DataCo 实验，示例费率。风险指发货超出原承诺天数或取消，每班结束锁定决策，预留量取训练期后续 Same Day 需求 P90。",
        "獨立公開 DataCo 實驗，示例費率。風險指發貨超出原承諾天數或取消，每班結束鎖定決策，預留量取訓練期後續 Same Day 需求 P90。"
      )}
    >
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void run();
        }}
      >
        <FieldControl id={dayId} label={tx("Test Day", "测试日期", "測試日期")}>
          <select
            id={dayId}
            className="cc-control font-mono"
            value={day}
            onChange={(e) => setDay(e.target.value)}
          >
            {["2017-10-24", "2017-09-11", "2017-09-26", "2018-01-28"].map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </FieldControl>

        <FieldControl id={budgetId} label={tx("Daily Budget (USD)", "日预算 (USD)", "日預算 (USD)")}>
          <input
            id={budgetId}
            required
            className="cc-control w-28 font-mono"
            type="number"
            min="0"
            max="5000"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
          />
        </FieldControl>

        <FieldControl id={slotsId} label={`Same Day ${tx("Slots", "舱位", "艙位")}`}>
          <input
            id={slotsId}
            required
            className="cc-control w-24 font-mono"
            type="number"
            min="0"
            max="100"
            value={slots}
            onChange={(e) => setSlots(e.target.value)}
          />
        </FieldControl>

        <button type="submit" disabled={busy} className="cc-btn-primary">
          {busy ? "…" : tx("Replay shifts", "回放三个班次", "回放三個班次")}
        </button>
      </form>

      {error && (
        <p role="alert" className="mt-3 rounded-lg border border-[#FF929C] bg-[#2B1720] p-3 text-xs text-[#ECF2F8]">
          {error}
        </p>
      )}

      {result && (
        <div className="mt-4 space-y-4 text-xs">
          <div className="cc-num rounded-lg border border-[#293B4D] bg-[#111927] px-3 py-2 font-mono text-[#ABC0D2]">
            {result.day} · {result.orders} {tx("orders", "单", "單")} ·{" "}
            {money(result.config.budget_cents)} · Same Day ×{" "}
            {result.config.tiers["Same Day"].slots} · 15% × Sales · 3 / market
          </div>

          <div className="table-wrapper-matrix">
            <table className="cc-table cc-num">
              <thead>
                <tr>
                  <th scope="col" className="text-left">
                    {tx("Inspect policy", "选择策略", "選擇策略")}
                  </th>
                  <th scope="col" className="text-left">
                    {tx("Coverage", "完成情况", "完成情況")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Committed", "已承诺费用", "已承諾費用")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Risk", "平均风险", "平均風險")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Model loss", "模型损失", "模型損失")}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#293B4D] font-mono text-xs">
                {keys.map((k, i) => {
                  const p = result[k];
                  const selected = k === key;
                  return (
                    <tr key={k} className={selected ? "bg-[#172235]" : ""}>
                      <th scope="row" className="px-3 py-2 text-left font-sans">
                        <button
                          type="button"
                          aria-pressed={selected}
                          data-testid={`plan-${k}`}
                          onClick={() => setKey(k)}
                          className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                            selected
                              ? "border-[#38BDF8] bg-[#111927] text-[#ECF2F8]"
                              : "border-[#293B4D] bg-[#0D131F] text-[#ABC0D2] hover:border-[#68869D]"
                          }`}
                        >
                          {labels[i]}
                        </button>
                      </th>
                      <td
                        className={`px-3 py-2 text-left font-sans font-medium ${
                          p.complete ? "text-[#6CD5B1]" : "text-[#F3BA69]"
                        }`}
                      >
                        {p.complete ? tx("Complete", "完成", "完成") : tx("Stopped", "中止", "中止")}
                      </td>
                      <td className="px-3 py-2 text-right text-[#ABC0D2]">
                        {money(p.committed_cents)}
                      </td>
                      <td className="px-3 py-2 text-right text-[#ABC0D2]">{pct(p.mean_risk)}</td>
                      <td className="px-3 py-2 text-right font-semibold text-[#ECF2F8]">
                        {money(p.loss_cents)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3" data-testid="waves">
            {result[key].waves.map((w) => (
              <div
                key={w.end}
                className="cc-num space-y-1.5 rounded-lg border border-[#293B4D] bg-[#111927] p-3.5 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <b className="font-mono text-[#ECF2F8]">
                    {key === "oracle" ? "24h" : `${String(w.end).padStart(2, "0")}:59`} ·{" "}
                    {w.orders} {tx("orders", "单", "單")}
                  </b>
                  <span
                    className={`rounded border px-1.5 py-0.5 font-mono text-xs ${
                      w.status === "OPTIMAL"
                        ? "border-[#6CD5B1] bg-[#102621] text-[#6CD5B1]"
                        : "border-[#FF929C] bg-[#2B1720] text-[#FF929C]"
                    }`}
                  >
                    {w.status}
                  </span>
                </div>
                <div className="font-mono text-[#ABC0D2]">
                  {money(w.budget_before)} → {money(w.budget_after)}
                </div>
                <div className="font-mono text-[#92A8BC]">
                  Same Day {w.slots_before["Same Day"]} → {w.slots_after?.["Same Day"] ?? "—"} ·{" "}
                  {tx("Held", "预留", "預留")} {w.reserved}
                </div>
                {w.reason?.map((r) => (
                  <p className="text-[#F3BA69]" key={r}>
                    {r}
                  </p>
                ))}
                {w.decisions.length > 0 && (
                  <details className="cc-details border-t border-[#293B4D] pt-2">
                    <summary className="font-medium text-[#38BDF8]">
                      {tx("Inspect bookings", "逐单核对", "逐單核對")} ({w.decisions.length})
                    </summary>
                    <div className="mt-2 max-h-60 space-y-1.5 overflow-auto">
                      {w.decisions.map((a) => (
                        <p
                          className="rounded border border-[#293B4D] bg-[#0D131F] p-2 font-mono text-xs text-[#ABC0D2]"
                          key={a.id}
                        >
                          <span className="font-semibold text-[#ECF2F8]">{a.id}</span> · SLA{" "}
                          {a.promise_days}d · {money(a.fee)}
                          <br />
                          {a.original} → {a.selected}
                          <br />
                          {pct(a.base_risk)} → {pct(a.risk)} · n={a.support}
                        </p>
                      ))}
                    </div>
                  </details>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </Panel>
  );
}
