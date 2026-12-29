/**
 * Pure visual constants for Recharts & SVG visualizations.
 * Intentionally imports ZERO runtime dependencies so Vite chunk splitting stays clean.
 */

export const CHART_COLORS = {
  plot: "#070C16",
  grid: "#263547",
  axisLine: "#293B4D",
  tick: "#92A8BC",
  tickInk: "#ABC0D2",
  accent: "#38BDF8",
  accentHover: "#7DD3FC",
  neutralSeries: "#68869D",
  success: "#6CD5B1",
  warning: "#F3BA69",
  danger: "#FF929C",
  mutedPurple: "#9298B8",
} as const;

export const CHART_TOOLTIP_STYLE = {
  contentStyle: {
    backgroundColor: "#172235",
    borderColor: "#68869D",
    borderWidth: 1,
    borderRadius: 8,
    fontSize: 12,
    color: "#ECF2F8",
    boxShadow: "0 8px 24px rgb(0 0 0 / 24%)",
  },
  labelStyle: {
    color: "#ECF2F8",
    fontWeight: 600,
    marginBottom: 4,
  },
  itemStyle: {
    color: "#ABC0D2",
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
