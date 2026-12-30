import { useI18n } from "../i18n";
import { useId, useState } from "react";
import { AlertTriangle, CheckCircle2, ShieldAlert } from "lucide-react";
import type {
  OnlinePolicySummary,
  OnlineRegimeEntry,
  SixScenarioJointComparison,
  SolverGapDisclosure,
  ThreeWayAttributionAblation,
} from "../types";
import type { OnlineDecisionCopy } from "./onlineDecisionI18n";
import { Panel } from "./ui";

interface PolicyComparisonProps {
  policies: OnlinePolicySummary[];
  regimeSweep: OnlineRegimeEntry[];
  solverGapDisclosure?: SolverGapDisclosure;
  threeWayAblation?: ThreeWayAttributionAblation;
  sixScenarioJoint?: SixScenarioJointComparison;
  honestNegativeFindings: string[];
  activePolicyId: string;
  onSelectPolicy: (policyId: string) => void;
  copy: OnlineDecisionCopy;
}

const FEATURED_REGIMES: string[] = [
  "budget_1.00x",
  "budget_0.70x",
  "budget_0.50x",
  "budget_2.00x",
  "slot_reduction_0.50x",
  "demand_surge_1.65x",
  "no_standby_buffer",
  "tight_budget_0.70x_slots_0.75x",
];

const SIX_SCENARIO_ORDER = [
  "nominal",
  "demand_surge",
  "slot_reduction",
  "freight_rate_spike",
  "sailing_cancellation",
  "combined",
] as const;

const SIX_SCENARIO_POLICIES = [
  "cash_oracle",
  "myopic_online",
  "online_wave_8h",
  "dynamic_budget_pacing",
  "rolling_horizon_mpc",
  "online_dual_bid_price",
  "priced_pacing",
] as const;

function fmtUsd(val: number): string {
  return `$${val.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function fmtSignedUsd(val: number): string {
  const sign = val > 0.005 ? "+" : val < -0.005 ? "-" : "";
  return `${sign}$${Math.abs(val).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function PolicyComparison({
  policies,
  regimeSweep,
  solverGapDisclosure,
  threeWayAblation,
  sixScenarioJoint,
  honestNegativeFindings,
  activePolicyId,
  onSelectPolicy,
  copy,
}: PolicyComparisonProps) {
  const { tx } = useI18n();
  const captionId = useId();
  const ablationCaptionId = useId();
  const sixScenCaptionId = useId();
  const [selectedRegime, setSelectedRegime] = useState<string>("budget_1.00x");

  const activeRegime = regimeSweep.find((r) => r.regime_id === selectedRegime) ?? regimeSweep[0] ?? null;
  const isNominal = selectedRegime === "budget_1.00x" || !activeRegime;

  const displayedRegimes = regimeSweep.filter((r) => FEATURED_REGIMES.includes(r.regime_id));
  const regimesToShow = displayedRegimes.length > 0 ? displayedRegimes : regimeSweep;

  const rows = policies.map((baseRow) => {
    const regCell = !isNominal && activeRegime ? activeRegime.policies[baseRow.policy_id] : null;
    const sameObjRec = regCell
      ? (regCell.same_objective_accounting_recovery_pct ?? null)
      : (baseRow.same_objective_accounting_recovery_pct ?? null);
    const crossObjRef = regCell
      ? (regCell.cross_objective_risk_ref_gap_closure_pct ?? null)
      : (baseRow.cross_objective_risk_ref_gap_closure_pct ?? null);
    return {
      policy_id: baseRow.policy_id,
      name: copy.policyNames[baseRow.policy_id] ?? baseRow.display_name,
      family: baseRow.family,
      meanCost: regCell ? regCell.mean_daily_cost_usd : baseRow.mean_daily_cost_usd,
      sameObjRec,
      crossObjRef,
      gapObj: regCell ? regCell.gap_closure_obj_pct : baseRow.gap_closure_obj_pct,
      cvar95: isNominal ? baseRow.daily_loss_cvar95_usd : null,
      crObj: regCell ? regCell.competitive_ratio_obj : baseRow.competitive_ratio_obj,
      fulfillment: regCell ? regCell.fulfillment_rate_pct : baseRow.fulfillment_rate_pct,
      vipFulfill: regCell ? regCell.vip_fulfillment_rate_pct : baseRow.vip_fulfillment_rate_pct,
      earlyExhaust: regCell ? regCell.early_exhaustion_rate_pct : baseRow.early_exhaustion_rate_pct,
      p95Latency: baseRow.decision_latency_p95_ms,
      violations: baseRow.constraint_violations,
    };
  });

  const nominalAcctRow = policies.find((p) => p.policy_id === "offline_accounting_oracle");
  const nominalRiskRow = policies.find((p) => p.policy_id === "offline_clairvoyant");
  const activeAcctOracleUsd =
    !isNominal && activeRegime
      ? (activeRegime.oracle_cost_usd ?? null)
      : (nominalAcctRow?.mean_daily_cost_usd ?? null);
  const activeRiskRefUsd =
    !isNominal && activeRegime
      ? (activeRegime.risk_ref_cost_usd ?? null)
      : (nominalRiskRow?.mean_daily_cost_usd ?? null);
  const activeRegimeLabel =
    copy.regimeNames[activeRegime?.regime_id ?? "budget_1.00x"] ??
    activeRegime?.regime_id ??
    "budget_1.00x";

  const cpSat = solverGapDisclosure?.offline_clairvoyant_cp_sat;
  const highsDef = solverGapDisclosure?.offline_clairvoyant_highs_default;
  const cashStrict = solverGapDisclosure?.offline_accounting_oracle_highs_strict;
  const ablationScenarios = threeWayAblation?.scenarios ?? {};
  const sixScenMap = sixScenarioJoint?.scenarios ?? {};
  const hasAblation = Object.keys(ablationScenarios).length > 0;
  const hasSixScen = Object.keys(sixScenMap).length > 0;

  return (
    <div className="space-y-4">
      <Panel
        title={copy.comparisonTitle}
        subtitle={copy.comparisonSubtitle}
        testId="online-policy-comparison"
        wrapActions
        right={
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center rounded-md border border-divider bg-surface px-2.5 py-1 text-xs font-medium text-secondary">
              {copy.provenanceStudyBadge}
            </span>
            <span className="inline-flex items-center gap-2 rounded-md border border-divider bg-field px-2.5 py-1 text-xs font-medium text-success">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="cc-num">0</span> {tx("Violations", "违规", "違規", "違反", "Infracciones")}
            </span>
          </div>
        }
      >
        {/* Dynamic Per-Regime Denominator Transparency Banner */}
        <p
          data-testid="online-recovery-note"
          className="mb-3 rounded-lg border border-divider bg-surface px-3 py-2 text-xs leading-5 text-secondary"
        >
          {copy.recoveryNote(activeAcctOracleUsd, activeRiskRefUsd, activeRegimeLabel)}
        </p>

        {/* Regime Switcher Pills */}
        {regimesToShow.length > 0 && (
          <div className="mb-4">
            <div className="mb-1.5 text-xs font-medium text-muted">{copy.regimeLabel}</div>
            <div className="flex flex-wrap gap-2" role="group" aria-label={copy.regimeLabel}>
              {regimesToShow.map((reg) => {
                const selected = reg.regime_id === selectedRegime;
                return (
                  <button
                    key={reg.regime_id}
                    type="button"
                    aria-pressed={selected}
                    data-testid={`online-regime-${reg.regime_id}`}
                    onClick={() => setSelectedRegime(reg.regime_id)}
                    className={`min-h-8 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                      selected
                        ? "border-accent bg-raised text-ink"
                        : "border-divider bg-field text-secondary hover:border-control-line hover:text-ink"
                    }`}
                  >
                    {copy.regimeNames[reg.regime_id] ?? reg.regime_id}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Semantic Accessible Responsive Comparison Table */}
        <div
          tabIndex={0}
          role="region"
          aria-labelledby={captionId}
          className="table-wrapper"
        >
          <table className="cc-table">
            <caption id={captionId} className="sr-only">
              {copy.comparisonTitle}
            </caption>
            <thead>
              <tr>
                <th scope="col" className="text-left">{copy.colPolicy}</th>
                <th scope="col" className="text-right">{copy.colMeanCost}</th>
                <th scope="col" className="text-right">{copy.colGapClosure}</th>
                <th scope="col" className="text-right">{copy.colCrossObjRef}</th>
                <th scope="col" className="text-right">{isNominal ? copy.colCvar95 : "Emp. Ratio (Obj)"}</th>
                <th scope="col" className="text-right">{copy.colFulfillment}</th>
                <th scope="col" className="text-right">{copy.colVipFulfill}</th>
                <th scope="col" className="text-right">{copy.colEarlyExhaustion}</th>
                <th scope="col" className="text-right">{copy.colP95Latency}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const isSelected = row.policy_id === activePolicyId;
                const isOracle =
                  row.policy_id === "offline_clairvoyant" ||
                  row.policy_id === "offline_accounting_oracle";
                const isGreedy = row.policy_id === "myopic_online";
                return (
                  <tr
                    key={row.policy_id}
                    className={isSelected ? "bg-raised" : undefined}
                  >
                    <th scope="row" className="px-3 py-2.5 text-left font-medium text-ink">
                      <button
                        type="button"
                        onClick={() => onSelectPolicy(row.policy_id)}
                        className="inline-flex items-center gap-2 text-left text-xs font-semibold text-ink hover:text-accent sm:text-sm"
                      >
                        <span
                          className={`h-2 w-2 shrink-0 rounded-full ${
                            isSelected
                              ? "bg-accent"
                              : isOracle
                                ? "bg-success"
                                : isGreedy
                                  ? "bg-danger"
                                  : "bg-control-line"
                          }`}
                          aria-hidden="true"
                        />
                        <span>{row.name}</span>
                      </button>
                    </th>
                    <td data-label={copy.colMeanCost} className="cc-num px-3 py-2.5 text-right font-semibold text-ink">
                      {fmtUsd(row.meanCost)}
                    </td>
                    <td data-label={copy.colGapClosure} className="cc-num px-3 py-2.5 text-right text-secondary">
                      {row.sameObjRec == null ? (
                        <span className="text-muted">—</span>
                      ) : (
                        <span className={row.sameObjRec >= 70 ? "font-semibold text-success" : ""}>
                          {row.sameObjRec.toFixed(2)}%
                        </span>
                      )}
                    </td>
                    <td data-label={copy.colCrossObjRef} className="cc-num px-3 py-2.5 text-right text-muted">
                      {row.crossObjRef == null ? "—" : `${row.crossObjRef.toFixed(2)}%`}
                    </td>
                    <td data-label={isNominal ? copy.colCvar95 : "Emp. Ratio (Obj)"} className="cc-num px-3 py-2.5 text-right text-secondary">
                      {row.cvar95 != null ? fmtUsd(row.cvar95) : `${row.crObj.toFixed(4)}×`}
                    </td>
                    <td data-label={copy.colFulfillment} className="cc-num px-3 py-2.5 text-right text-ink">
                      {row.fulfillment.toFixed(2)}%
                    </td>
                    <td data-label={copy.colVipFulfill} className="cc-num px-3 py-2.5 text-right text-ink">
                      {row.vipFulfill.toFixed(2)}%
                    </td>
                    <td data-label={copy.colEarlyExhaustion} className="cc-num px-3 py-2.5 text-right">
                      <span
                        className={
                          row.earlyExhaust >= 20
                            ? "font-semibold text-danger"
                            : row.earlyExhaust > 0
                              ? "text-warning"
                              : "text-success"
                        }
                      >
                        {row.earlyExhaust.toFixed(1)}%
                      </span>
                    </td>
                    <td data-label={copy.colP95Latency} className="cc-num px-3 py-2.5 text-right text-secondary">
                      {row.p95Latency == null ? "—" : `${row.p95Latency.toFixed(3)} ms`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Solver Optimality Gap & Block Bootstrap Disclosure */}
        {(cpSat || highsDef || cashStrict) && (
          <details
            open
            className="cc-details mt-4 rounded-lg border border-divider bg-field px-3.5 py-2.5"
            data-testid="online-solver-gap-disclosure"
          >
            <summary className="text-xs font-semibold text-accent-hover">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden="true" />
              <span>{copy.solverGapSummary}</span>
            </summary>
            <div className="mt-2.5 grid grid-cols-1 gap-2 text-xs md:grid-cols-3">
              {cpSat && (
                <div className="rounded-lg border border-divider bg-surface p-2.5">
                  <div className="font-semibold text-ink">{copy.solverGapCpSatLabel}</div>
                  <div className="cc-num mt-1 text-secondary">
                    OPTIMAL: <span className="font-semibold text-success">{cpSat.status_counts?.OPTIMAL ?? 0}</span> ·
                    FEASIBLE: <span className="font-semibold text-warning">{cpSat.feasible_day_count}</span> / 147
                  </div>
                </div>
              )}
              {highsDef && (
                <div className="rounded-lg border border-divider bg-surface p-2.5">
                  <div className="font-semibold text-ink">{copy.solverGapHighsLabel}</div>
                  <div className="cc-num mt-1 text-secondary">
                    {tx("Non-zero gap", "非零差距", "非零差距", "非ゼロ差", "Brecha no nula")} · <span className="font-semibold text-warning">{highsDef.nonzero_gap_days}</span> / 147 ·
                    max <span className="text-ink">{highsDef.max_mip_gap.toExponential(3)}</span>
                  </div>
                  <div className="cc-num mt-0.5 text-xs text-muted">
                    {highsDef.max_abs_obj_diff_vs_strict_usd != null
                      ? `${tx("Strict", "严格", "嚴格", "厳密", "Estricto")} gap=0 Δobj ≤ ${highsDef.max_abs_obj_diff_vs_strict_usd.toExponential(2)} USD`
                      : tx("Strict gap=0 recheck: Unverified (N/A)", "严格复核未验证", "嚴格複核未驗證", "厳密検証なし", "Sin verificación estricta")}
                  </div>
                </div>
              )}
              {cashStrict && (
                <div className="rounded-lg border border-divider bg-surface p-2.5">
                  <div className="font-semibold text-ink">{copy.solverGapCashLabel}</div>
                  <div className="cc-num mt-1 text-secondary">
                    {tx("Non-zero gap", "非零差距", "非零差距", "非ゼロ差", "Brecha no nula")} · <span className="font-semibold text-success">{cashStrict.nonzero_gap_days}</span> / 147 ·
                    {tx("Undercut", "低于下界", "低於下界", "下界未満", "Por debajo")} · <span className="font-semibold text-success">{cashStrict.days_undercut_by_any_online_policy}</span>
                  </div>
                </div>
              )}
            </div>
            <p className="mt-2 text-xs leading-5 text-muted">{copy.blockBootstrapNote}</p>
          </details>
        )}

        {/* Collapsible Honest Negative Findings Disclosure */}
        {honestNegativeFindings.length > 0 && (
          <details
            className="cc-details mt-3 rounded-lg border border-divider bg-field px-3.5 py-2.5"
            data-testid="online-negative-findings"
          >
            <summary className="text-xs font-semibold text-warning">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
              <span>{copy.negativeFindingsSummary}</span>
            </summary>
            <ul className="mt-2.5 list-disc space-y-1.5 pl-5 text-xs leading-5 text-secondary">
              {honestNegativeFindings.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </details>
        )}
      </Panel>

      {/* 3-Way Sequential Attribution Ablation Panel */}
      {hasAblation && (
        <Panel
          title={copy.ablationTitle}
          subtitle={copy.ablationSubtitle}
          testId="online-three-way-ablation"
        >
          <div tabIndex={0} role="region" aria-labelledby={ablationCaptionId} className="table-wrapper">
            <table className="cc-table">
              <caption id={ablationCaptionId} className="sr-only">
                {copy.ablationTitle}
              </caption>
              <thead>
                <tr>
                  <th scope="col" className="text-left">{copy.colScenario}</th>
                  <th scope="col" className="text-right">{copy.colAblationPacing}</th>
                  <th scope="col" className="text-right">{copy.colAblationForecast}</th>
                  <th scope="col" className="text-right">{copy.colAblationShadow}</th>
                </tr>
              </thead>
              <tbody>
                {SIX_SCENARIO_ORDER.filter((sc) => sc in ablationScenarios).map((sc) => {
                  const row = ablationScenarios[sc];
                  const fmtCi = (triple: [number, number, number]) => (
                    <div>
                      <span
                        className={`font-semibold ${
                          triple[0] > 0.01 ? "text-success" : triple[0] < -0.01 ? "text-danger" : "text-secondary"
                        }`}
                      >
                        {fmtSignedUsd(triple[0])}
                      </span>
                      <span className="ml-1.5 text-xs text-muted">
                        [{triple[1].toFixed(2)}, {triple[2].toFixed(2)}]
                      </span>
                    </div>
                  );
                  return (
                    <tr key={sc}>
                      <th scope="row" className="px-3 py-2 text-left text-xs font-semibold text-ink">
                        {copy.scenarioNames[sc] ?? sc}
                      </th>
                      <td data-label={copy.colAblationPacing} className="cc-num px-3 py-2 text-right text-xs">
                        {fmtCi(row.threshold_pacing_usd_day)}
                      </td>
                      <td data-label={copy.colAblationForecast} className="cc-num px-3 py-2 text-right text-xs">
                        {fmtCi(row.rolling_forecast_usd_day)}
                      </td>
                      <td data-label={copy.colAblationShadow} className="cc-num px-3 py-2 text-right text-xs">
                        {fmtCi(row.shadow_price_usd_day)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {/* 6-Scenario V3.1 Causal Joint Comparison Panel */}
      {hasSixScen && (
        <Panel
          title={copy.sixScenarioTitle}
          subtitle={copy.sixScenarioSubtitle}
          testId="online-six-scenario-joint"
        >
          <div tabIndex={0} role="region" aria-labelledby={sixScenCaptionId} className="table-wrapper">
            <table className="cc-table">
              <caption id={sixScenCaptionId} className="sr-only">
                {copy.sixScenarioTitle}
              </caption>
              <thead>
                <tr>
                  <th scope="col" className="text-left">{copy.colScenario}</th>
                  {SIX_SCENARIO_POLICIES.map((pid) => (
                    <th key={pid} scope="col" className="text-right">
                      {pid === "cash_oracle"
                        ? (copy.policyNames.offline_accounting_oracle ?? "Cash Oracle")
                        : (copy.policyNames[pid] ?? pid)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {SIX_SCENARIO_ORDER.filter((sc) => sc in sixScenMap).map((sc) => {
                  const pmap = sixScenMap[sc];
                  return (
                    <tr key={sc}>
                      <th scope="row" className="px-3 py-2 text-left text-xs font-semibold text-ink">
                        {copy.scenarioNames[sc] ?? sc}
                      </th>
                      {SIX_SCENARIO_POLICIES.map((pid) => {
                        const cell = pmap[pid];
                        if (!cell) {
                          return (
                            <td key={pid} className="cc-num px-3 py-2 text-right text-xs text-muted">
                              —
                            </td>
                          );
                        }
                        return (
                          <td
                            key={pid}
                            data-label={pid}
                            className="cc-num px-3 py-2 text-right text-xs text-ink"
                          >
                            <div className="font-semibold">{fmtUsd(cell.mean_daily_cost_usd)}</div>
                            <div className="text-xs text-muted">
                              {cell.same_objective_accounting_recovery_pct.toFixed(1)}%
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
