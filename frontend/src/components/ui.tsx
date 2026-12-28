import React from "react";
import type { RiskLevel } from "../types";

export function RiskBadge({ level }: { level?: RiskLevel }) {
  const styles: Record<RiskLevel, string> = {
    High: "bg-rose-500/15 text-rose-300 border-rose-500/35",
    Medium: "bg-amber-500/15 text-amber-300 border-amber-500/35",
    Low: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  };
  const val = level ?? "Low";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[val]}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          val === "High"
            ? "bg-rose-400"
            : val === "Medium"
              ? "bg-amber-400"
              : "bg-emerald-400"
        }`}
      />
      {val} Risk
    </span>
  );
}

export function Panel({
  title,
  subtitle,
  right,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  right?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-2xl border border-slate-800/80 bg-slate-900/70 p-5 shadow-lg shadow-black/20 backdrop-blur ${className}`}
    >
      {(title || right) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div>
            {title && (
              <h2 className="text-sm font-semibold tracking-tight text-slate-100">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>
            )}
          </div>
          {right}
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
  tone = "sky",
}: {
  label: string;
  value: string;
  subtext: string;
  icon: React.ReactNode;
  tone?: "sky" | "rose" | "emerald" | "indigo";
}) {
  const iconTone = {
    sky: "bg-sky-500/15 text-sky-300 border-sky-500/25",
    rose: "bg-rose-500/15 text-rose-300 border-rose-500/25",
    emerald: "bg-emerald-500/15 text-emerald-300 border-emerald-500/25",
    indigo: "bg-indigo-500/15 text-indigo-300 border-indigo-500/25",
  }[tone];

  return (
    <div className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-4 shadow-lg shadow-black/20 backdrop-blur">
      <div className="flex items-start justify-between gap-3">
        <span className="text-xs font-medium text-slate-400">{label}</span>
        <div className={`rounded-lg border p-2 ${iconTone}`}>{icon}</div>
      </div>
      <div className="mt-2 font-mono text-2xl font-semibold tracking-tight text-slate-50">
        {value}
      </div>
      <div className="mt-1 text-xs text-slate-400">{subtext}</div>
    </div>
  );
}

export function PanelFallback({
  label,
  minHeightClass = "min-h-[120px]",
}: {
  label: string;
  minHeightClass?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex ${minHeightClass} items-center justify-center rounded-2xl border border-slate-800/80 bg-slate-900/60 p-6 text-xs text-slate-400`}
    >
      {label}
    </div>
  );
}

export function sliderStyle(value: number, min: number, max: number): React.CSSProperties {
  return {
    "--attr-min": min,
    "--attr-max": max,
    "--control-value": value,
  } as React.CSSProperties;
}
