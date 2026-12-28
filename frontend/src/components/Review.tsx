import type { BatchOptimizeResponse } from "../types";

export const usd = (v?: number | null) => v == null ? "—" : "$" + v.toFixed(2);

export function Review({r, zh}: {r:BatchOptimizeResponse; zh:boolean}) {
  const c = r.constraints;
  const cp = r.cp_sat;
  const g = r.bang_for_buck_greedy;
  const unseen = r.allocations.filter(a => a.unseen_category).length;
  const extreme = r.allocations.filter(a => [0,1].includes(a.new_calibrated_prob)).length;
  return <section data-testid="review" className="mb-4 space-y-3 rounded-xl border border-sky-500/30 bg-slate-950/60 p-4 text-xs leading-relaxed text-slate-200">
    <div className="flex flex-wrap justify-between gap-2 font-semibold text-sky-200">
      <span>{zh ? "上次求解 · 订舱复核" : "Last run · Booking review"} / {r.status} {r.replay_day} {r.waves?.join(" + ")}</span>
      <span>{r.batch_size} × {zh ? "订单" : "orders"} · {usd(c.total_budget_usd)} · {c.penalty_multiplier*100}% · Same Day ≤ {c.cutoff_hours?.["Same Day"]}h · {c.market_express_cap} / market</span>
    </div>
    <div>{zh ? "截单排除的选项" : "Options past cut-off"} {c.cutoff_blocked_candidates} · {Object.entries(c.shared_capacities).map(([m,n])=> m+" "+(cp?.tier_usage[m] ?? r.baseline.tier_usage[m])+"/"+n).join(" · ")} {cp ? "" : "(baseline)"}</div>
    {!r.baseline.feasible && <p className="text-amber-200">{zh?"原方案超出运力，差额仅作参考。":"Original bookings exceed capacity. Keep-all is an infeasible reference."}</p>}
    {cp && <>
      <div className="overflow-x-auto">
        <table className="w-full text-left tabular-nums">
          <thead className="text-slate-400"><tr>{(zh ? ["策略","状态","升级费","平均风险","模型损失","耗时 ms"] : ["Plan","Status","Spend","Mean risk","Model loss","Time ms"]).map(h=><th key={h}>{h}</th>)}</tr></thead>
          <tbody>{[r.baseline,cp,g,r.risk_first_greedy].map(p=>p && <tr key={p.strategy} className="border-t border-slate-800">
            <td className="py-1 pr-3">{p.strategy}</td><td>{p.status ?? (p.feasible ? "FEASIBLE" : "INVALID")}</td>
            <td>{usd(p.total_upgrade_cost_usd)}</td><td>{(100*p.mean_late_probability).toFixed(2)}%</td><td>{usd(p.total_expected_loss_usd)}</td><td>{p.runtime_ms ?? "—"}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p>{zh ? "相对贪心的模型损失降幅" : "Model loss reduction vs greedy"} {usd(r.combinatorial_gain_vs_strong_greedy_usd)} · {r.decision_differences} {zh ? "单选择不同" : "different assignments"} · {Object.entries(cp.market_upgrade_usage).map(([m,n])=>m+" "+n+"/"+c.market_express_cap).join(" · ")}</p>
      <p className="text-amber-200">{unseen} {zh ? "单品类在训练期未见" : "orders with unseen categories"} · {extreme} {zh ? "单评分达 0 或 1，需人工核实。换档同时改变承诺时限，SHAP 仅解释模型。" : "scores at 0 or 1. Verify manually. Switching changes the SLA. SHAP describes model behavior only."}</p>
      <details><summary className="cursor-pointer text-sky-300">{zh ? "逐单对比与可选报价" : "Review all decisions and eligible quotes"}</summary>
        <div className="mt-2 max-h-72 overflow-auto">{r.allocations.map(a=><div className="border-t border-slate-800 py-2" key={a.order_id}>
          <b className={a.greedy_mode!==a.recommended_mode ? "text-amber-200" : ""}>{a.order_id} · {a.market} · {a.order_hour}h · {a.current_mode}</b>
          <div>CP-SAT → {a.recommended_mode} · Greedy → {a.greedy_mode} · {zh?"罚金":"Penalty"} {usd(a.penalty_usd)}</div>
          {Object.entries(a.options).map(([m,o])=><div key={m} className="text-slate-400">{m} · {usd(o.upgrade_cost_usd)} + {(100*o.calibrated_prob).toFixed(2)}% × {usd(a.penalty_usd)} ≈ {usd(o.expected_loss_cents/100)}</div>)}
        </div>)}</div>
      </details>
    </>}
  </section>
}
