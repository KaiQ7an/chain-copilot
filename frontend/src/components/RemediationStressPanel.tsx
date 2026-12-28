import { useEffect, useId, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface RemediationAudit {
  experiment_version?: string;
  load_source?: string;
  data_digest_details?: { short_digest: string };
  is_sample_business_parameters: boolean;
  parameter_source: string;
  sample_parameters_notice?: string;
  lane: string;
  days_evaluated: number;
  skipped_days: number;
  summary: {
    total_orders: number;
    normal_count: number;
    remediated_count: number;
    unresolved_count: number;
    fulfillment_rate_pct: number;
    unfulfilled_order_ratio: number;
    total_selling_revenue_usd: number;
    total_buying_cost_usd: number;
    total_remediation_cost_usd: number;
    total_sla_penalty_usd: number;
    total_unresolved_penalty_usd: number;
    total_cost_usd: number;
    net_gross_profit_usd: number;
    gross_margin_pct: number;
    gross_margin_change_pct: number;
  };
  action_counts: Record<string, number>;
  approval_counts: Record<string, number>;
  baseline_comparison: {
    optimal_vs_no_remediation: {
      total_cost_savings_usd: number;
      net_gross_profit_gain_usd: number;
      gross_margin_gain_pct: number;
      unresolved_orders_reduced: number;
      fulfillment_rate_gain_pct: number;
    };
  };
}

interface StressCell {
  net_gross_margin_pct?: number;
  mean_total_cost_usd: number;
  p95_total_cost_usd: number;
  cvar95_total_cost_usd: number;
  unfulfilled_order_ratio: number;
  gross_margin_change_pct: number;
}

interface CvarStressAudit {
  audit_mode?: string;
  scope?: string;
  selected?: { alpha: number };
  resolved_path?: string;
  splits?: Record<string, { days: number; orders: number; first_day: string; last_day: string }>;
  experiment_version?: string;
  load_source?: string;
  data_digest_details?: { short_digest: string };
  is_sample_business_parameters: boolean;
  parameter_source: string;
  days_evaluated: number;
  matrix: Record<string, Record<string, StressCell>>;
}

interface CustomSimResult {
  shock_type: string;
  severity: number;
  cvar_alpha: number;
  days_evaluated: number;
  baseline_no_remediation: StressCell;
  static_heuristic_remediation: StressCell;
  custom_cvar_policy: StressCell;
}

const ACTION_LABELS: Record<string, { en: string; zh: string }> = {
  A: { en: "A: Wait Release", zh: "A: 等待原舱位释放" },
  B: { en: "B: Switch Carrier", zh: "B: 更换承运人" },
  C: { en: "C: Spot Slots", zh: "C: 采购现货舱位" },
  D: { en: "D: Next Sailing", zh: "D: 延至下一航次" },
  E: { en: "E: Split Cargo", zh: "E: 拆分货物运输" },
  F: { en: "F: Sea-to-Air", zh: "F: 海运转空运" },
};

const SCENARIO_LABELS: Record<string, { en: string; zh: string }> = {
  nominal: { en: "Nominal (Baseline)", zh: "常规基准 (Nominal)" },
  demand_surge: { en: "Demand Surge (1.56×/2.20×)", zh: "需求暴涨 (Demand Surge)" },
  slot_reduction: { en: "Slot Reduction (-50%)", zh: "舱位缩减 (Slot Reduction)" },
  freight_rate_spike: { en: "Freight Rate Spike", zh: "运价飙升 (Rate Spike)" },
  sailing_cancellation: { en: "Sailing Cancellation", zh: "航次取消 (Cancellation)" },
};

const DARK_TOOLTIP = {
  contentStyle: {
    backgroundColor: "#020617",
    borderColor: "#475569",
    borderRadius: 8,
    fontSize: 11,
    color: "#f8fafc",
  },
  labelStyle: { color: "#7dd3fc", fontWeight: 600 },
  itemStyle: { color: "#f8fafc" },
};

export function RemediationStressPanel({ zh }: { zh: boolean }) {
  const shockId = useId();
  const sevId = useId();
  const alphaId = useId();

  const [rem, setRem] = useState<RemediationAudit | null>(null);
  const [cvar, setCvar] = useState<CvarStressAudit | null>(null);
  const [mode, setMode] = useState("isolated");
  const [source, setSource] = useState("frozen");
  const [auditError, setAuditError] = useState("");
  const [simError, setSimError] = useState("");
  const [scenario, setScenario] = useState<string>("demand_surge");

  const [simShock, setSimShock] = useState<string>("demand_surge");
  const [simSev, setSimSev] = useState<string>("1.0");
  const [simAlpha, setSimAlpha] = useState<string>("0.5");
  const [simRes, setSimRes] = useState<CustomSimResult | null>(null);
  const [simBusy, setSimBusy] = useState(false);

  useEffect(() => {
    fetch("/api/remediation/summary").then((r) => r.ok ? r.json() : null)
      .then(setRem).catch(() => {});
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setCvar(null); setAuditError(""); setSimRes(null); setSimError("");
    fetch(`/api/${mode === "isolated" ? "cvar-isolation" : "cvar-stress"}/summary?source=${source}`, { signal: controller.signal })
      .then(async (r) => { if (!r.ok) throw new Error(await r.text()); return r.json(); })
      .then(setCvar).catch((e) => { if (e.name !== "AbortError") setAuditError(String(e)); });
    return () => controller.abort();
  }, [mode, source]);

  const actionChartData = useMemo(() => {
    if (!rem) return [];
    return (["A", "B", "C", "D", "E", "F"] as const).map((code) => ({
      code,
      label: zh ? ACTION_LABELS[code].zh : ACTION_LABELS[code].en,
      orders: rem.action_counts[code] ?? 0,
    }));
  }, [rem, zh]);

  async function runCustomStress() {
    setSimBusy(true);
    setSimRes(null); setSimError("");
    try {
      const qs = new URLSearchParams({
        shock_type: simShock,
        severity: simSev,
        cvar_alpha: simAlpha,
        mode,
      });
      const res = await fetch(`/api/cvar-stress/simulate?${qs.toString()}`);
      if (!res.ok) throw new Error(await res.text());
      setSimRes(await res.json());
    } catch (e) {
      setSimError(String(e));
    } finally {
      setSimBusy(false);
    }
  }

  const scenarioMatrix = cvar?.matrix?.[scenario] ?? {};

  return (
    <section
      className="space-y-5 rounded-2xl border border-cyan-900/70 bg-slate-900/90 p-5 text-sm text-slate-200"
      data-testid="remediation-cvar"
    >
      <div className="flex flex-wrap gap-3">
        <label>Audit mode <select className="bg-slate-900 text-sky-200" aria-label="Audit mode" value={mode} disabled={simBusy} onChange={(e) => setMode(e.target.value)}>
          <option value="isolated">隔离历史重分析 / Isolated retrospective</option>
          <option value="legacy">历史模拟 / Legacy test-informed simulation</option>
        </select></label>
        <label>Artifact source <select className="bg-slate-900 text-sky-200" aria-label="Artifact source" value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="frozen">Frozen</option><option value="rebuilt">Rebuilt</option><option value="auto">Auto (explicit resolution)</option>
        </select></label>
      </div>
      {auditError && <p role="alert" className="text-rose-300">{auditError} — No legacy fallback.</p>}
      {cvar && <div data-testid="audit-provenance" className="text-xs text-amber-200">
        <p>{cvar.audit_mode} · {cvar.load_source} · {cvar.scope}</p>
        <p className="break-all">{cvar.resolved_path}</p>
        {cvar.selected && <p>Validation-selected α={cvar.selected.alpha}. 相同预订，风险权重无额外增益 / Identical bookings; no added benefit from risk weights.</p>}
        {cvar.splits && Object.entries(cvar.splits).map(([name, split]) => <p key={name}>{name}: {split.first_day} → {split.last_day}, {split.days} days / {split.orders} orders</p>)}
        <p>公开 DataCo 历史重分析；示例成本，非企业收益或全新外部验证。Fulfillment is not on-time delivery; margin change is percentage points.</p>
        {mode === "isolated" && <p>取消航班下锁定策略成本高于启发式；需求激增下毛利仍为负 / Locked policy loses to the heuristic on cancellation costs; surge margin remains negative.</p>}
      </div>}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-white">
            {zh
              ? "V2.4 P1 & P2：6 种货代异常补救决策 (A–F) 与 CVaR95 极端压力测试"
              : "V2.4 P1 & P2: 6-Action Freight Remediation (A–F) & CVaR95 Stress Testing"}
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            {zh
              ? "基于天津→欧洲货代示例业务参数（明确标注为模拟参数，非 DSV 授权运价），对全部 147 天 / 9,766 单进行正常分配、6 种补救动作（A–F）与未解决订单全量核算，并基于 Rockafellar-Uryasev CVaR95 评估需求暴涨、舱位缩减、运价飙升与航次取消场景。"
              : "Models Tianjin-to-Europe freight exception remediation across all 147 days / 9,766 orders with clearly labeled sample business parameters (not authorized DSV rates), covering all 6 actions (A–F), Buy/Sell Rates, Gross Margin, CBM, and Approval Authority, plus Rockafellar-Uryasev CVaR95 stress tests."}
          </p>
        </div>
        {rem && (
          <span className="rounded-lg border border-amber-500/35 bg-amber-500/12 px-2.5 py-1 font-mono text-[10px] text-amber-200">
            SAMPLE PARAMS · {rem.parameter_source} · {rem.load_source}
          </span>
        )}
      </div>

      {/* P1 Freight Remediation */}
      {rem && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4 text-xs">
            <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
              <div className="text-[11px] text-slate-400">
                {zh ? "全量 147 天履约覆盖" : "Full 147-Day Fulfillment"}
              </div>
              <div className="mt-1 font-mono text-base font-semibold text-emerald-300">
                {rem.summary.fulfillment_rate_pct.toFixed(2)}% ({rem.days_evaluated}d, {rem.skipped_days} skipped)
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-slate-400">
                Normal {rem.summary.normal_count.toLocaleString()} · Remediated{" "}
                {rem.summary.remediated_count.toLocaleString()} · Unresolved {rem.summary.unresolved_count}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
              <div className="text-[11px] text-slate-400">
                {zh ? "较无补救基线总成本节省" : "Total Cost Savings vs No-Remediation"}
              </div>
              <div className="mt-1 font-mono text-base font-semibold text-sky-300">
                +${rem.baseline_comparison.optimal_vs_no_remediation.total_cost_savings_usd.toLocaleString()}
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-slate-400">
                Fulfillment +{rem.baseline_comparison.optimal_vs_no_remediation.fulfillment_rate_gain_pct.toFixed(2)} pp
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
              <div className="text-[11px] text-slate-400">
                {zh ? "净毛利 & 毛利率变化" : "Net Gross Profit & Margin"}
              </div>
              <div className="mt-1 font-mono text-base font-semibold text-white">
                ${rem.summary.net_gross_profit_usd.toLocaleString()} ({rem.summary.gross_margin_pct.toFixed(2)}%)
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-emerald-300">
                Margin gain vs no-remediation: +
                {rem.baseline_comparison.optimal_vs_no_remediation.gross_margin_gain_pct.toFixed(2)} pp
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
              <div className="text-[11px] text-slate-400">
                {zh ? "审批权限分布 (3,193 补救单)" : "Approval Authority (3,193 Remediated)"}
              </div>
              <div className="mt-1 space-y-0.5 font-mono text-[10px] text-slate-300">
                {Object.entries(rem.approval_counts).map(([role, cnt]) => (
                  <div key={role} className="flex justify-between">
                    <span className="truncate pr-2">{role}</span>
                    <span className="text-sky-300">{cnt}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
            <h3 className="mb-2 text-xs font-semibold text-slate-100">
              {zh ? "P1 六类货代补救动作分布 (A–F)" : "P1 Remediation Action Distribution (Actions A–F)"}
            </h3>
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={actionChartData} margin={{ top: 6, right: 16, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <XAxis dataKey="label" tick={{ fill: "#cbd5e1", fontSize: 10 }} />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                  <Tooltip {...DARK_TOOLTIP} />
                  <Legend wrapperStyle={{ fontSize: 10 }} />
                  <Bar
                    dataKey="orders"
                    name={zh ? "补救订单数" : "Remediated Orders"}
                    fill="#38bdf8"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* P2 CVaR95 & Extreme Stress Testing */}
      {cvar && (
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/75 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold text-slate-100">
              {zh
                ? "P2 CVaR95 风险厌恶优化与极端压力场景矩阵 (147 天)"
                : "P2 CVaR95 Risk-Averse Optimization & Extreme Stress Matrix (147 Days)"}
            </h3>
            <div className="flex flex-wrap gap-1">
              {Object.keys(cvar.matrix).map((sn) => (
                <button
                  key={sn}
                  type="button"
                  onClick={() => setScenario(sn)}
                  aria-pressed={scenario === sn}
                  className={`rounded-md border px-2 py-1 text-[10px] font-medium ${
                    scenario === sn
                      ? "border-cyan-400 bg-cyan-500/20 text-cyan-100"
                      : "border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {zh ? SCENARIO_LABELS[sn]?.zh ?? sn : SCENARIO_LABELS[sn]?.en ?? sn}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px] tabular-nums">
              <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <tr>
                  <th scope="col" className="py-1.5 pr-3">Policy</th>
                  <th scope="col" className="py-1.5 pr-3">Mean Cost/d</th>
                  <th scope="col" className="py-1.5 pr-3">P95 Cost/d</th>
                  <th scope="col" className="py-1.5 pr-3">CVaR95/d</th>
                  <th scope="col" className="py-1.5 pr-3">Unfulfilled %</th>
                  <th scope="col" className="py-1.5 pr-3">Fulfilled %</th>
                  <th scope="col" className="py-1.5 pr-3">Net Margin %</th>
                  <th scope="col" className="py-1.5">Gross Margin Δ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                {Object.entries(scenarioMatrix).map(([pname, cell]) => (
                  <tr
                    key={pname}
                    className={pname.startsWith("cvar95") ? "bg-cyan-500/8" : ""}
                  >
                    <td className="py-1.5 pr-3 font-sans text-slate-200">{pname}</td>
                    <td className="py-1.5 pr-3 text-slate-100">
                      ${cell.mean_total_cost_usd.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                    <td className="py-1.5 pr-3 text-amber-300">
                      ${cell.p95_total_cost_usd.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                    <td className="py-1.5 pr-3 font-semibold text-cyan-300">
                      ${cell.cvar95_total_cost_usd.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                    <td className="py-1.5 pr-3 text-emerald-300">
                      {(cell.unfulfilled_order_ratio * 100).toFixed(2)}%
                    </td>
                    <td className="py-1.5 text-slate-300">
                      {((1 - cell.unfulfilled_order_ratio) * 100).toFixed(2)}%
                    </td>
                    <td className="py-1.5 text-slate-300">{cell.net_gross_margin_pct?.toFixed(2) ?? "—"}%</td>
                    <td className="py-1.5 text-slate-300">
                      {cell.gross_margin_change_pct.toFixed(2)} pp
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Interactive Custom Stress Simulator */}
          <div className="border-t border-slate-800 pt-3">
            <p className="text-xs text-amber-200">{mode === "isolated" ? "隔离探索 / Isolated exploratory" : "历史模拟 / Legacy simulation"}: 37-day slice; custom α and severity do not update the frozen 147-day audit or validation selection.</p>
            {simError && <p role="alert" className="text-rose-300">{simError}</p>}
            <form
              className="flex flex-wrap items-end gap-3 text-xs"
              onSubmit={(e) => {
                e.preventDefault();
                void runCustomStress();
              }}
            >
              <label htmlFor={shockId}>
                {zh ? "冲击类型" : "Shock"}
                <br />
                <select
                  id={shockId}
                  value={simShock}
                  onChange={(e) => setSimShock(e.target.value)}
                  className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-sky-200"
                >
                  <option value="demand_surge">demand_surge</option>
                  <option value="slot_reduction">slot_reduction</option>
                  <option value="freight_rate_spike">freight_rate_spike</option>
                  <option value="sailing_cancellation">sailing_cancellation</option>
                </select>
              </label>
              <label htmlFor={sevId}>
                {zh ? "强度 (0.25–2.0)" : "Severity"}
                <br />
                <input
                  id={sevId}
                  type="number"
                  step="0.25"
                  min="0.25"
                  max="2.0"
                  value={simSev}
                  onChange={(e) => setSimSev(e.target.value)}
                  className="w-20 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-xs text-sky-200"
                />
              </label>
              <label htmlFor={alphaId}>
                CVaR α (0–1)
                <br />
                <input
                  id={alphaId}
                  type="number"
                  step="0.1"
                  min="0"
                  max="1"
                  value={simAlpha}
                  onChange={(e) => setSimAlpha(e.target.value)}
                  className="w-20 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-xs text-sky-200"
                />
              </label>
              <button
                type="submit"
                disabled={simBusy}
                data-testid="run-cvar-sim"
                className="rounded-lg bg-cyan-400 px-3.5 py-1.5 font-semibold text-slate-950 transition hover:bg-cyan-300 disabled:opacity-50"
              >
                {simBusy ? "…" : zh ? "运行自定义压力仿真" : "Simulate Stress"}
              </button>
            </form>

            {simRes && (
              <div
                className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3 font-mono text-[11px]"
                data-testid="cvar-sim-result"
              >
                {(
                  [
                    ["No Remediation", simRes.baseline_no_remediation],
                    ["Static Heuristic", simRes.static_heuristic_remediation],
                    [`Custom CVaR (α=${simRes.cvar_alpha})`, simRes.custom_cvar_policy],
                  ] as const
                ).map(([lbl, c]) => (
                  <div key={lbl} className="rounded-lg border border-slate-800 bg-slate-900/80 p-2.5">
                    <div className="font-sans font-semibold text-cyan-200">{lbl}</div>
                    <div className="mt-1 text-slate-100">
                      Mean ${c.mean_total_cost_usd.toFixed(0)} · CVaR95 ${c.cvar95_total_cost_usd.toFixed(0)}
                    </div>
                    <div className="text-slate-400">
                      Unfulfilled {(c.unfulfilled_order_ratio * 100).toFixed(2)}% · Margin Δ{" "}
                      {c.gross_margin_change_pct.toFixed(2)} pp
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
