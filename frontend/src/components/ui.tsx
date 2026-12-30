import React, { useRef } from "react";
import { Lock, ShieldCheck, UserCheck } from "lucide-react";
import { useI18n } from "../i18n";
import type { RiskLevel } from "../types";

export function RiskBadge({
  level,
  labels,
}: {
  level?: RiskLevel;
  labels?: { High?: string; Medium?: string; Low?: string };
}) {
  const val = level ?? "Low";
  const dot: Record<RiskLevel, string> = {
    High: "bg-danger",
    Medium: "bg-warning",
    Low: "bg-success",
  };
  const textTone: Record<RiskLevel, string> = {
    High: "text-ink",
    Medium: "text-ink",
    Low: "text-secondary",
  };
  const text = labels?.[val] ?? val;

  return (
    <span
      className={`inline-flex items-center gap-2 text-xs font-medium whitespace-nowrap ${textTone[val]}`}
    >
      <span className={`cc-dot ${dot[val]}`} aria-hidden="true" />
      {text}
    </span>
  );
}

export function ApprovalBadge({
  level,
  zh = false,
}: {
  level: string;
  zh?: boolean;
}) {
  const { lang, tx } = useI18n();
  const localized = tx(level, level);
  const isTW = lang === "zh-TW";
  const normalized = level.toLowerCase();
  const isManager =
    normalized.includes("manager") ||
    normalized.includes("director") ||
    normalized.includes("manual") ||
    normalized.includes("consent");
  const isSupervisor = normalized.includes("supervisor");

  if (isManager) {
    return (
      <span className="inline-flex items-center gap-2 rounded-lg border border-warning/40 bg-warning-bg px-2 py-0.5 text-xs font-medium text-warning whitespace-nowrap">
        <Lock className="h-3 w-3 shrink-0" aria-hidden="true" />
        {zh && normalized === "operations manager"
          ? isTW
            ? "營運經理審批"
            : "运营经理审批"
          : localized}
      </span>
    );
  }
  if (isSupervisor) {
    return (
      <span className="inline-flex items-center gap-2 rounded-lg border border-divider bg-field px-2 py-0.5 text-xs font-medium text-ink whitespace-nowrap">
        <UserCheck className="h-3 w-3 shrink-0 text-warning" aria-hidden="true" />
        {zh && normalized === "supervisor"
          ? isTW
            ? "值班主管審批"
            : "值班主管审批"
          : localized}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-2 rounded-lg border border-divider bg-field px-2 py-0.5 text-xs font-medium text-secondary whitespace-nowrap">
      <ShieldCheck className="h-3 w-3 shrink-0 text-success" aria-hidden="true" />
      {zh && normalized === "auto"
        ? isTW
          ? "規則內自動建議"
          : "规则内自动建议"
        : localized}
    </span>
  );
}

export function Panel({
  title,
  subtitle,
  right,
  wrapActions = false,
  children,
  className = "",
  testId,
}: {
  title?: string;
  subtitle?: string;
  right?: React.ReactNode;
  wrapActions?: boolean;
  children: React.ReactNode;
  className?: string;
  testId?: string;
}) {
  return (
    <section
      data-testid={testId}
      className={`cc-card p-4 ${className}`}
    >
      {(title || subtitle || right) && (
        <div
          className={`mb-4 flex flex-wrap items-start justify-between gap-4 ${
            wrapActions ? "" : "md:flex-nowrap"
          }`}
        >
          <div className={wrapActions ? "min-w-0 flex-[1_1_12rem]" : "min-w-0 flex-1 max-sm:basis-full"}>
            {title && (
              <h2 className="text-[14px] font-semibold leading-5 tracking-tight text-ink">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-1 text-[12px] leading-4 text-muted">{subtitle}</p>
            )}
          </div>
          {right && (
            <div
              className={`flex flex-wrap items-center gap-2 ${
                wrapActions ? "min-w-0 w-full" : "min-w-0 max-w-full md:max-w-[65%]"
              }`}
            >
              {right}
            </div>
          )}
        </div>
      )}
      {children}
    </section>
  );
}

export function KpiCard({
  label,
  value,
  subtext,
  icon,
  tone = "neutral",
  size = "primary",
  progressPct,
  progressTone = "accent",
  badge,
  className = "",
}: {
  label: string;
  value: string;
  subtext: string;
  icon?: React.ReactNode;
  tone?: "neutral" | "accent" | "danger" | "warning" | "success";
  size?: "primary" | "secondary";
  progressPct?: number;
  progressTone?: "accent" | "success" | "warning" | "danger";
  badge?: React.ReactNode;
  className?: string;
}) {
  const valueTone = {
    neutral: "text-ink",
    accent: "text-accent",
    danger: "text-danger",
    warning: "text-warning",
    success: "text-success",
  }[tone];

  const barTone = {
    accent: "bg-accent",
    success: "bg-success",
    warning: "bg-warning",
    danger: "bg-danger",
  }[progressTone];

  return (
    <div className={`cc-card flex min-w-0 flex-col p-4 ${className}`}>
      <div className="flex min-h-8 items-start justify-between gap-2">
        <span className="text-[12px] font-medium uppercase tracking-[0.04em] leading-4 text-muted">
          {label}
        </span>
        {badge ?? (icon && <span className="text-muted">{icon}</span>)}
      </div>
      <div
        className={`cc-num mt-2 font-semibold tracking-tight ${
          size === "primary" ? "text-[20px] leading-7" : "text-[20px] leading-7"
        } ${valueTone}`}
      >
        {value}
      </div>
      <div className="cc-num mt-2 flex-1 text-[12px] leading-4 text-muted">{subtext}</div>
      {progressPct == null ? <div aria-hidden="true" className="mt-2 h-2" /> : (
        <div className="cc-bar mt-2">
          <div
            className={`h-full rounded-lg ${barTone}`}
            style={{ width: `${Math.min(100, Math.max(0, progressPct))}%` }}
          />
        </div>
      )}
    </div>
  );
}

export interface SegmentedTabItem<T extends string> {
  id: T;
  domId: string;
  panelId: string;
  testId?: string;
  label: string;
  icon?: React.ReactNode;
}

export function SegmentedTabs<T extends string>({
  ariaLabel,
  items,
  activeId,
  onChange,
  fitOnMobile = false,
}: {
  ariaLabel: string;
  items: SegmentedTabItem<T>[];
  activeId: T;
  onChange: (id: T) => void;
  fitOnMobile?: boolean;
}) {
  const btnRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const handleKeyDown = (e: React.KeyboardEvent, idx: number) => {
    let nextIdx: number | null = null;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % items.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + items.length) % items.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = items.length - 1;

    if (nextIdx !== null) {
      e.preventDefault();
      onChange(items[nextIdx].id);
      btnRefs.current[nextIdx]?.focus();
    }
  };

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`flex flex-nowrap gap-1 border-b border-divider ${
        fitOnMobile ? "max-sm:w-full" : "overflow-x-auto"
      }`}
    >
      {items.map((item, idx) => {
        const selected = item.id === activeId;
        return (
          <button
            key={item.id}
            ref={(el) => {
              btnRefs.current[idx] = el;
            }}
            id={item.domId}
            type="button"
            role="tab"
            tabIndex={selected ? 0 : -1}
            aria-selected={selected}
            aria-controls={item.panelId}
            data-testid={item.testId}
            onKeyDown={(e) => handleKeyDown(e, idx)}
            onClick={() => onChange(item.id)}
            className={`relative inline-flex min-h-[2.5rem] items-center gap-2 py-2 text-[14px] transition-colors ${
              fitOnMobile
                ? "min-w-0 flex-1 justify-center px-1.5 text-balance sm:flex-none sm:px-4"
                : "shrink-0 px-4"
            } ${
              selected
                ? "font-semibold text-ink after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 after:bg-accent"
                : "font-normal text-muted hover:text-ink"
            }`}
          >
            {item.icon && (
              <span className={selected ? "text-accent" : "text-muted"}>{item.icon}</span>
            )}
            <span>{item.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function ProvenanceStrip({
  label,
  summary,
  right,
  detailsTitle,
  details,
  tone = "neutral",
  testId,
}: {
  label: string;
  summary: string;
  right?: React.ReactNode;
  detailsTitle?: string;
  details?: React.ReactNode;
  tone?: "neutral" | "warning";
  testId?: string;
}) {
  const borderCls = tone === "warning" ? "border-warning/40" : "border-divider";
  const badgeCls =
    tone === "warning"
      ? "border-warning/40 bg-warning-bg text-warning"
      : "border-divider bg-field text-ink";

  return (
    <div
      data-testid={testId}
      className={`rounded-lg border ${borderCls} bg-surface px-4 py-3 text-xs text-secondary shadow-[var(--card-shadow)]`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center rounded-lg border px-2 py-0.5 font-medium ${badgeCls}`}>
            {label}
          </span>
          <span className="leading-5 text-secondary">{summary}</span>
        </div>
        {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
      </div>
      {details && detailsTitle && (
        <details className="cc-details mt-2 border-t border-divider pt-2 text-xs text-muted">
          <summary className="font-medium text-secondary hover:text-ink">
            {detailsTitle}
          </summary>
          <div className="mt-2 space-y-1 break-words leading-5">{details}</div>
        </details>
      )}
    </div>
  );
}

export function FieldControl({
  id,
  label,
  hint,
  children,
  className = "",
}: {
  id: string;
  label: string;
  hint?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-[12px] font-medium text-secondary">
          {label}
        </label>
        {hint && <span className="cc-num text-[12px] text-muted">{hint}</span>}
      </div>
      {children}
    </div>
  );
}

export function PanelSkeleton({
  label,
  minHeightClass = "min-h-[280px]",
  rows = 4,
}: {
  label: string;
  minHeightClass?: string;
  rows?: number;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`cc-card flex flex-col justify-between p-4 ${minHeightClass}`}
    >
      <div className="space-y-3">
        <div className="h-4 w-48 rounded-lg bg-raised" />
        <div className="h-3 w-80 max-w-full rounded-lg bg-field" />
        <div className="mt-4 space-y-2.5 pt-2">
          {Array.from({ length: rows }).map((_, i) => (
            <div key={i} className="h-8 w-full rounded-lg bg-field" />
          ))}
        </div>
      </div>
      <div className="pt-4 text-[12px] text-muted">{label}</div>
    </div>
  );
}

export function PanelFallback({
  label,
  minHeightClass = "min-h-[160px]",
}: {
  label: string;
  minHeightClass?: string;
}) {
  return <PanelSkeleton label={label} minHeightClass={minHeightClass} rows={3} />;
}

export function sliderStyle(value: number, min: number, max: number): React.CSSProperties {
  return {
    "--attr-min": min,
    "--attr-max": max,
    "--control-value": value,
  } as React.CSSProperties;
}
