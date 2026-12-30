/**
 * Pure visual constants for Recharts & SVG visualizations.
 * Uses semantic CSS custom properties so charts adapt seamlessly to minimal light & dark themes
 * while importing ZERO runtime dependencies so Vite chunk splitting stays clean.
 */

export const CHART_COLORS = {
  plot: "var(--plot)",
  grid: "var(--grid)",
  axisLine: "var(--control-line)",
  tick: "var(--muted)",
  tickInk: "var(--secondary)",
  accent: "var(--accent)",
  accentHover: "var(--accent-hover)",
  neutralSeries: "var(--control-line)",
  success: "var(--success)",
  warning: "var(--warning)",
  danger: "var(--danger)",
  mutedPurple: "var(--muted-purple)",
} as const;

export const CHART_TOOLTIP_STYLE = {
  contentStyle: {
    backgroundColor: "var(--surface)",
    borderColor: "var(--divider)",
    borderWidth: 1,
    borderRadius: 8,
    fontSize: 12,
    color: "var(--ink)",
    boxShadow: "var(--tooltip-shadow)",
  },
  labelStyle: {
    color: "var(--ink)",
    fontWeight: 600,
    marginBottom: 4,
  },
  itemStyle: {
    color: "var(--secondary)",
  },
} as const;

export const CHART_AXIS_TICK = {
  fill: CHART_COLORS.tick,
  fontSize: 12,
} as const;

export const CHART_AXIS_TICK_COMPACT = {
  fill: CHART_COLORS.tickInk,
  fontSize: 12,
} as const;

/** Crisp architectural blueprint palette for LCL 3D/2D cargo visualization (high legibility on light & dark surfaces). */
export const LCL_CAD_PALETTE = [
  "#3B82F6",
  "#64748B",
  "#0F766E",
  "#4F46E5",
  "#0284C7",
  "#475569",
] as const;

export function getCadCargoColor(itemId: string, fallbackIndex = 0): string {
  let hash = 0;
  for (let i = 0; i < itemId.length; i++) {
    hash = (hash * 31 + itemId.charCodeAt(i)) >>> 0;
  }
  return LCL_CAD_PALETTE[(hash + fallbackIndex) % LCL_CAD_PALETTE.length];
}
