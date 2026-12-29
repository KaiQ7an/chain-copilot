/**
 * Pure visual constants for Recharts & SVG visualizations.
 * Uses semantic CSS custom properties so charts adapt seamlessly to light & dark color schemes
 * while importing ZERO runtime dependencies so Vite chunk splitting stays clean.
 */

export const CHART_COLORS = {
  plot: "var(--plot)",
  grid: "var(--grid)",
  axisLine: "var(--divider)",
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
    backgroundColor: "var(--raised)",
    borderColor: "var(--control-line)",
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

/** Muted architectural CAD palette for LCL 3D/2D cargo visualization (mapped deterministically by SKU). */
export const LCL_CAD_PALETTE = [
  "#659FC4",
  "#68A8A7",
  "#B7A586",
  "#9298B8",
  "#7992A6",
  "#A1B7C5",
] as const;

export function getCadCargoColor(itemId: string, fallbackIndex = 0): string {
  let hash = 0;
  for (let i = 0; i < itemId.length; i++) {
    hash = (hash * 31 + itemId.charCodeAt(i)) >>> 0;
  }
  return LCL_CAD_PALETTE[(hash + fallbackIndex) % LCL_CAD_PALETTE.length];
}
