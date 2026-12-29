import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { OnlineHourlyPoint } from "../types";
import { CHART_AXIS_TICK, CHART_COLORS, CHART_TOOLTIP_STYLE } from "./chartTheme";
import type { OnlineDecisionCopy } from "./onlineDecisionI18n";

interface ResourceTimelineProps {
  hourlyTimeline: OnlineHourlyPoint[];
  currentHour: number;
  policyBudgetExhaustedHour: number | null;
  compareBudgetExhaustedHour: number | null;
  policyLabel: string;
  compareLabel: string;
  copy: OnlineDecisionCopy;
}

export function ResourceTimeline({
  hourlyTimeline,
  currentHour,
  policyBudgetExhaustedHour,
  compareBudgetExhaustedHour,
  policyLabel,
  compareLabel,
  copy,
}: ResourceTimelineProps) {
  const currentLabel = `${String(Math.max(0, Math.min(23, currentHour))).padStart(2, "0")}:00`;
  const policyExLabel =
    policyBudgetExhaustedHour != null
      ? `${String(policyBudgetExhaustedHour).padStart(2, "0")}:00`
      : null;
  const compareExLabel =
    compareBudgetExhaustedHour != null
      ? `${String(compareBudgetExhaustedHour).padStart(2, "0")}:00`
      : null;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2" data-testid="online-resource-timeline">
      {/* Chart 1: Actual vs Historical Causal Forecast Demand */}
      <figure className="min-w-0 rounded-xl border border-[#293B4D] bg-[#070C16] p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#ECF2F8]">{copy.demandChartTitle}</h3>
          <span className="cc-num rounded border border-[#293B4D] bg-[#111927] px-2 py-0.5 text-xs text-[#ABC0D2]">
            {currentLabel}
          </span>
        </div>
        <div className="h-[240px] w-full min-w-0">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={hourlyTimeline} margin={{ top: 10, right: 12, left: -8, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
              <XAxis
                dataKey="label"
                tick={CHART_AXIS_TICK}
                stroke={CHART_COLORS.axisLine}
                interval={3}
              />
              <YAxis tick={CHART_AXIS_TICK} stroke={CHART_COLORS.axisLine} allowDecimals={false} />
              <Tooltip {...CHART_TOOLTIP_STYLE} />
              <Legend wrapperStyle={{ fontSize: 12, color: "#ABC0D2" }} />
              <Area
                type="monotone"
                dataKey="actual_cumulative_demand"
                name={copy.actualDemandSeries}
                stroke={CHART_COLORS.accent}
                fill={CHART_COLORS.accent}
                fillOpacity={0.16}
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="forecast_cumulative_demand"
                name={copy.forecastDemandSeries}
                stroke={CHART_COLORS.neutralSeries}
                strokeDasharray="5 4"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
              <ReferenceLine
                x={currentLabel}
                stroke={CHART_COLORS.accentHover}
                strokeWidth={1.5}
                strokeDasharray="3 2"
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <figcaption className="mt-2 text-xs text-[#92A8BC]">{copy.demandChartCaption}</figcaption>
      </figure>

      {/* Chart 2: Remaining Budget & Capacity Trajectory with Exhaustion Markers */}
      <figure className="min-w-0 rounded-xl border border-[#293B4D] bg-[#070C16] p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#ECF2F8]">{copy.resourceChartTitle}</h3>
          <div className="flex flex-wrap items-center gap-1.5">
            {policyExLabel && (
              <span className="cc-num rounded border border-[#FF929C] bg-[#2B1720] px-2 py-0.5 text-xs font-medium text-[#FF929C]">
                {copy.exhaustionMarkerLabel}: {policyExLabel}
              </span>
            )}
            {compareExLabel && (
              <span className="cc-num rounded border border-[#F3BA69] bg-[#261E14] px-2 py-0.5 text-xs font-medium text-[#F3BA69]">
                {compareLabel.split(" ")[0]}: {compareExLabel}
              </span>
            )}
          </div>
        </div>
        <div className="h-[240px] w-full min-w-0">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={hourlyTimeline} margin={{ top: 10, right: 12, left: -4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
              <XAxis
                dataKey="label"
                tick={CHART_AXIS_TICK}
                stroke={CHART_COLORS.axisLine}
                interval={3}
              />
              <YAxis
                yAxisId="budget"
                tick={CHART_AXIS_TICK}
                stroke={CHART_COLORS.axisLine}
                tickFormatter={(v: number) => `$${v}`}
              />
              <YAxis
                yAxisId="slots"
                orientation="right"
                tick={CHART_AXIS_TICK}
                stroke={CHART_COLORS.axisLine}
                allowDecimals={false}
              />
              <Tooltip {...CHART_TOOLTIP_STYLE} />
              <Legend wrapperStyle={{ fontSize: 12, color: "#ABC0D2" }} />
              <Area
                yAxisId="budget"
                type="stepAfter"
                dataKey="remaining_budget_usd"
                name={`${policyLabel} ($)`}
                stroke={CHART_COLORS.accent}
                fill={CHART_COLORS.accent}
                fillOpacity={0.14}
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Line
                yAxisId="budget"
                type="stepAfter"
                dataKey="compare_remaining_budget_usd"
                name={`${compareLabel} ($)`}
                stroke={CHART_COLORS.mutedPurple}
                strokeDasharray="5 4"
                strokeWidth={1.8}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="slots"
                type="stepAfter"
                dataKey="remaining_capacity_slots"
                name={copy.capacitySlotsSeries}
                stroke={CHART_COLORS.success}
                strokeWidth={1.8}
                dot={false}
                isAnimationActive={false}
              />
              <ReferenceLine
                yAxisId="budget"
                x={currentLabel}
                stroke={CHART_COLORS.accentHover}
                strokeWidth={1.5}
                strokeDasharray="3 2"
              />
              {policyExLabel && (
                <ReferenceLine
                  yAxisId="budget"
                  x={policyExLabel}
                  stroke={CHART_COLORS.danger}
                  strokeWidth={2}
                />
              )}
              {compareExLabel && compareExLabel !== policyExLabel && (
                <ReferenceLine
                  yAxisId="budget"
                  x={compareExLabel}
                  stroke={CHART_COLORS.warning}
                  strokeDasharray="4 3"
                  strokeWidth={1.5}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <figcaption className="mt-2 text-xs text-[#92A8BC]">{copy.resourceChartCaption}</figcaption>
      </figure>
    </div>
  );
}
