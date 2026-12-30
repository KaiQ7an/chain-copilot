import { useI18n } from "../i18n";
import type { BatchOptimizeResponse } from "../types";

export const usd = (v?: number | null) => (v == null ? "—" : "$" + v.toFixed(2));

const STRATEGY_LABELS: Record<string, { en: string; cn: string; tw: string }> = {
  "Baseline (No Upgrade)": { en: "Baseline (No Upgrade)", cn: "基线（不升级）", tw: "基線（不升級）" },
  "Bang-for-Buck": { en: "Bang-for-Buck", cn: "性价比优先", tw: "性價比優先" },
  "Risk-First": { en: "Risk-First", cn: "风险优先", tw: "風險優先" },
  baseline_keep_current: {
    en: "Baseline (Keep Current)",
    cn: "基线（维持原档）",
    tw: "基線（維持原檔）",
  },
  cp_sat_exact: { en: "CP-SAT Exact Optimal", cn: "CP-SAT 精确最优", tw: "CP-SAT 精確最優" },
  bang_for_buck_greedy: { en: "Bang-for-Buck Greedy", cn: "性价比贪心", tw: "性價比貪心" },
  risk_first_greedy: { en: "Risk-First Greedy", cn: "高风险优先贪心", tw: "高風險優先貪心" },
};

export function Review({ r, zh: _zh }: { r: BatchOptimizeResponse; zh: boolean }) {
  const { tx } = useI18n();
  const c = r.constraints;
  const cp = r.cp_sat;
  const g = r.bang_for_buck_greedy;
  const unseen = r.allocations.filter((a) => a.unseen_category).length;
  const extreme = r.allocations.filter((a) => [0, 1].includes(a.new_calibrated_prob)).length;

  return (
    <section
      data-testid="review"
      className="space-y-3 rounded-lg border border-divider bg-field p-4 text-xs leading-5 text-secondary"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 font-semibold text-ink">
          <span>{tx("Last run · Booking review", "求解核验 · 订舱复核", "求解核驗 · 訂艙複核")}</span>
          <span className="inline-flex items-center gap-2 font-mono text-xs">
            <i aria-hidden="true" className={`cc-dot ${r.status === "OPTIMAL" ? "bg-success" : r.status === "INFEASIBLE" ? "bg-danger" : "bg-muted"}`} />
            {r.status}
          </span>
          {r.replay_day && (
            <span className="font-mono text-secondary">
              {r.replay_day} {r.waves?.join(" + ")}
            </span>
          )}
        </div>
        <div className="cc-num font-mono text-xs text-secondary">
          {r.batch_size} {tx("orders", "单", "單")} · {usd(c.total_budget_usd)} ·{" "}
          {(c.penalty_multiplier * 100).toFixed(0)}% · Same Day ≤ {c.cutoff_hours?.["Same Day"]}h ·{" "}
          {c.market_express_cap}/market
        </div>
      </div>

      <div className="cc-num font-mono text-xs text-secondary">
        {tx("Options past cut-off", "截单拦截候选", "截單攔截候選")}: {c.cutoff_blocked_candidates} ·{" "}
        {Object.entries(c.shared_capacities)
          .map(([m, n]) => `${m} ${cp?.tier_usage[m] ?? r.baseline.tier_usage[m]}/${n}`)
          .join(" · ")}{" "}
        {cp ? "" : "(baseline)"}
      </div>

      {!r.baseline.feasible && (
        <p className="rounded-lg border border-warning bg-warning-bg px-3 py-2 text-xs text-warning">
          {tx(
            "Original bookings exceed capacity. Keep-all is an infeasible reference.",
            "原方案超出运力，维持原档仅作不可行参照。",
            "原方案超出運力，維持原檔僅作不可行參照。"
          )}
        </p>
      )}

      {cp && (
        <>
          <div className="table-wrapper-matrix">
            <table className="cc-table cc-num">
              <thead>
                <tr>
                  <th scope="col" className="text-left">
                    {tx("Plan", "策略", "策略")}
                  </th>
                  <th scope="col" className="text-left">
                    {tx("Status", "状态", "狀態")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Spend", "升级费", "升級費")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Mean risk", "平均风险", "平均風險")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Model loss", "模型损失", "模型損失")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Time ms", "耗时 ms", "耗時 ms")}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-divider font-mono text-xs">
                {[r.baseline, cp, g, r.risk_first_greedy].map(
                  (p) =>
                    p && (
                      <tr
                        key={p.strategy}
                        className={p === cp ? "bg-raised" : ""}
                      >
                        <th
                          scope="row"
                          title={p.strategy}
                          className="px-3 py-2 text-left font-sans font-medium text-ink"
                        >
                          {STRATEGY_LABELS[p.strategy]
                            ? tx(
                                STRATEGY_LABELS[p.strategy].en,
                                STRATEGY_LABELS[p.strategy].cn,
                                STRATEGY_LABELS[p.strategy].tw
                              )
                            : p.strategy}
                        </th>
                        <td className="px-3 py-2 text-left text-secondary">
                          {p.status ?? (p.feasible ? "FEASIBLE" : "INVALID")}
                        </td>
                        <td className="px-3 py-2 text-right text-secondary">
                          {usd(p.total_upgrade_cost_usd)}
                        </td>
                        <td className="px-3 py-2 text-right text-secondary">
                          {(100 * p.mean_late_probability).toFixed(2)}%
                        </td>
                        <td className="px-3 py-2 text-right font-semibold text-ink">
                          {usd(p.total_expected_loss_usd)}
                        </td>
                        <td className="px-3 py-2 text-right text-secondary">
                          {p.runtime_ms ?? "—"}
                        </td>
                      </tr>
                    )
                )}
              </tbody>
            </table>
          </div>

          <div className="cc-num flex flex-wrap items-center justify-between gap-2 text-xs text-secondary">
            <span>
              {tx("Model loss reduction vs greedy", "相对强贪心的模型损失降幅", "相對強貪心的模型損失降幅")}:{" "}
              <strong className="font-mono text-success">
                {usd(r.combinatorial_gain_vs_strong_greedy_usd)}
              </strong>{" "}
              · {r.decision_differences} {tx("different assignments", "单选择不同", "單選擇不同")}
            </span>
            <span className="font-mono text-secondary">
              {Object.entries(cp.market_upgrade_usage)
                .map(([m, n]) => `${m} ${n}/${c.market_express_cap}`)
                .join(" · ")}
            </span>
          </div>

          <p className="rounded-lg border border-divider bg-surface px-3 py-2 text-xs text-warning">
            {unseen} {tx("orders with unseen categories", "单品类在训练期未见", "單品類在訓練期未見")} ·{" "}
            {extreme}{" "}
            {tx(
              "scores at 0 or 1. Verify manually. Switching changes the SLA. SHAP describes model behavior only.",
              "单评分达 0 或 1，需人工核实。换档同时改变承诺时限，SHAP 仅解释模型行为。",
              "單評分達 0 或 1，須人工核實。換檔同時改變承諾時限，SHAP 僅解釋模型行為。"
            )}
          </p>

          <details className="cc-details rounded-lg border border-divider bg-surface px-3 py-2">
            <summary className="font-medium text-accent">
              {tx(
                "Review all decisions and eligible quotes",
                "逐单对比与可选报价",
                "逐單對比與可選報價"
              )}
            </summary>
            <div className="mt-2 max-h-72 space-y-2 overflow-auto border-t border-divider pt-2">
              {r.allocations.map((a) => (
                <div
                  className="rounded border border-divider bg-field p-2.5 text-xs"
                  key={a.order_id}
                >
                  <b className={a.greedy_mode !== a.recommended_mode ? "text-warning" : "text-ink"}>
                    {a.order_id} · {a.market} · {a.order_hour}h · {a.current_mode}
                  </b>
                  <div className="cc-num mt-1 text-secondary">
                    CP-SAT → {a.recommended_mode} · Greedy → {a.greedy_mode} ·{" "}
                    {tx("Penalty", "罚金", "罰金")} {usd(a.penalty_usd)}
                  </div>
                  <div className="cc-num mt-1 space-y-0.5 font-mono text-xs text-secondary">
                    {Object.entries(a.options).map(([m, o]) => (
                      <div key={m}>
                        {m} · {usd(o.upgrade_cost_usd)} + {(100 * o.calibrated_prob).toFixed(2)}% ×{" "}
                        {usd(a.penalty_usd)} ≈ {usd(o.expected_loss_cents / 100)}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </details>
        </>
      )}
    </section>
  );
}
