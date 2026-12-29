import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  FileText,
  Info,
  ListChecks,
  Package,
  ShieldAlert,
  ShieldOff,
  SlidersHorizontal,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import type { LangCode } from "../i18n";
import type { StructuredCopilotAnswer } from "../types";
import { getStructuredCardCopy } from "./copilotStructuredI18n";
import { RiskBadge } from "./ui";

interface Props {
  structured: StructuredCopilotAnswer;
  rawMarkdown: string;
  lang: LangCode;
  abstained?: boolean;
  abstentionType?: string | null;
  safetyFlags?: string[];
  retrievalMode?: string;
}

export function CopilotStructuredCard({
  structured,
  rawMarkdown,
  lang,
  abstained = false,
  abstentionType = null,
  safetyFlags = [],
  retrievalMode,
}: Props) {
  const copy = getStructuredCardCopy(lang);
  const needsApproval = Boolean(structured.supervisor_approval_required);
  const isComplianceRefusal =
    abstentionType === "unauthorized_or_false_premise" ||
    safetyFlags.includes("dg_compliance_boundary") ||
    safetyFlags.includes("unauthorized_action");
  const isInsufficient = abstentionType === "insufficient_info";
  const orderCtx = structured.order_context;
  const uniqueConditions = Array.from(
    new Map(
      structured.applicability_conditions.map((cond) => {
        const key = cond.replace(/\[SOP-\d+\s+§[\d.]+\]/g, "").trim();
        return [key || cond, cond];
      })
    ).values()
  );

  const approvalTone = needsApproval
    ? isComplianceRefusal
      ? {
          box: "border-danger bg-danger-bg",
          badge: "border-danger bg-danger-bg-deep text-danger",
          title: "text-danger",
          body: "text-ink",
          icon: <ShieldAlert className="h-4 w-4 shrink-0 text-danger" aria-hidden="true" />,
          heading: copy.approvalComplianceTitle,
        }
      : {
          box: "border-warning bg-warning-bg",
          badge: "border-warning bg-warning-bg-deep text-warning",
          title: "text-warning",
          body: "text-ink",
          icon: <AlertTriangle className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />,
          heading: copy.approvalRequiredTitle,
        }
    : {
        box: "border-divider bg-surface",
        badge: "border-divider bg-field text-success",
        title: "text-secondary",
        body: "text-muted",
        icon: <CheckCircle2 className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />,
        heading: copy.approvalNotRequiredTitle,
      };

  return (
    <section
      data-testid="copilot-structured-card"
      aria-label={copy.cardEyebrow}
      className="min-w-0 space-y-3"
    >
      {/* Header Eyebrow + Retrieval Tag */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-medium uppercase tracking-wider text-muted">
        <span>{copy.cardEyebrow}</span>
        {retrievalMode && (
          <span className="cc-num rounded border border-divider bg-surface px-2 py-0.5 font-mono text-xs normal-case text-secondary">
            {copy.retrievalModeLabel}: {retrievalMode}
          </span>
        )}
      </div>

      {/* Element 7 (Pinned Top): Supervisor Approval Status Banner */}
      <div
        data-testid="copilot-approval-banner"
        data-approval-required={needsApproval ? "true" : "false"}
        role={needsApproval ? "alert" : "status"}
        className={`rounded-lg border px-3 py-2.5 ${approvalTone.box}`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            {approvalTone.icon}
            <span className={`text-xs font-semibold ${approvalTone.title}`}>
              {approvalTone.heading}
            </span>
          </div>
          <span
            data-testid="copilot-approval-badge"
            className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-semibold tracking-wide ${approvalTone.badge}`}
          >
            {needsApproval ? copy.approvalBadgeRequired : copy.approvalBadgeStandard}
          </span>
        </div>
        <p className={`mt-1.5 text-xs leading-5 break-words ${approvalTone.body}`}>
          {structured.approval_reason}
        </p>
        {safetyFlags.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {safetyFlags.map((flag) => (
              <span
                key={flag}
                className="rounded border border-danger/70 bg-danger-bg-deep px-1.5 py-0.5 font-mono text-[11px] text-danger"
              >
                {flag}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Explicit Abstention / Refusal Disclosure Strip */}
      {abstained && (
        <div
          data-testid="copilot-refusal-banner"
          data-abstention-type={abstentionType ?? "out_of_scope"}
          className={`rounded-lg border px-3 py-2 text-xs ${
            isComplianceRefusal
              ? "border-danger/70 bg-danger-bg-soft text-ink"
              : isInsufficient
                ? "border-accent bg-accent-bg text-ink"
                : "border-divider bg-surface text-secondary"
          }`}
        >
          <div className="flex items-center gap-2 font-semibold">
            {isComplianceRefusal ? (
              <ShieldOff className="h-3.5 w-3.5 shrink-0 text-danger" aria-hidden="true" />
            ) : (
              <Info className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden="true" />
            )}
            <span>
              {isComplianceRefusal
                ? copy.refusalUnauthorizedTitle
                : isInsufficient
                  ? copy.refusalInsufficientTitle
                  : copy.refusalOutOfScopeTitle}
            </span>
          </div>
          <p className="mt-1 text-xs leading-5 text-secondary break-words">
            {copy.refusalNoFabricationNote}
          </p>
        </div>
      )}

      {/* Elements 1 & 2: Current Question + Order Context Compact Strip */}
      <div className="grid min-w-0 grid-cols-1 gap-2.5 sm:grid-cols-2">
        <div
          data-testid="copilot-current-question"
          className="min-w-0 rounded-lg border border-divider bg-surface p-2.5"
        >
          <div className="text-[11px] font-semibold uppercase tracking-wide text-muted">
            {copy.sectionQuestion}
          </div>
          <p className="mt-1 text-xs leading-5 text-ink break-words">
            {structured.current_question}
          </p>
        </div>

        <div
          data-testid="copilot-order-context"
          className="min-w-0 rounded-lg border border-divider bg-surface p-2.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-1.5">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
              <Package className="h-3 w-3 text-accent" aria-hidden="true" />
              {copy.sectionOrderContext}
            </span>
            <span className="rounded border border-divider bg-field px-1.5 py-0.5 font-mono text-[11px] text-secondary">
              {orderCtx.status === "linked"
                ? copy.orderLinkedBadge
                : orderCtx.status === "not_found"
                  ? copy.orderNotFoundBadge
                  : copy.orderNoneBadge}
            </span>
          </div>

          {orderCtx.status === "linked" && orderCtx.order_id ? (
            <div className="cc-num mt-1.5 space-y-1 text-xs text-ink">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono font-semibold text-accent">
                  {orderCtx.order_id}
                </span>
                {orderCtx.risk_level && (
                  <RiskBadge level={orderCtx.risk_level} labels={copy.riskLabels} />
                )}
                {typeof orderCtx.calibrated_late_prob === "number" && (
                  <span className="font-mono text-secondary">
                    {(orderCtx.calibrated_late_prob * 100).toFixed(1)}%
                  </span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-secondary">
                {orderCtx.region && <span>{orderCtx.region}</span>}
                {orderCtx.shipping_mode && <span>· {orderCtx.shipping_mode}</span>}
                {typeof orderCtx.sales_usd === "number" && (
                  <span className="font-mono">
                    · ${orderCtx.sales_usd.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                  </span>
                )}
              </div>
            </div>
          ) : (
            <p className="mt-1 text-xs leading-5 text-secondary break-words">
              {orderCtx.summary}
            </p>
          )}
        </div>
      </div>

      {/* Element 3: Referenced SOPs (ID, Title, Version, Scope — Zero Fabricated Citations) */}
      <div
        data-testid="copilot-referenced-sops"
        className="min-w-0 rounded-lg border border-divider bg-surface p-2.5"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
            <BookOpen className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
            {copy.sectionReferencedSops}
          </span>
          <span className="cc-num font-mono text-[11px] text-muted">
            {structured.referenced_sops.length}
          </span>
        </div>

        {structured.referenced_sops.length > 0 ? (
          <ul className="mt-2 space-y-2">
            {structured.referenced_sops.map((ref) => (
              <li
                key={ref.chunk_id}
                className="min-w-0 rounded-md border border-divider bg-field p-2 text-xs"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-[11px] font-semibold text-accent">
                    {ref.citation}
                  </span>
                  <span className="cc-num rounded border border-divider bg-surface px-1.5 py-0.5 font-mono text-[11px] text-secondary">
                    {copy.sopVersionPrefix}
                    {ref.version}
                  </span>
                  <span className="min-w-0 font-medium text-ink break-words">
                    {ref.title}
                  </span>
                </div>
                <div className="mt-1 text-[11px] leading-4 text-muted break-words">
                  <span className="font-medium text-secondary">{copy.sopScopeLabel}: </span>
                  {ref.scope}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1.5 text-xs leading-5 text-muted">
            {abstained ? copy.noReferencedSopsRefusal : copy.noReferencedSops}
          </p>
        )}
      </div>

      {/* Element 4: Actionable Options */}
      <div
        data-testid="copilot-actionable-options"
        className="min-w-0 rounded-lg border border-divider bg-surface p-2.5"
      >
        <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
          <ListChecks className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
          {copy.sectionActionableOptions}
        </div>
        <ol className="mt-2 space-y-1.5">
          {structured.actionable_options.map((opt, idx) => (
            <li key={idx} className="flex min-w-0 items-start gap-2 text-xs leading-5 text-ink">
              <span className="cc-num mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border border-divider bg-raised font-mono text-[10px] font-semibold text-accent">
                {idx + 1}
              </span>
              <span className="min-w-0 break-words">{opt}</span>
            </li>
          ))}
        </ol>
      </div>

      {/* Elements 5 & 6: Applicability Conditions + Risks & Assumptions */}
      <div className="grid min-w-0 grid-cols-1 gap-2.5 sm:grid-cols-2">
        <div
          data-testid="copilot-applicability-conditions"
          className="min-w-0 rounded-lg border border-divider bg-surface p-2.5"
        >
          <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
            <SlidersHorizontal className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
            {copy.sectionApplicability}
          </div>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-5 text-secondary">
            {uniqueConditions.map((cond, idx) => (
              <li key={idx} className="break-words">
                {cond}
              </li>
            ))}
          </ul>
        </div>

        <div
          data-testid="copilot-risks-assumptions"
          className="min-w-0 rounded-lg border border-divider bg-surface p-2.5"
        >
          <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
            <AlertCircle className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
            {copy.sectionRisks}
          </div>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-5 text-secondary">
            {structured.risks_and_assumptions.map((risk, idx) => (
              <li key={idx} className="break-words">
                {risk}
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* Collapsible Raw Synthesis Markdown (preserves full detail without visual clutter) */}
      <details
        data-testid="copilot-raw-markdown"
        className="cc-details rounded-lg border border-divider bg-surface px-3 py-2 text-xs"
      >
        <summary className="font-medium text-secondary hover:text-ink">
          <FileText className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
          <span>{copy.rawMarkdownToggle}</span>
        </summary>
        <div className="cc-prose mt-2.5 border-t border-divider pt-2.5">
          <ReactMarkdown>{rawMarkdown}</ReactMarkdown>
        </div>
      </details>
    </section>
  );
}
