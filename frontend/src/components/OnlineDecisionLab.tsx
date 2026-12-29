import { useCallback, useEffect, useId, useMemo, useState, type CSSProperties } from "react";
import {
  AlertTriangle,
  Clock,
  DollarSign,
  Layers,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
  SlidersHorizontal,
} from "lucide-react";
import { api, sanitizeCaughtError } from "../api";
import { useI18n } from "../i18n";
import type { OnlineReplayResponse, OnlineStudyResponse } from "../types";
import { getOnlineDecisionCopy } from "./onlineDecisionI18n";
import { PolicyComparison } from "./PolicyComparison";
import { ResourceTimeline } from "./ResourceTimeline";
import { ApprovalBadge, KpiCard, Panel, PanelSkeleton } from "./ui";

const POLICY_OPTIONS = [
  "online_dual_bid_price",
  "dynamic_budget_pacing",
  "nested_protection_emsrb",
  "rolling_horizon_mpc",
  "hybrid_dual_protection",
  "myopic_online",
  "offline_clairvoyant",
  "offline_accounting_oracle",
] as const;

const BUDGET_SCALES = [0.5, 0.7, 0.85, 1.0, 1.2, 2.0] as const;
const CAPACITY_SCALES = [0.5, 0.75, 1.0, 1.25] as const;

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

function priorityStyle(tier: "P1" | "P2" | "P3" | "P4"): string {
  if (tier === "P1") return "border-[#FF929C] bg-[#2B1720] text-[#FF929C]";
  if (tier === "P2") return "border-[#F3BA69] bg-[#261E14] text-[#F3BA69]";
  if (tier === "P3") return "border-[#38BDF8] bg-[#111927] text-[#38BDF8]";
  return "border-[#293B4D] bg-[#111927] text-[#ABC0D2]";
}

export function OnlineDecisionLab() {
  const { lang } = useI18n();
  const copy = useMemo(() => getOnlineDecisionCopy(lang), [lang]);
  const zh = lang.startsWith("zh");

  const daySelectId = useId();
  const policySelectId = useId();
  const compareSelectId = useId();
  const budgetSelectId = useId();
  const capacitySelectId = useId();
  const sliderId = useId();
  const candidatesCaptionId = useId();

  const [study, setStudy] = useState<OnlineStudyResponse | null>(null);
  const [replay, setReplay] = useState<OnlineReplayResponse | null>(null);
  const [loadingStudy, setLoadingStudy] = useState(true);
  const [loadingReplay, setLoadingReplay] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [dayIndex, setDayIndex] = useState<number>(5);
  const [policy, setPolicy] = useState<string>("online_dual_bid_price");
  const [comparePolicy, setComparePolicy] = useState<string>("myopic_online");
  const [budgetScale, setBudgetScale] = useState<number>(1.0);
  const [capacityScale, setCapacityScale] = useState<number>(1.0);

  const [stepIdx, setStepIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);

  // Load 147-day study summary once
  useEffect(() => {
    let active = true;
    setLoadingStudy(true);
    api
      .onlineDecisionStudy()
      .then((data) => {
        if (!active) return;
        setStudy(data);
        setErrorMsg(null);
      })
      .catch((err) => {
        if (!active) return;
        setErrorMsg(sanitizeCaughtError(err, lang));
      })
      .finally(() => {
        if (active) setLoadingStudy(false);
      });
    return () => {
      active = false;
    };
  }, [lang]);

  // Run live causal replay whenever parameters change
  const runReplay = useCallback(() => {
    let cancelled = false;
    setLoadingReplay(true);
    setPlaying(false);
    api
      .onlineDecisionReplay({
        day_index: dayIndex,
        policy,
        compare_policy: comparePolicy,
        budget_scale: budgetScale,
        capacity_scale: capacityScale,
      })
      .then((data) => {
        if (cancelled) return;
        setReplay(data);
        // Position initially at first divergent decision if available, else middle of day
        const firstDiff = data.steps.findIndex((s) => s.counterfactual?.action_differs);
        setStepIdx(firstDiff >= 0 ? firstDiff : Math.min(0, Math.max(0, data.steps.length - 1)));
        setErrorMsg(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setErrorMsg(sanitizeCaughtError(err, lang));
      })
      .finally(() => {
        if (!cancelled) setLoadingReplay(false);
      });
    return () => {
      cancelled = true;
    };
  }, [dayIndex, policy, comparePolicy, budgetScale, capacityScale, lang]);

  useEffect(() => runReplay(), [runReplay]);

  // Playback timer
  const totalSteps = replay?.steps.length ?? 0;
  useEffect(() => {
    if (!playing || totalSteps <= 1) return;
    const timer = window.setInterval(() => {
      setStepIdx((prev) => {
        if (prev >= totalSteps - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 650);
    return () => window.clearInterval(timer);
  }, [playing, totalSteps]);

  const currentStep = replay && replay.steps.length > 0 ? replay.steps[Math.min(stepIdx, replay.steps.length - 1)] : null;
  const maxStep = Math.max(0, totalSteps - 1);

  const remBudgetPct = useMemo(() => {
    if (!replay || !currentStep || replay.request.effective_budget_usd <= 0) return 0;
    return Math.max(0, Math.min(100, (currentStep.remaining_budget_usd / replay.request.effective_budget_usd) * 100));
  }, [replay, currentStep]);

  const remCapPct = useMemo(() => {
    if (!replay || !currentStep || replay.request.effective_total_slots <= 0) return 0;
    return Math.max(0, Math.min(100, (currentStep.remaining_total_slots / replay.request.effective_total_slots) * 100));
  }, [replay, currentStep]);

  const sliderStyle = {
    "--attr-min": 0,
    "--attr-max": Math.max(1, maxStep),
    "--control-value": Math.min(stepIdx, Math.max(1, maxStep)),
  } as CSSProperties;

  if (loadingStudy && !study && !replay) {
    return <PanelSkeleton label={copy.loadingReplay} rows={6} />;
  }

  const activePolicyLabel = copy.policyNames[policy] ?? policy;
  const comparePolicyLabel = copy.policyNames[comparePolicy] ?? comparePolicy;
  const isSyntheticReplay = replay
    ? (replay.provenance.is_synthetic ?? replay.provenance.mode === "synthetic_fallback_simulation")
    : Boolean(study?.provenance.replay_is_synthetic);
  const isStressReplay =
    replay?.provenance.is_stress_counterfactual ??
    (Math.abs(budgetScale - 1.0) > 1e-9 || Math.abs(capacityScale - 1.0) > 1e-9);
  const replayBadgeText = isSyntheticReplay
    ? copy.provenanceSyntheticBadge
    : isStressReplay
      ? copy.provenanceStressBadge(budgetScale, capacityScale)
      : copy.provenanceBadge;
  const replayBadgeClass = isSyntheticReplay
    ? "border-[#F3BA69]/70 bg-[#261E14] text-[#F3BA69]"
    : isStressReplay
      ? "border-[#38BDF8]/70 bg-[#172235] text-[#7DD3FC]"
      : "border-[#38BDF8]/50 bg-[#111927] text-[#7DD3FC]";

  return (
    <div className="space-y-4" data-testid="online-decision-lab">
      {errorMsg && (
        <div
          role="alert"
          className="rounded-lg border border-[#FF929C] bg-[#2B1720] px-4 py-3 text-sm text-[#FF929C]"
        >
          {errorMsg}
        </div>
      )}

      {study && !study.data_available && (
        <div className="rounded-lg border border-[#F3BA69] bg-[#261E14] px-4 py-2.5 text-xs text-[#F3BA69]">
          {copy.degradedBanner}
        </div>
      )}

      {/* Main Live Replay Panel */}
      <Panel
        title={copy.panelTitle}
        subtitle={copy.panelSubtitle}
        wrapActions
        right={
          <span
            data-testid="online-provenance-badge"
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-semibold ${replayBadgeClass}`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {replayBadgeText}
          </span>
        }
      >
        {/* Top Real-Time Status Strip */}
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4" data-testid="online-status-strip">
          <KpiCard
            label={copy.statusCurrentTime}
            value={currentStep ? currentStep.timestamp : "00:00"}
            subtext={
              replay
                ? `${replay.request.date} · ${stepIdx + 1} / ${Math.max(1, totalSteps)}`
                : "—"
            }
            icon={<Clock className="h-4 w-4 text-[#38BDF8]" aria-hidden="true" />}
            size="secondary"
          />
          <KpiCard
            label={copy.statusRemBudget}
            value={currentStep ? fmtUsd(currentStep.remaining_budget_usd) : "—"}
            subtext={
              replay
                ? `${remBudgetPct.toFixed(0)}% / ${fmtUsd(replay.request.effective_budget_usd)}`
                : "—"
            }
            icon={<DollarSign className="h-4 w-4 text-[#38BDF8]" aria-hidden="true" />}
            tone={remBudgetPct <= 5 ? "danger" : remBudgetPct <= 20 ? "warning" : "accent"}
            progressPct={remBudgetPct}
            progressTone={remBudgetPct <= 5 ? "danger" : remBudgetPct <= 20 ? "warning" : "accent"}
            size="secondary"
          />
          <KpiCard
            label={copy.statusRemCapacity}
            value={currentStep ? `${currentStep.remaining_total_slots}` : "—"}
            subtext={
              currentStep && replay
                ? `Standby A: ${currentStep.remaining_standby_slots} / ${replay.request.effective_standby_slots}`
                : "—"
            }
            icon={<Layers className="h-4 w-4 text-[#6CD5B1]" aria-hidden="true" />}
            tone={remCapPct <= 10 ? "warning" : "success"}
            progressPct={remCapPct}
            progressTone={remCapPct <= 10 ? "warning" : "success"}
            size="secondary"
          />
          <KpiCard
            label={copy.statusExhaustion}
            value={
              replay?.exhaustion.policy_budget_exhausted_hour != null
                ? copy.exhaustedAt(replay.exhaustion.policy_budget_exhausted_hour)
                : copy.noExhaustion
            }
            subtext={copy.compareExhaustedNote(replay?.exhaustion.compare_budget_exhausted_hour ?? null)}
            icon={
              <AlertTriangle
                className={`h-4 w-4 ${
                  replay?.exhaustion.policy_budget_exhausted_hour != null
                    ? "text-[#FF929C]"
                    : "text-[#6CD5B1]"
                }`}
                aria-hidden="true"
              />
            }
            tone={replay?.exhaustion.policy_budget_exhausted_hour != null ? "danger" : "success"}
            size="secondary"
          />
        </div>

        {/* Controls Bar: Day, Active Policy, Comparator, Budget Scale, Capacity Scale */}
        <div className="mb-4 grid grid-cols-1 gap-3 rounded-lg border border-[#293B4D] bg-[#111927] p-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="min-w-0">
            <label htmlFor={daySelectId} className="mb-1 block text-xs font-medium text-[#ABC0D2]">
              {copy.daySelectorLabel}
            </label>
            <select
              id={daySelectId}
              data-testid="online-day-select"
              value={dayIndex}
              onChange={(e) => setDayIndex(Number(e.target.value))}
              className="cc-control w-full"
            >
              {(study?.available_days ?? []).map((d) => (
                <option key={d.day_index} value={d.day_index}>
                  {d.recommended_preset ? `★ ` : ""}
                  {d.date} ({d.exception_count} exc)
                </option>
              ))}
              {(!study || study.available_days.length === 0) && (
                <option value={5}>2017-09-11 (Day 5)</option>
              )}
            </select>
          </div>

          <div className="min-w-0">
            <label htmlFor={policySelectId} className="mb-1 block text-xs font-medium text-[#ABC0D2]">
              {copy.activePolicyLabel}
            </label>
            <select
              id={policySelectId}
              data-testid="online-policy-select"
              value={policy}
              onChange={(e) => setPolicy(e.target.value)}
              className="cc-control w-full"
            >
              {POLICY_OPTIONS.map((pid) => (
                <option key={pid} value={pid}>
                  {copy.policyNames[pid] ?? pid}
                </option>
              ))}
            </select>
          </div>

          <div className="min-w-0">
            <label htmlFor={compareSelectId} className="mb-1 block text-xs font-medium text-[#ABC0D2]">
              {copy.comparePolicyLabel}
            </label>
            <select
              id={compareSelectId}
              data-testid="online-compare-select"
              value={comparePolicy}
              onChange={(e) => setComparePolicy(e.target.value)}
              className="cc-control w-full"
            >
              {POLICY_OPTIONS.map((pid) => (
                <option key={pid} value={pid}>
                  {copy.policyNames[pid] ?? pid}
                </option>
              ))}
            </select>
          </div>

          <div className="min-w-0">
            <label htmlFor={budgetSelectId} className="mb-1 block text-xs font-medium text-[#ABC0D2]">
              {copy.budgetScaleLabel}
            </label>
            <select
              id={budgetSelectId}
              data-testid="online-budget-select"
              value={budgetScale}
              onChange={(e) => setBudgetScale(Number(e.target.value))}
              className="cc-control cc-num w-full"
            >
              {BUDGET_SCALES.map((s) => (
                <option key={s} value={s}>
                  {s.toFixed(2)}× (${Math.round(1200 * s)})
                </option>
              ))}
            </select>
          </div>

          <div className="min-w-0">
            <label htmlFor={capacitySelectId} className="mb-1 block text-xs font-medium text-[#ABC0D2]">
              {copy.capacityScaleLabel}
            </label>
            <select
              id={capacitySelectId}
              data-testid="online-capacity-select"
              value={capacityScale}
              onChange={(e) => setCapacityScale(Number(e.target.value))}
              className="cc-control cc-num w-full"
            >
              {CAPACITY_SCALES.map((s) => (
                <option key={s} value={s}>
                  {s.toFixed(2)}×
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Playback Transport & Accessible Range Scrubber */}
        <div className="mb-4 flex flex-col gap-3 rounded-lg border border-[#293B4D] bg-[#070C16] p-3 sm:flex-row sm:items-center">
          <div className="flex flex-wrap items-center gap-1.5 shrink-0">
            <button
              type="button"
              data-testid="online-play-toggle"
              aria-pressed={playing}
              disabled={totalSteps <= 1 || loadingReplay}
              onClick={() => {
                if (stepIdx >= maxStep) setStepIdx(0);
                setPlaying((p) => !p);
              }}
              className="cc-btn-primary"
            >
              {playing ? (
                <>
                  <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{copy.pauseLabel}</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{copy.playLabel}</span>
                </>
              )}
            </button>
            <button
              type="button"
              aria-label={copy.stepPrev}
              disabled={stepIdx <= 0 || loadingReplay}
              onClick={() => {
                setPlaying(false);
                setStepIdx((s) => Math.max(0, s - 1));
              }}
              className="cc-btn-secondary px-2.5"
            >
              <SkipBack className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label={copy.stepNext}
              disabled={stepIdx >= maxStep || loadingReplay}
              onClick={() => {
                setPlaying(false);
                setStepIdx((s) => Math.min(maxStep, s + 1));
              }}
              className="cc-btn-secondary px-2.5"
            >
              <SkipForward className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label={copy.resetLabel}
              disabled={loadingReplay}
              onClick={() => {
                setPlaying(false);
                setStepIdx(0);
              }}
              className="cc-btn-secondary px-2.5"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>

          <div className="min-w-0 flex-1">
            <div className="mb-1 flex items-center justify-between gap-2 text-xs">
              <label htmlFor={sliderId} className="font-medium text-[#ABC0D2]">
                {copy.timelineScrubberLabel}
              </label>
              <span className="cc-num text-[#ECF2F8]">
                {currentStep
                  ? `${currentStep.timestamp} · #${stepIdx + 1}/${totalSteps} (${currentStep.order_id})`
                  : copy.loadingReplay}
              </span>
            </div>
            <input
              id={sliderId}
              data-testid="online-timeline-slider"
              type="range"
              min={0}
              max={maxStep}
              step={1}
              value={Math.min(stepIdx, maxStep)}
              disabled={totalSteps <= 1 || loadingReplay}
              aria-valuetext={
                currentStep
                  ? `Step ${stepIdx + 1} of ${totalSteps}, ${currentStep.timestamp}, order ${currentStep.order_id}`
                  : "No arrivals"
              }
              style={sliderStyle}
              onChange={(e) => {
                setPlaying(false);
                setStepIdx(Number(e.target.value));
              }}
              className="cc-slider"
            />
          </div>
        </div>

        {/* Dual Trajectory Charts */}
        {loadingReplay && !replay ? (
          <PanelSkeleton label={copy.loadingReplay} rows={4} />
        ) : replay ? (
          <ResourceTimeline
            hourlyTimeline={replay.hourly_timeline}
            currentHour={currentStep?.order_hour ?? 0}
            policyBudgetExhaustedHour={replay.exhaustion.policy_budget_exhausted_hour}
            compareBudgetExhaustedHour={replay.exhaustion.compare_budget_exhausted_hour}
            policyLabel={activePolicyLabel}
            compareLabel={comparePolicyLabel}
            copy={copy}
          />
        ) : null}

        {/* Current Order Decision Anatomy + What-If Counterfactual */}
        {replay && currentStep ? (
          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-12">
            {/* Order Decision Anatomy Card */}
            <section
              data-testid="online-order-inspector"
              className="min-w-0 rounded-xl border border-[#293B4D] bg-[#111927] p-4 xl:col-span-7"
            >
              <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold text-[#ECF2F8]">{copy.inspectorTitle}</h3>
                  <p className="text-xs text-[#92A8BC]">{copy.inspectorSubtitle}</p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className={`rounded border px-2 py-0.5 text-xs font-semibold ${priorityStyle(
                      currentStep.priority_tier
                    )}`}
                  >
                    {copy.priorityLabel}: {currentStep.priority_tier}
                  </span>
                  <span className="cc-num rounded border border-[#293B4D] bg-[#0D131F] px-2 py-0.5 text-xs text-[#ABC0D2]">
                    {currentStep.order_id}
                  </span>
                </div>
              </div>

              {/* Metadata Pills */}
              <div className="mb-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-2">
                  <div className="text-[#92A8BC]">{copy.deadlineLabel}</div>
                  <div className="cc-num mt-0.5 font-semibold text-[#ECF2F8]">
                    {currentStep.deadline_eta}
                  </div>
                </div>
                <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-2">
                  <div className="text-[#92A8BC]">{copy.cutoffLabel}</div>
                  <div className="cc-num mt-0.5 font-semibold text-[#ECF2F8]">
                    {String(currentStep.cutoff_hour).padStart(2, "0")}:00 ({currentStep.shipping_mode})
                  </div>
                </div>
                <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-2">
                  <div className="text-[#92A8BC]">{copy.estimatedCostLabel}</div>
                  <div className="cc-num mt-0.5 font-semibold text-[#38BDF8]">
                    {fmtUsd(currentStep.estimated_cost_usd)}
                  </div>
                </div>
                <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-2">
                  <div className="text-[#92A8BC]">{copy.opportunityCostLabel}</div>
                  <div className="cc-num mt-0.5 font-semibold text-[#F3BA69]">
                    {fmtUsd(currentStep.opportunity_cost_usd)} (λ={currentStep.shadow_price_budget.toFixed(2)})
                  </div>
                </div>
              </div>

              {/* Recommended Action & Approval Gate */}
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#38BDF8]/40 bg-[#172235] px-3 py-2.5">
                <div className="min-w-0">
                  <div className="text-xs text-[#92A8BC]">{copy.recommendedActionLabel}</div>
                  <div className="text-sm font-semibold text-[#ECF2F8]">
                    {copy.actionLabels[currentStep.recommended_action] ??
                      currentStep.recommended_action_label}
                  </div>
                </div>
                <ApprovalBadge
                  level={
                    currentStep.approval_required
                      ? currentStep.approval_authority
                      : copy.approvalRequiredNo
                  }
                  zh={zh}
                />
              </div>

              <p className="mb-3 rounded-lg border border-[#293B4D] bg-[#0D131F] px-3 py-2 text-xs leading-5 text-[#ABC0D2]">
                {copy.rationales[currentStep.rationale_code] ?? currentStep.rationale_en}
              </p>

              {/* Candidate Actions Responsive Table */}
              <div
                tabIndex={0}
                role="region"
                aria-labelledby={candidatesCaptionId}
                className="table-wrapper"
              >
                <table className="cc-table">
                  <caption id={candidatesCaptionId} className="sr-only">
                    {copy.candidatesTitle}
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col" className="text-left">{copy.colAction}</th>
                      <th scope="col" className="text-right">{copy.colCost}</th>
                      <th scope="col" className="text-right">{copy.colSla}</th>
                      <th scope="col" className="text-right">{copy.colRisk}</th>
                      <th scope="col" className="text-right">{copy.colStatus}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {currentStep.candidate_actions.map((cand) => (
                      <tr
                        key={cand.option_id}
                        className={cand.selected ? "bg-[#172235]" : undefined}
                      >
                        <th scope="row" className="px-2.5 py-2 text-left text-xs font-medium text-[#ECF2F8]">
                          {copy.actionLabels[cand.action_code] ?? cand.action_label}
                        </th>
                        <td data-label={copy.colCost} className="cc-num px-2.5 py-2 text-right text-xs text-[#ECF2F8]">
                          {fmtUsd(cand.extra_cost_usd)}
                        </td>
                        <td data-label={copy.colSla} className="cc-num px-2.5 py-2 text-right text-xs text-[#ABC0D2]">
                          {fmtUsd(cand.sla_penalty_usd)}
                        </td>
                        <td data-label={copy.colRisk} className="cc-num px-2.5 py-2 text-right text-xs text-[#ABC0D2]">
                          {(cand.residual_delay_risk * 100).toFixed(1)}%
                        </td>
                        <td data-label={copy.colStatus} className="px-2.5 py-2 text-right text-xs">
                          {cand.selected ? (
                            <span className="rounded border border-[#38BDF8] bg-[#0D131F] px-1.5 py-0.5 font-semibold text-[#7DD3FC]">
                              {copy.statusSelected}
                            </span>
                          ) : cand.feasible ? (
                            <span className="text-[#6CD5B1]">{copy.statusFeasible}</span>
                          ) : (
                            <span className="text-[#92A8BC]">{copy.statusBlocked}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {/* What-If Counterfactual Card */}
            <section
              data-testid="online-counterfactual-card"
              className="flex min-w-0 flex-col justify-between gap-3 rounded-xl border border-[#293B4D] bg-[#111927] p-4 xl:col-span-5"
            >
              <div>
                <h3 className="text-sm font-semibold text-[#ECF2F8]">{copy.counterfactualTitle}</h3>
                <p className="mt-0.5 text-xs text-[#92A8BC]">{copy.counterfactualSubtitle}</p>

                {currentStep.counterfactual && (
                  <div className="mt-3 space-y-3">
                    <div
                      className={`rounded-lg border px-3 py-2 text-xs font-medium ${
                        currentStep.counterfactual.action_differs
                          ? "border-[#F3BA69] bg-[#261E14] text-[#F3BA69]"
                          : "border-[#293B4D] bg-[#0D131F] text-[#6CD5B1]"
                      }`}
                    >
                      {currentStep.counterfactual.action_differs
                        ? copy.counterfactualDiffers
                        : copy.counterfactualSame}
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <div className="rounded-lg border border-[#38BDF8]/40 bg-[#0D131F] p-2.5">
                        <div className="text-[11px] font-medium text-[#7DD3FC]">{activePolicyLabel}</div>
                        <div className="mt-1 text-xs font-semibold text-[#ECF2F8]">
                          {copy.actionLabels[currentStep.recommended_action] ??
                            currentStep.recommended_action_label}
                        </div>
                        <div className="cc-num mt-1 text-xs text-[#ABC0D2]">
                          {fmtUsd(currentStep.estimated_cost_usd)} · Rem: {fmtUsd(currentStep.remaining_budget_usd)}
                        </div>
                      </div>
                      <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-2.5">
                        <div className="text-[11px] font-medium text-[#ABC0D2]">{comparePolicyLabel}</div>
                        <div className="mt-1 text-xs font-semibold text-[#ECF2F8]">
                          {copy.actionLabels[currentStep.counterfactual.compare_action] ??
                            currentStep.counterfactual.compare_action_label}
                        </div>
                        <div className="cc-num mt-1 text-xs text-[#ABC0D2]">
                          {fmtUsd(currentStep.counterfactual.compare_estimated_cost_usd)} · Rem:{" "}
                          {fmtUsd(currentStep.counterfactual.compare_remaining_budget_usd)}
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-2.5">
                        <div className="text-[#92A8BC]">{copy.costDeltaLabel}</div>
                        <div
                          className={`cc-num mt-0.5 text-sm font-semibold ${
                            currentStep.counterfactual.cost_delta_usd < -0.01
                              ? "text-[#6CD5B1]"
                              : currentStep.counterfactual.cost_delta_usd > 0.01
                                ? "text-[#FF929C]"
                                : "text-[#ECF2F8]"
                          }`}
                        >
                          {fmtSignedUsd(currentStep.counterfactual.cost_delta_usd)}
                        </div>
                      </div>
                      <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-2.5">
                        <div className="text-[#92A8BC]">{copy.objDeltaLabel}</div>
                        <div
                          className={`cc-num mt-0.5 text-sm font-semibold ${
                            currentStep.counterfactual.obj_delta_usd < -0.01
                              ? "text-[#6CD5B1]"
                              : currentStep.counterfactual.obj_delta_usd > 0.01
                                ? "text-[#F3BA69]"
                                : "text-[#ECF2F8]"
                          }`}
                        >
                          {fmtSignedUsd(currentStep.counterfactual.obj_delta_usd)}
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Full-Day Realized Summary Box */}
              <div className="rounded-lg border border-[#293B4D] bg-[#0D131F] p-3">
                <div className="mb-2 flex items-center justify-between text-xs">
                  <span className="font-semibold text-[#ECF2F8]">{copy.dayTotalsTitle}</span>
                  <span className="cc-num text-[#92A8BC]">
                    {copy.divergentStepsLabel}: {replay.summary.divergent_decision_count}/{replay.summary.exception_count}
                  </span>
                </div>
                <div className="space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[#7DD3FC]">{activePolicyLabel}</span>
                    <span className="cc-num font-semibold text-[#ECF2F8]">
                      {fmtUsd(replay.summary.policy.total_cost_usd)} · {replay.summary.policy.fulfillment_rate_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[#ABC0D2]">{comparePolicyLabel}</span>
                    <span className="cc-num text-[#ABC0D2]">
                      {fmtUsd(replay.summary.compare_policy.total_cost_usd)} ·{" "}
                      {replay.summary.compare_policy.fulfillment_rate_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 border-t border-[#293B4D] pt-1.5">
                    <span className="truncate text-[#6CD5B1]">{copy.accountingOracleRefLabel}</span>
                    <span className="cc-num font-semibold text-[#6CD5B1]">
                      {fmtUsd(
                        (replay.summary.offline_accounting_oracle ?? replay.summary.offline_oracle)
                          .total_cost_usd
                      )}{" "}
                      ·{" "}
                      {(
                        replay.summary.offline_accounting_oracle ?? replay.summary.offline_oracle
                      ).fulfillment_rate_pct.toFixed(1)}
                      %
                    </span>
                  </div>
                  {replay.summary.offline_risk_reference && (
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[#92A8BC]">{copy.riskRefLabel}</span>
                      <span className="cc-num text-[#92A8BC]">
                        {fmtUsd(replay.summary.offline_risk_reference.total_cost_usd)} ·{" "}
                        {replay.summary.offline_risk_reference.fulfillment_rate_pct.toFixed(1)}%
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </section>
          </div>
        ) : replay ? (
          <div className="mt-4 rounded-lg border border-[#293B4D] bg-[#111927] p-4 text-center text-sm text-[#ABC0D2]">
            {copy.noExceptionsDay}
          </div>
        ) : null}
      </Panel>

      {/* 147-Day Strategy Comparison, Solver Gap Disclosure, 3-Way Ablation & 6-Scenario Joint */}
      {study && study.policies.length > 0 && (
        <PolicyComparison
          policies={study.policies}
          regimeSweep={study.regime_sweep}
          solverGapDisclosure={study.solver_gap_disclosure}
          threeWayAblation={study.three_way_attribution_ablation}
          sixScenarioJoint={study.six_scenario_joint_comparison}
          honestNegativeFindings={study.honest_negative_findings}
          activePolicyId={policy}
          onSelectPolicy={(pid) => setPolicy(pid)}
          copy={copy}
        />
      )}
    </div>
  );
}
