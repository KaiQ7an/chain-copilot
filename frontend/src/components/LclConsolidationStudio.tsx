import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Box,
  CheckCircle2,
  Compass,
  DollarSign,
  Eye,
  Layers,
  Package,
  Plus,
  RefreshCw,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { ApiClientError, sanitizeCaughtError } from "../api";
import { useI18n } from "../i18n";
import { LCL_CAD_PALETTE, getCadCargoColor } from "./chartTheme";
import { KpiCard, Panel, SegmentedTabs } from "./ui";

export type LclContainerType = "20GP" | "40GP" | "40HQ";
export type LclLoadingStrategy = "space" | "safety" | "efficiency";
export type LclPackageType = "PLT" | "CTN" | "W/C" | "PKG";
export type LclStackability = "stackable" | "non-stackable" | "floor-no-load" | "top-only";

export interface LclContainerSpec {
  container_type: LclContainerType;
  name: string;
  inner_length_cm: number;
  inner_width_cm: number;
  inner_height_cm: number;
  door_width_cm: number;
  door_height_cm: number;
  max_payload_kg: number;
  tare_weight_kg: number;
  nominal_cbm: number;
  inner_volume_cbm: number;
}

export interface LclCargoItem {
  item_id: string;
  name: string;
  length_cm: number;
  width_cm: number;
  height_cm: number;
  quantity: number;
  unit_weight_kg: number;
  package_type: LclPackageType;
  stackable: boolean;
  stackability?: LclStackability | null;
  max_stack_layers: number;
  max_load_above_kg?: number | null;
  fragile: boolean;
  allow_rotation: boolean;
  keep_upright: boolean;
  priority: number;
  destination_port: string;
  color?: string | null;
}

export interface LclPreset {
  preset_id: string;
  title: string;
  description: string;
  data_source: string;
  origin_port: string;
  destination_port: string;
  recommended_container_type: LclContainerType;
  recommended_strategy: LclLoadingStrategy;
  total_units: number;
  total_volume_cbm: number;
  total_weight_kg: number;
  items: LclCargoItem[];
}

export interface LclPresetsResponse {
  data_source: string;
  containers: Record<LclContainerType, LclContainerSpec>;
  default_tariff: {
    rate_basis: string;
    disclaimer: string;
    lcl_rate_per_wm_usd: number;
    lcl_fixed_fee_usd: number;
    lcl_var_cfs_per_wm_usd: number;
    fcl_20gp_usd: number;
    fcl_40gp_usd: number;
    fcl_40hq_usd: number;
  };
  presets: LclPreset[];
}

export interface LclPlacedBox {
  box_id: string;
  item_id: string;
  name: string;
  piece_index: number;
  item_quantity: number;
  package_type: LclPackageType;
  destination_port: string;
  priority: number;
  color: string;
  x: number;
  y: number;
  z: number;
  l: number;
  w: number;
  h: number;
  orig_l: number;
  orig_w: number;
  orig_h: number;
  weight_kg: number;
  volume_cbm: number;
  rotated: boolean;
  stack_layer: number;
  stackability: LclStackability;
  fragile: boolean;
  supported_by: string[];
  step_number: number;
}

export interface LclUnplacedItem {
  item_id: string;
  name: string;
  package_type: LclPackageType;
  quantity: number;
  unit_dims_cm: string;
  total_weight_kg: number;
  total_volume_cbm: number;
  reason_code: string;
  reason: string;
}

export interface LclLoadingStep {
  step_number: number;
  item_id: string;
  name: string;
  package_type: LclPackageType;
  color: string;
  count: number;
  layer: "floor" | "stacked";
  zone_x: "front" | "middle" | "door";
  depends_on_steps: number[];
  total_weight_kg: number;
  total_volume_cbm: number;
  bbox_cm: {
    x1: number;
    y1: number;
    z1: number;
    x2: number;
    y2: number;
    z2: number;
  };
}

export interface LclDunnageRecommendation {
  zone: string;
  dimensions_cm: { l: number; w: number; h: number };
  recommended_material: string;
  ctu_guidance: string;
}

export interface LclPlanResponse {
  data_source: string;
  strategy: LclLoadingStrategy;
  container: LclContainerSpec;
  parameters: {
    clearance_cm: number;
    effective_max_payload_kg: number;
    min_support_ratio: number;
  };
  summary: {
    requested_units: number;
    placed_units: number;
    unplaced_units: number;
    requested_volume_cbm: number;
    placed_volume_cbm: number;
    container_volume_cbm: number;
    volume_utilization_pct: number;
    requested_weight_kg: number;
    placed_weight_kg: number;
    effective_max_payload_kg: number;
    weight_utilization_pct: number;
    used_length_cm: number;
    remaining_length_cm: number;
    is_overweight_request: boolean;
    has_unplaced: boolean;
    support_violation_count: number;
  };
  weight_balance: {
    cog_x_cm: number;
    cog_y_cm: number;
    cog_z_cm: number;
    cog_x_offset_pct: number;
    cog_y_offset_pct: number;
    cog_x_dev_pct: number;
    cog_y_dev_pct: number;
    front_half_weight_kg: number;
    rear_half_weight_kg: number;
    left_half_weight_kg: number;
    right_half_weight_kg: number;
    front_share_pct: number;
    left_share_pct: number;
    is_longitudinal_balanced: boolean;
    is_lateral_balanced: boolean;
    is_balanced: boolean;
    safety_score: number;
    warnings: string[];
  };
  placements: LclPlacedBox[];
  unplaced_items: LclUnplacedItem[];
  loading_steps: LclLoadingStep[];
  dunnage_recommendations: LclDunnageRecommendation[];
}

export interface LclFclOption {
  container_type: LclContainerType;
  name: string;
  fits_single_container: boolean;
  feasible_for_cargo_dimensions: boolean;
  containers_needed: number | null;
  placed_units_single: number;
  requested_units: number;
  unplaced_units_single: number;
  volume_utilization_pct: number;
  weight_utilization_pct: number;
  is_balanced: boolean;
  unit_rate_usd: number;
  estimated_total_usd: number | null;
  cost_per_cbm_usd: number | null;
  savings_vs_lcl_usd: number | null;
  breakeven_wm_threshold: number;
  unplaced_reasons: string[];
}

export interface LclCompareFclResponse {
  rate_basis: string;
  disclaimer: string;
  shipment_totals: {
    total_units: number;
    total_volume_cbm: number;
    total_weight_kg: number;
    chargeable_wm: number;
    chargeable_basis: "volume_cbm" | "weight_ton";
  };
  lcl_estimate: {
    chargeable_wm: number;
    ocean_freight_usd: number;
    cfs_and_docs_usd: number;
    estimated_total_usd: number;
    cost_per_cbm_usd: number;
  };
  breakeven_wm_thresholds: Record<LclContainerType, number>;
  fcl_options: LclFclOption[];
  recommendation: {
    mode: string;
    estimated_total_usd: number;
    savings_vs_lcl_usd: number;
    rationale: string;
  };
}

export interface LclConsolidationStudioProps {
  apiBaseUrl?: string;
}

type ViewTab = "iso" | "slices" | "split";
type LayerFilter = "all" | "floor" | "stacked";

const DEFAULT_ITEM_COLORS = [
  "#3B82F6",
  "#64748B",
  "#0F766E",
  "#4F46E5",
  "#0284C7",
  "#475569",
];

function shadeHex(hex: string, factor: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return hex;
  const num = Number.parseInt(clean, 16);
  const r = Math.min(255, Math.max(0, Math.round(((num >> 16) & 255) * factor)));
  const g = Math.min(255, Math.max(0, Math.round(((num >> 8) & 255) * factor)));
  const b = Math.min(255, Math.max(0, Math.round((num & 255) * factor)));
  return `rgb(${r}, ${g}, ${b})`;
}

function formatMoney(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "N/A";
  return `$${val.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
}

function pointsToSvg(pts: Array<{ x: number; y: number }>): string {
  return pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
}

function IsometricContainerSvg({
  plan,
  layerFilter,
  selectedBoxId,
  activeStep,
  cadColorMap,
  onSelectBox,
}: {
  plan: LclPlanResponse;
  layerFilter: LayerFilter;
  selectedBoxId: string | null;
  activeStep: number | null;
  cadColorMap: Record<string, string>;
  onSelectBox: (boxId: string | null) => void;
}) {
  const { tx } = useI18n();
  const patternId = useId();
  const svgRef = useRef<SVGSVGElement>(null);
  const W = 900;
  const H = 440;
  const L = plan.container.inner_length_cm;
  const CW = plan.container.inner_width_cm;
  const CH = plan.container.inner_height_cm;

  // Keep a minimum scale inside the scrollable blueprint on narrow screens.
  const svgLabelFont = 16;
  const pillH = Math.round(svgLabelFont * 1.55);

  const { proj, sortedBoxes } = useMemo(() => {
    const cosA = 0.88;
    const sinA = 0.26;
    const cosB = 0.64;
    const sinB = 0.46;
    const zScale = 0.96;

    const raw = (x: number, y: number, z: number) => ({
      rx: x * cosA + y * cosB,
      ry: x * sinA - y * sinB - z * zScale,
    });

    const corners = [
      raw(0, 0, 0),
      raw(L, 0, 0),
      raw(0, CW, 0),
      raw(L, CW, 0),
      raw(0, 0, CH),
      raw(L, 0, CH),
      raw(0, CW, CH),
      raw(L, CW, CH),
    ];
    const minRx = Math.min(...corners.map((p) => p.rx));
    const maxRx = Math.max(...corners.map((p) => p.rx));
    const minRy = Math.min(...corners.map((p) => p.ry));
    const maxRy = Math.max(...corners.map((p) => p.ry));

    // Generous margins so >=12px rendered L/W/H dimension pills never touch container edges
    const padX = 132;
    const padY = 74;
    const scale = Math.min((W - padX * 2) / (maxRx - minRx), (H - padY * 2) / (maxRy - minRy));
    const offsetX = (W - (maxRx - minRx) * scale) / 2 - minRx * scale;
    const offsetY = (H - (maxRy - minRy) * scale) / 2 - minRy * scale - 6;

    const project = (x: number, y: number, z: number) => {
      const p = raw(x, y, z);
      return { x: offsetX + p.rx * scale, y: offsetY + p.ry * scale };
    };

    // Painter's algorithm sort (preserved unmodified)
    const sorted = [...plan.placements].sort((a, b) => {
      const da = a.x * 1.0 + (CW - a.y) * 1.15 + a.z * 0.85;
      const db = b.x * 1.0 + (CW - b.y) * 1.15 + b.z * 0.85;
      return da - db;
    });

    return { proj: project, sortedBoxes: sorted };
  }, [plan.placements, L, CW, CH]);

  const floorPoly = pointsToSvg([proj(0, 0, 0), proj(L, 0, 0), proj(L, CW, 0), proj(0, CW, 0)]);
  const frontWallPoly = pointsToSvg([
    proj(0, 0, 0),
    proj(0, CW, 0),
    proj(0, CW, CH),
    proj(0, 0, CH),
  ]);
  const farSideWallPoly = pointsToSvg([
    proj(0, CW, 0),
    proj(L, CW, 0),
    proj(L, CW, CH),
    proj(0, CW, CH),
  ]);

  const floorGridXs: number[] = [];
  for (let gx = 100; gx < L; gx += 100) floorGridXs.push(gx);

  const cogPt = proj(
    plan.weight_balance.cog_x_cm,
    plan.weight_balance.cog_y_cm,
    plan.weight_balance.cog_z_cm
  );
  const cogFloorPt = proj(plan.weight_balance.cog_x_cm, plan.weight_balance.cog_y_cm, 0);
  const cogColor = plan.weight_balance.is_balanced ? "var(--success)" : "var(--warning)";

  // Shifted cleanly clear of container silhouette with solid label backing pills (never struck by lines)
  const dimLStart = proj(0, 0, -48);
  const dimLEnd = proj(L, 0, -48);
  const dimWStart = proj(L + 36, 0, 0);
  const dimWEnd = proj(L + 36, CW, 0);
  const dimHStart = proj(-32, 0, 0);
  const dimHEnd = proj(-32, 0, CH);
  const dimLPillW = Math.round(svgLabelFont * 15.8);
  const dimWPillW = Math.round(svgLabelFont * 7.4);
  const dimHPillW = Math.round(svgLabelFont * 7.4);
  const dimLMid = {
    x: Math.max(dimLPillW / 2 + 8, Math.min(W - dimLPillW / 2 - 8, (dimLStart.x + dimLEnd.x) / 2)),
    y: Math.min(H - 12, (dimLStart.y + dimLEnd.y) / 2 + 24),
  };
  const dimWMid = {
    x: Math.min(W - dimWPillW / 2 - 8, (dimWStart.x + dimWEnd.x) / 2 + 64),
    y: Math.min(H - 12, (dimWStart.y + dimWEnd.y) / 2 + 12),
  };
  const dimHMid = {
    x: Math.max(dimHPillW / 2 + 8, dimHEnd.x - 58),
    y: (dimHStart.y + dimHEnd.y) / 2 + 4,
  };
  const selected = sortedBoxes.find((b) => b.box_id === selectedBoxId);
  const anchor = selected && proj(selected.x + selected.l / 2, selected.y + selected.w / 2, selected.z + selected.h);
  const boxPillW = (selectedBoxId?.length ?? 0) * svgLabelFont * 0.66 + 18;
  const boxPillX = Math.max(8, Math.min(W - boxPillW - 8, (anchor?.x ?? 0) - boxPillW / 2));
  const boxPillY = 10;
  const cogPillW = Math.round(svgLabelFont * 3.4);
  const cogPillX = Math.min(W - cogPillW - 10, cogPt.x + 15);
  const cogPillY = Math.max(10, Math.min(H - pillH - 10, cogPt.y - pillH / 2));

  // On a narrow viewport, start on the cargo. Keep both callouts in view
  // after a selection or resize, but leave manual panning alone.
  const left = selected ? Math.min(boxPillX, cogPillX) : W / 2;
  const right = selected ? Math.max(boxPillX + boxPillW, cogPillX + cogPillW) : W / 2;
  useLayoutEffect(() => {
    const svg = svgRef.current;
    const viewport = svg?.parentElement;
    if (!svg || !viewport) return;
    const align = () => {
      if (svg.clientWidth <= viewport.clientWidth) return;
      const scale = svg.clientWidth / W;
      const center = (right - left) * scale <= viewport.clientWidth
        ? (left + right) / 2
        : boxPillX + boxPillW / 2;
      viewport.scrollLeft = center * scale - viewport.clientWidth / 2;
    };
    align();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(align);
    observer.observe(viewport);
    return () => observer.disconnect();
  }, [left, right, boxPillX, boxPillW]);

  return (
    <svg
      ref={svgRef}
      style={{ minWidth: Math.ceil(W * 0.8) + 2 }}
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={`${tx("3D isometric container loading plan for", "三维排箱图", "三維排箱圖", "3D 積付図", "Plano 3D")} ${plan.container.container_type}`}
      className="h-auto w-full rounded-lg border border-divider bg-plot select-none"
    >
      <defs>
        <pattern id={patternId} width="24" height="24" patternUnits="userSpaceOnUse">
          <circle cx="1.5" cy="1.5" r="0.9" fill="var(--grid)" opacity="0.65" />
        </pattern>
      </defs>

      {/* Subtle architectural dot grid */}
      <rect x="0" y="0" width={W} height={H} fill={`url(#${patternId})`} />

      {/* Container interior shell */}
      <polygon points={floorPoly} fill="var(--field)" stroke="var(--control-line)" strokeWidth={1.3} />
      <polygon points={frontWallPoly} fill="var(--surface)" stroke="var(--control-line)" strokeWidth={1.1} />
      <polygon points={farSideWallPoly} fill="var(--cad-wall)" stroke="var(--control-line)" strokeWidth={1.1} />

      {/* 1-meter interior floor & wall grid lines + true-scale ticks */}
      {floorGridXs.map((gx) => {
        const p1 = proj(gx, 0, 0);
        const p2 = proj(gx, CW, 0);
        const w1 = proj(gx, CW, 0);
        const w2 = proj(gx, CW, CH);
        const tick = proj(gx, 0, -14);
        return (
          <g key={gx}>
            <line x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y} stroke="var(--grid)" strokeWidth={1} />
            <line x1={w1.x} y1={w1.y} x2={w2.x} y2={w2.y} stroke="var(--grid)" strokeWidth={0.8} />
            <line x1={p1.x} y1={p1.y} x2={tick.x} y2={tick.y} stroke="var(--control-line)" strokeWidth={1} />
          </g>
        );
      })}

      {/* Placed 3D boxes (muted CAD color mapping) */}
      {sortedBoxes.map((b) => {
        if (layerFilter === "floor" && b.z >= 5) return null;

        const isSelected = selectedBoxId === b.box_id;
        const isStepMatch = activeStep !== null && b.step_number === activeStep;
        const isFloorGhost = layerFilter === "stacked" && b.z < 5;
        const isDimmed =
          isFloorGhost ||
          ((selectedBoxId !== null || activeStep !== null) && !isSelected && !isStepMatch);

        const baseColor = cadColorMap[b.item_id] ?? getCadCargoColor(b.item_id);
        const x0 = b.x;
        const x1 = b.x + b.l;
        const y0 = b.y;
        const y1 = b.y + b.w;
        const z0 = b.z;
        const z1 = b.z + b.h;

        const leftFace = pointsToSvg([
          proj(x0, y0, z0),
          proj(x1, y0, z0),
          proj(x1, y0, z1),
          proj(x0, y0, z1),
        ]);
        const frontFace = pointsToSvg([
          proj(x1, y0, z0),
          proj(x1, y1, z0),
          proj(x1, y1, z1),
          proj(x1, y0, z1),
        ]);
        const topFace = pointsToSvg([
          proj(x0, y0, z1),
          proj(x1, y0, z1),
          proj(x1, y1, z1),
          proj(x0, y1, z1),
        ]);

        const opacity = isFloorGhost ? 0.14 : isDimmed ? 0.44 : 0.96;
        const strokeColor = isSelected
          ? "var(--canvas)"
          : isStepMatch
            ? "var(--ink)"
            : "var(--control-line)";
        const strokeWidth = isSelected ? 2.8 : isStepMatch ? 1.5 : 0.9;

        const palletBase =
          b.package_type === "PLT" && b.h > 25
            ? pointsToSvg([
                proj(x0, y0, z0),
                proj(x1, y0, z0),
                proj(x1, y0, z0 + 11),
                proj(x0, y0, z0 + 11),
              ])
            : null;

        return (
          <g
            key={b.box_id}
            opacity={opacity}
            className="cursor-pointer"
            onClick={() => onSelectBox(isSelected ? null : b.box_id)}
          >
            <title>
              {`${b.box_id} · ${b.name} (${b.l}×${b.w}×${b.h} cm, ${b.weight_kg} kg, Step #${b.step_number})`}
            </title>
            <polygon
              points={leftFace}
              fill={shadeHex(baseColor, 0.72)}
              stroke={strokeColor}
              strokeWidth={strokeWidth}
            />
            <polygon
              points={frontFace}
              fill={shadeHex(baseColor, 0.9)}
              stroke={strokeColor}
              strokeWidth={strokeWidth}
            />
            <polygon
              points={topFace}
              fill={shadeHex(baseColor, 1.12)}
              stroke={strokeColor}
              strokeWidth={strokeWidth}
            />
            {isSelected && (
              <>
                <polygon points={leftFace} fill="none" stroke="var(--accent)" strokeWidth={1.6} />
                <polygon points={frontFace} fill="none" stroke="var(--accent)" strokeWidth={1.6} />
                <polygon points={topFace} fill="none" stroke="var(--ink)" strokeWidth={1.8} />
              </>
            )}
            {palletBase && (
              <polygon points={palletBase} fill="var(--cad-pallet)" stroke="var(--plot)" strokeWidth={0.6} />
            )}
          </g>
        );
      })}

      {/* Cutaway wireframe edges: dashed interior ceiling + solid door frame */}
      <g stroke="var(--control-line)" strokeWidth={1.2} strokeDasharray="5 4" opacity={0.8} pointerEvents="none">
        {[
          [proj(0, 0, CH), proj(L, 0, CH)],
          [proj(0, 0, 0), proj(0, 0, CH)],
        ].map(([p1, p2], idx) => (
          <line key={idx} x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y} />
        ))}
      </g>
      <g stroke="var(--accent)" strokeWidth={1.5} opacity={0.85} pointerEvents="none">
        {[
          [proj(L, 0, CH), proj(L, CW, CH)],
          [proj(L, 0, 0), proj(L, 0, CH)],
          [proj(L, CW, 0), proj(L, CW, CH)],
        ].map(([p1, p2], idx) => (
          <line key={idx} x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y} />
        ))}
      </g>

      {selected && anchor && (
        <g pointerEvents="none">
          <line x1={boxPillX + boxPillW / 2} y1={boxPillY + pillH} x2={anchor.x} y2={anchor.y}
            stroke="var(--accent)" strokeWidth={1.5} strokeDasharray="4 3" />
          <circle cx={anchor.x} cy={anchor.y} r={4} fill="var(--accent)" stroke="var(--plot)" />
          <rect x={boxPillX} y={boxPillY} width={boxPillW} height={pillH} rx={4}
            fill="var(--surface)" stroke="var(--accent)" strokeWidth={1.4} />
          <text x={boxPillX + boxPillW / 2} y={boxPillY + pillH * 0.72} textAnchor="middle"
            fill="var(--ink)" fontSize={svgLabelFont} fontWeight={700} fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace">
            {selected.box_id}
          </text>
        </g>
      )}

      {/* Double-ring crosshair Center of Gravity (CoG) marker */}
      {plan.placements.length > 0 && (
        <g pointerEvents="none">
          <line
            x1={cogFloorPt.x}
            y1={cogFloorPt.y}
            x2={cogPt.x}
            y2={cogPt.y}
            stroke={cogColor}
            strokeWidth={1.5}
            strokeDasharray="3 3"
          />
          <circle cx={cogPt.x} cy={cogPt.y} r={9.5} fill="var(--plot)" fillOpacity={0.75} stroke={cogColor} strokeWidth={1.6} />
          <circle cx={cogPt.x} cy={cogPt.y} r={4} fill={cogColor} stroke="var(--ink)" strokeWidth={1.3} />
          <line x1={cogPt.x - 13} y1={cogPt.y} x2={cogPt.x - 6} y2={cogPt.y} stroke={cogColor} strokeWidth={1.4} />
          <line x1={cogPt.x + 6} y1={cogPt.y} x2={cogPt.x + 13} y2={cogPt.y} stroke={cogColor} strokeWidth={1.4} />
          <line x1={cogPt.x} y1={cogPt.y - 13} x2={cogPt.x} y2={cogPt.y - 6} stroke={cogColor} strokeWidth={1.4} />
          <line x1={cogPt.x} y1={cogPt.y + 6} x2={cogPt.x} y2={cogPt.y + 13} stroke={cogColor} strokeWidth={1.4} />
          <rect
            x={cogPillX}
            y={cogPillY}
            width={cogPillW}
            height={pillH}
            rx={4}
            fill="var(--surface)"
            stroke={cogColor}
            strokeWidth={1.2}
          />
          <text
            x={cogPillX + cogPillW / 2}
            y={cogPillY + pillH * 0.72}
            textAnchor="middle"
            fill="var(--ink)"
            fontSize={svgLabelFont}
            fontWeight={700}
            fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
          >
            CoG
          </text>
        </g>
      )}

      {/* Dimension callouts cleanly outside container silhouette with solid pills (scaled >=12.5px readable) */}
      <g fill="var(--ink)" fontSize={svgLabelFont} fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace">
        <line x1={dimLStart.x} y1={dimLStart.y} x2={dimLEnd.x} y2={dimLEnd.y} stroke="var(--control-line)" strokeWidth={1.2} />
        <rect
          x={dimLMid.x - dimLPillW / 2}
          y={dimLMid.y - pillH * 0.72}
          width={dimLPillW}
          height={pillH}
          rx={4}
          fill="var(--plot)"
          fillOpacity={0.95}
        />
        <text x={dimLMid.x} y={dimLMid.y} textAnchor="middle">
          L = {L} cm ({tx("Front → Door", "前 → 门", "前 → 門", "前 → 扉", "Frente → Puerta")})
        </text>

        <line x1={dimWStart.x} y1={dimWStart.y} x2={dimWEnd.x} y2={dimWEnd.y} stroke="var(--control-line)" strokeWidth={1.2} />
        <rect
          x={dimWMid.x - dimWPillW / 2}
          y={dimWMid.y - pillH * 0.72}
          width={dimWPillW}
          height={pillH}
          rx={4}
          fill="var(--plot)"
          fillOpacity={0.95}
        />
        <text x={dimWMid.x} y={dimWMid.y} textAnchor="middle">
          W = {CW} cm
        </text>

        <line x1={dimHStart.x} y1={dimHStart.y} x2={dimHEnd.x} y2={dimHEnd.y} stroke="var(--control-line)" strokeWidth={1.2} />
        <rect
          x={dimHMid.x - dimHPillW / 2}
          y={dimHMid.y - pillH * 0.72}
          width={dimHPillW}
          height={pillH}
          rx={4}
          fill="var(--plot)"
          fillOpacity={0.95}
        />
        <text x={dimHMid.x} y={dimHMid.y} textAnchor="middle">
          H = {CH} cm
        </text>
      </g>
    </svg>
  );
}

function OrthographicSlicesSvg({
  plan,
  layerFilter,
  selectedBoxId,
  activeStep,
  cadColorMap,
  onSelectBox,
}: {
  plan: LclPlanResponse;
  layerFilter: LayerFilter;
  selectedBoxId: string | null;
  activeStep: number | null;
  cadColorMap: Record<string, string>;
  onSelectBox: (boxId: string | null) => void;
}) {
  const { tx } = useI18n();
  const L = plan.container.inner_length_cm;
  const CW = plan.container.inner_width_cm;
  const CH = plan.container.inner_height_cm;

  const scale = 520 / L;
  const topW = L * scale;
  const topH = CW * scale;
  const sideH = CH * scale;
  const doorW = CW * scale;

  const originX = 82;
  const topY = 44;
  const sideY = topY + topH + 72;
  const doorX = originX + topW + 66;
  const totalW = Math.max(900, doorX + Math.max(doorW, 215) + 32);
  const totalH = sideY + sideH + 54;

  const titleFont = 17;
  const axisFont = 16;

  const cogX = plan.weight_balance.cog_x_cm;
  const cogY = plan.weight_balance.cog_y_cm;
  const cogZ = plan.weight_balance.cog_z_cm;
  const cogColor = plan.weight_balance.is_balanced ? "var(--success)" : "var(--warning)";

  const byZ = useMemo(() => [...plan.placements].sort((a, b) => a.z - b.z), [plan.placements]);
  const byY = useMemo(() => [...plan.placements].sort((a, b) => b.y - a.y), [plan.placements]);
  const byX = useMemo(() => [...plan.placements].sort((a, b) => a.x - b.x), [plan.placements]);

  const boxOpacity = (b: LclPlacedBox) => {
    if (layerFilter === "stacked" && b.z < 5) return 0.12;
    const isSel = selectedBoxId === b.box_id;
    const isStep = activeStep !== null && b.step_number === activeStep;
    if ((selectedBoxId !== null || activeStep !== null) && !isSel && !isStep) return 0.25;
    return 0.92;
  };

  return (
    <svg
      style={{ minWidth: Math.ceil(totalW * 0.8) + 2 }}
      viewBox={`0 0 ${totalW} ${totalH}`}
      role="img"
      aria-label={`${tx("2D top, side, and door end slices for", "二维三视图", "二維三視圖", "2D 三面図", "Cortes 2D")} ${plan.container.container_type}`}
      className="h-auto w-full rounded-lg border border-divider bg-plot select-none"
    >
      {/* 1. TOP VIEW (X-Y) */}
      <text x={originX} y={topY - 14} fill="var(--ink)" fontSize={titleFont} fontWeight={600}>
        {tx("Top View (X–Y Floor & Upper Footprint)", "俯视图", "俯視圖", "平面図", "Planta")}
      </text>
      <rect x={originX} y={topY} width={topW} height={topH} fill="var(--field)" stroke="var(--control-line)" strokeWidth={1.4} />
      <line x1={originX} y1={topY + topH / 2} x2={originX + topW} y2={topY + topH / 2} stroke="var(--grid)" strokeDasharray="4 4" />
      <line x1={originX + topW / 2} y1={topY} x2={originX + topW / 2} y2={topY + topH} stroke="var(--grid)" strokeDasharray="4 4" />
      {byZ.map((b) => {
        if (layerFilter === "floor" && b.z >= 5) return null;
        const isSel = selectedBoxId === b.box_id;
        const baseColor = cadColorMap[b.item_id] ?? getCadCargoColor(b.item_id);
        return (
          <rect
            key={`top-${b.box_id}`}
            x={originX + b.x * scale}
            y={topY + b.y * scale}
            width={Math.max(2, b.l * scale)}
            height={Math.max(2, b.w * scale)}
            fill={b.z > 5 ? shadeHex(baseColor, 1.12) : baseColor}
            opacity={boxOpacity(b)}
            stroke={isSel ? "var(--ink)" : "var(--control-line)"}
            strokeWidth={isSel ? 2.4 : 0.9}
            className="cursor-pointer"
            onClick={() => onSelectBox(isSel ? null : b.box_id)}
          >
            <title>{`${b.box_id} · ${b.name} (X:${b.x}, Y:${b.y}, Z:${b.z})`}</title>
          </rect>
        );
      })}
      {plan.placements.length > 0 && (
        <circle cx={originX + cogX * scale} cy={topY + cogY * scale} r={5} fill={cogColor} stroke="var(--ink)" strokeWidth={1.6} pointerEvents="none" />
      )}
      <text x={originX - 10} y={topY + topH / 2 + 5} fill="var(--muted)" fontSize={axisFont} textAnchor="end">
        {tx("FRONT", "前", "前", "前", "FRENTE")}
      </text>
      <text x={originX + topW + 10} y={topY + topH / 2 + 5} fill="var(--accent)" fontSize={axisFont}>
        {tx("DOOR", "门", "門", "扉", "PUERTA")}
      </text>

      {/* 2. SIDE VIEW (X-Z) */}
      <text x={originX} y={sideY - 14} fill="var(--ink)" fontSize={titleFont} fontWeight={600}>
        {tx("Side Elevation (X–Z Vertical Stacking Profile)", "侧视图", "側視圖", "側面図", "Perfil")}
      </text>
      <rect x={originX} y={sideY} width={topW} height={sideH} fill="var(--field)" stroke="var(--control-line)" strokeWidth={1.4} />
      <line
        x1={originX}
        y1={sideY + (CH - plan.container.door_height_cm) * scale}
        x2={originX + topW}
        y2={sideY + (CH - plan.container.door_height_cm) * scale}
        stroke="var(--warning)"
        strokeOpacity={0.55}
        strokeDasharray="4 4"
      />
      {byY.map((b) => {
        if (layerFilter === "floor" && b.z >= 5) return null;
        const isSel = selectedBoxId === b.box_id;
        const baseColor = cadColorMap[b.item_id] ?? getCadCargoColor(b.item_id);
        return (
          <rect
            key={`side-${b.box_id}`}
            x={originX + b.x * scale}
            y={sideY + (CH - (b.z + b.h)) * scale}
            width={Math.max(2, b.l * scale)}
            height={Math.max(2, b.h * scale)}
            fill={baseColor}
            opacity={boxOpacity(b)}
            stroke={isSel ? "var(--ink)" : "var(--control-line)"}
            strokeWidth={isSel ? 2.4 : 0.9}
            className="cursor-pointer"
            onClick={() => onSelectBox(isSel ? null : b.box_id)}
          >
            <title>{`${b.box_id} · Layer ${b.stack_layer} (Z:${b.z}..${b.z + b.h} cm)`}</title>
          </rect>
        );
      })}
      {plan.placements.length > 0 && (
        <circle cx={originX + cogX * scale} cy={sideY + (CH - cogZ) * scale} r={5} fill={cogColor} stroke="var(--ink)" strokeWidth={1.6} pointerEvents="none" />
      )}
      <text x={originX - 10} y={sideY + sideH} fill="var(--muted)" fontSize={axisFont} textAnchor="end">
        0 cm
      </text>
      <text x={originX - 10} y={sideY + 12} fill="var(--muted)" fontSize={axisFont} textAnchor="end">
        {CH} cm
      </text>

      {/* 3. DOOR END VIEW (Y-Z) */}
      <text x={doorX} y={sideY - 14} fill="var(--ink)" fontSize={titleFont} fontWeight={600}>
        {tx("Door Cross-Section (Y–Z)", "门端截面", "門端截面", "扉側断面", "Sección de puerta")}
      </text>
      <rect x={doorX} y={sideY} width={doorW} height={sideH} fill="var(--field)" stroke="var(--control-line)" strokeWidth={1.4} />
      <line x1={doorX + doorW / 2} y1={sideY} x2={doorX + doorW / 2} y2={sideY + sideH} stroke="var(--grid)" strokeDasharray="4 4" />
      {byX.map((b) => {
        if (layerFilter === "floor" && b.z >= 5) return null;
        const isSel = selectedBoxId === b.box_id;
        const baseColor = cadColorMap[b.item_id] ?? getCadCargoColor(b.item_id);
        return (
          <rect
            key={`door-${b.box_id}`}
            x={doorX + b.y * scale}
            y={sideY + (CH - (b.z + b.h)) * scale}
            width={Math.max(2, b.w * scale)}
            height={Math.max(2, b.h * scale)}
            fill={baseColor}
            opacity={boxOpacity(b)}
            stroke={isSel ? "var(--ink)" : "var(--control-line)"}
            strokeWidth={isSel ? 2.4 : 0.9}
            className="cursor-pointer"
            onClick={() => onSelectBox(isSel ? null : b.box_id)}
          >
            <title>{`${b.box_id} · Y:${b.y}..${b.y + b.w} cm, Z:${b.z}..${b.z + b.h} cm`}</title>
          </rect>
        );
      })}
      {plan.placements.length > 0 && (
        <circle cx={doorX + cogY * scale} cy={sideY + (CH - cogZ) * scale} r={5} fill={cogColor} stroke="var(--ink)" strokeWidth={1.6} pointerEvents="none" />
      )}
      <text x={doorX} y={sideY + sideH + 22} fill="var(--muted)" fontSize={axisFont}>
        {tx("Left", "左")} (0)
      </text>
      <text x={doorX + Math.max(doorW, 195)} y={sideY + sideH + 22} fill="var(--muted)" fontSize={axisFont} textAnchor="end">
        {tx("Right", "右")} ({CW} cm)
      </text>
    </svg>
  );
}

export function LclConsolidationStudio({ apiBaseUrl = "" }: LclConsolidationStudioProps) {
  const { lang, tx } = useI18n();
  const cargoLabel = (code: string) => ({
    door_end_void: tx("Door end void", "门端空隙", "門端空隙", "扉側の隙間", "Hueco de puerta"),
    internal_lateral_void: tx("Lateral void", "侧面空隙", "側面空隙", "側面の隙間", "Hueco lateral"),
    heavy_floor_antislip: tx("Heavy floor antislip", "重货防滑", "重貨防滑", "重量物の滑り止め", "Antideslizante para carga pesada"),
    timber_blocking: tx("Timber blocking", "木方固定", "木方固定", "木材固定", "Bloqueo de madera"),
    anti_slip_mat_and_chocking: tx("Anti-slip mat and chocking", "防滑垫与止挡", "防滑墊與止擋", "滑り止めと輪止め", "Esterilla y calzos"),
    door_barrier: tx("Door barrier", "门挡", "門擋", "扉仕切り", "Barrera de puerta"),
    empty_pallet_brace: tx("Pallet brace", "空托盘支撑", "空棧板支撐", "空パレット支持", "Refuerzo con palé"),
    dunnage_air_bag: tx("Dunnage air bag", "填充气袋", "填充氣袋", "緩衝袋", "Bolsa de estiba"),
    honeycomb_board: tx("Honeycomb board", "蜂窝板", "蜂巢板", "ハニカム板", "Panel alveolar"),
  }[code] ?? code.replace(/_/g, " "));
  const securingNote = (rec: LclDunnageRecommendation) => {
    if (rec.zone === "door_end_void") return tx(rec.ctu_guidance,
      "CTU 附件 7 §2.3.8：不可将未固定的气袋压在箱门上。使用木方、绑带或门挡。",
      "CTU 附件 7 §2.3.8：不可將未固定的氣袋壓在櫃門上。請使用木方、綁帶或門擋。",
      "CTU 附属書 7 §2.3.8：固定していない緩衝袋を扉に押し当てず、木材、固縛帯または仕切りを使用。",
      "CTU anexo 7 §2.3.8. Evite apoyar bolsas sin fijar contra las puertas. Use madera, correas o barreras.");
    if (rec.zone === "internal_lateral_void") return tx(rec.ctu_guidance,
      "侧隙可使用带护边的气袋或硬质蜂窝板。", "側隙可使用帶護邊的氣袋或硬質蜂巢板。",
      "側面には端部保護付き緩衝袋または硬質ハニカム板を使用。", "Use bolsas con protección de bordes o separadores alveolares rígidos.");
    const count = rec.ctu_guidance.match(/^\d+/)?.[0];
    if (rec.zone !== "heavy_floor_antislip" || !count) return rec.ctu_guidance;
    return tx(rec.ctu_guidance,
      `${count} 件底层重货。木箱或滑橇下加防滑垫，核查地环绑扎。`,
      `${count} 件底層重貨。木箱或滑橇下加防滑墊，核查地環綁紮。`,
      `床面の重量物 ${count} 件。木箱や台の下に滑り止めを敷き、床リングへの固縛を確認。`,
      `${count} unidades pesadas. Coloque esterillas bajo cajas o patines y verifique amarres a las anillas del suelo.`);
  };
  const balanceWarning = (warning: string) => {
    const offset = warning.match(/([0-9.]+%)/)?.[1];
    if (!offset) return warning;
    if (warning.startsWith("Longitudinal CoG")) {
      const side = warning.includes("nose-heavy") ? tx("Front", "前") : tx("Rear", "后", "後");
      return tx(warning, `纵向重心偏移（${side}）${offset} > 22%`, `縱向重心偏移（${side}）${offset} > 22%`,
        `前後の重心偏差（${side}）${offset} > 22%`, `Desvío longitudinal (${side}) ${offset} > 22%`);
    }
    if (warning.startsWith("Lateral CoG")) {
      const side = warning.includes("left") ? tx("Left", "左") : tx("Right", "右");
      return tx(warning, `横向重心偏移（${side}）${offset} > 14%`, `橫向重心偏移（${side}）${offset} > 14%`,
        `左右の重心偏差（${side}）${offset} > 14%`, `Desvío lateral (${side}) ${offset} > 14%`);
    }
    return warning;
  };


  const baseUrl = apiBaseUrl.replace(/\/+$/, "");
  const viewTabId = useId();
  const boxPickerId = useId();
  const manifestCaptionId = useId();
  const fclCaptionId = useId();

  const [presetsMeta, setPresetsMeta] = useState<LclPresetsResponse | null>(null);
  const [activePresetId, setActivePresetId] = useState<string>("");
  const [containerType, setContainerType] = useState<LclContainerType>("20GP");
  const [strategy, setStrategy] = useState<LclLoadingStrategy>("safety");
  const [clearanceCm, setClearanceCm] = useState<number>(1.0);
  const [items, setItems] = useState<LclCargoItem[]>([]);

  const [plan, setPlan] = useState<LclPlanResponse | null>(null);
  const [comparison, setComparison] = useState<LclCompareFclResponse | null>(null);

  const [loadingPresets, setLoadingPresets] = useState<boolean>(true);
  const [loadingPlan, setLoadingPlan] = useState<boolean>(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const [viewTab, setViewTab] = useState<ViewTab>("iso");
  const [layerFilter, setLayerFilter] = useState<LayerFilter>("all");
  const [selectedBoxId, setSelectedBoxId] = useState<string | null>(null);
  const [activeStep, setActiveStep] = useState<number | null>(null);

  const runConsolidation = useCallback(
    async (
      nextItems: LclCargoItem[],
      nextContainer: LclContainerType,
      nextStrategy: LclLoadingStrategy,
      nextClearance: number
    ) => {
      if (nextItems.length === 0) {
        setApiError("Add at least one cargo item before running 3D consolidation.");
        return;
      }
      setLoadingPlan(true);
      setApiError(null);
      setSelectedBoxId(null);
      setActiveStep(null);

      try {
        const [planRes, compRes] = await Promise.all([
          fetch(`${baseUrl}/api/v1/lcl/plan`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              container_type: nextContainer,
              strategy: nextStrategy,
              clearance_cm: nextClearance,
              items: nextItems,
            }),
          }),
          fetch(`${baseUrl}/api/v1/lcl/compare-fcl`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              strategy: nextStrategy,
              clearance_cm: nextClearance,
              items: nextItems,
            }),
          }),
        ]);

        if (!planRes.ok) {
          const text = await planRes.text().catch(() => planRes.statusText);
          throw new ApiClientError(planRes.status, text, lang);
        }
        if (!compRes.ok) {
          const text = await compRes.text().catch(() => compRes.statusText);
          throw new ApiClientError(compRes.status, text, lang);
        }

        const [planJson, compJson] = (await Promise.all([
          planRes.json(),
          compRes.json(),
        ])) as [LclPlanResponse, LclCompareFclResponse];

        setPlan(planJson);
        setComparison(compJson);
      } catch (err) {
        setApiError(sanitizeCaughtError(err, lang));
      } finally {
        setLoadingPlan(false);
      }
    },
    [baseUrl, lang]
  );

  const loadPresets = useCallback(async () => {
    setLoadingPresets(true);
    setApiError(null);
    try {
      const res = await fetch(`${baseUrl}/api/v1/lcl/presets`);
      if (!res.ok) {
        const text = await res.text().catch(() => res.statusText);
        throw new ApiClientError(res.status, text, lang);
      }
      const data = (await res.json()) as LclPresetsResponse;
      setPresetsMeta(data);
      if (data.presets.length > 0) {
        const first = data.presets[0];
        setActivePresetId(first.preset_id);
        setContainerType(first.recommended_container_type);
        setStrategy(first.recommended_strategy);
        setItems(first.items);
        await runConsolidation(
          first.items,
          first.recommended_container_type,
          first.recommended_strategy,
          1.0
        );
      }
    } catch (err) {
      setApiError(sanitizeCaughtError(err, lang));
    } finally {
      setLoadingPresets(false);
    }
  }, [baseUrl, lang, runConsolidation]);

  useEffect(() => {
    void loadPresets();
  }, [loadPresets]);

  const handleSelectPreset = (preset: LclPreset) => {
    setActivePresetId(preset.preset_id);
    setContainerType(preset.recommended_container_type);
    setStrategy(preset.recommended_strategy);
    setItems(preset.items);
    void runConsolidation(
      preset.items,
      preset.recommended_container_type,
      preset.recommended_strategy,
      clearanceCm
    );
  };

  const handleSwitchContainer = (nextType: LclContainerType) => {
    setContainerType(nextType);
    if (items.length > 0) {
      void runConsolidation(items, nextType, strategy, clearanceCm);
    }
  };

  const handleSwitchStrategy = (nextStrategy: LclLoadingStrategy) => {
    setStrategy(nextStrategy);
    if (items.length > 0) {
      void runConsolidation(items, containerType, nextStrategy, clearanceCm);
    }
  };

  const updateItemField = <K extends keyof LclCargoItem>(
    idx: number,
    key: K,
    value: LclCargoItem[K]
  ) => {
    setItems((prev) =>
      prev.map((row, i) => {
        if (i !== idx) return row;
        const next: LclCargoItem = { ...row, [key]: value };
        if (key === "stackable") {
          next.stackability = value ? "stackable" : "non-stackable";
          if (!value) next.max_stack_layers = 1;
        }
        return next;
      })
    );
  };

  const handleAddRow = () => {
    const seq = items.length + 1;
    const newItem: LclCargoItem = {
      item_id: `SYN-NEW-${String(seq).padStart(2, "0")}`,
      name: `Synthetic Cargo SKU #${seq}`,
      length_cm: 80,
      width_cm: 60,
      height_cm: 55,
      quantity: 4,
      unit_weight_kg: 45,
      package_type: "CTN",
      stackable: true,
      stackability: "stackable",
      max_stack_layers: 3,
      max_load_above_kg: 120,
      fragile: false,
      allow_rotation: true,
      keep_upright: true,
      priority: 3,
      destination_port: "NLRTM",
      color: DEFAULT_ITEM_COLORS[items.length % DEFAULT_ITEM_COLORS.length],
    };
    setItems((prev) => [...prev, newItem]);
  };

  const handleDeleteRow = (idx: number) => {
    setItems((prev) => prev.filter((_, i) => i !== idx));
  };

  // Collision-free deterministic CAD color assignment by sorted unique SKU ID
  const cadColorMap = useMemo(() => {
    const uniqueIds = new Set<string>();
    items.forEach((it) => uniqueIds.add(it.item_id));
    plan?.placements.forEach((b) => uniqueIds.add(b.item_id));
    const sorted = Array.from(uniqueIds).sort();
    const map: Record<string, string> = {};
    sorted.forEach((id, idx) => {
      map[id] = LCL_CAD_PALETTE[idx % LCL_CAD_PALETTE.length];
    });
    return map;
  }, [items, plan]);

  const skuLegend = useMemo(() => {
    if (!plan) return [];
    const seen = new Map<string, { item_id: string; name: string; count: number; cadColor: string; rawColor: string }>();
    for (const b of plan.placements) {
      const existing = seen.get(b.item_id);
      if (existing) {
        existing.count += 1;
      } else {
        seen.set(b.item_id, {
          item_id: b.item_id,
          name: b.name,
          count: 1,
          cadColor: cadColorMap[b.item_id] ?? getCadCargoColor(b.item_id),
          rawColor: b.color,
        });
      }
    }
    return Array.from(seen.values());
  }, [plan, cadColorMap]);

  const selectedBox = useMemo(
    () => plan?.placements.find((b) => b.box_id === selectedBoxId) ?? null,
    [plan, selectedBoxId]
  );

  const manifestTotals = useMemo(() => {
    const units = items.reduce((s, it) => s + (Number.isFinite(it.quantity) ? it.quantity : 0), 0);
    const cbm = items.reduce(
      (s, it) => s + ((it.length_cm * it.width_cm * it.height_cm * it.quantity) / 1_000_000 || 0),
      0
    );
    const kg = items.reduce((s, it) => s + (it.unit_weight_kg * it.quantity || 0), 0);
    return { units, cbm, kg };
  }, [items]);

  const containerList: LclContainerType[] = ["20GP", "40GP", "40HQ"];

  return (
    <div className="space-y-6 text-ink">
      {/* Unified Preset + Container + Strategy Control Panel (no duplicate inner H1) */}
      <Panel
        wrapActions
        title={tx("LCL 3D Consolidation & Container Controls", "LCL 3D 拼箱配载与箱型参数")}
        subtitle={tx(
          "Synthetic demo manifest · Deterministic 3D extreme-point stowage with door ingress, stacking physics, CoG balance, and LCL vs FCL breakeven.",
          "合成示例货单 · 确定性三维极点排箱，含箱门净空校验、堆码承重、重心轴载平衡及 LCL/FCL 盈亏平衡对比。"
        )}
        right={
          <button
            type="button"
            onClick={() => void runConsolidation(items, containerType, strategy, clearanceCm)}
            disabled={loadingPlan || items.length === 0}
            className="cc-btn-primary"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingPlan ? "animate-spin" : ""}`} aria-hidden="true" />
            {loadingPlan
              ? tx("Solving 3D Plan…", "正在计算 3D 排箱…")
              : tx("Recompute Plan & FCL", "重算排箱与 FCL 对比")}
          </button>
        }
      >
        {presetsMeta && (
          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
            {presetsMeta.presets.map((preset) => {
              const active = preset.preset_id === activePresetId;
              return (
                <button
                  key={preset.preset_id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => handleSelectPreset(preset)}
                  className={`rounded-lg border p-3 text-left transition-colors ${
                    active
                      ? "border-accent bg-raised"
                      : "border-divider bg-field hover:border-control-line"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-ink">{tx(preset.title, preset.title, preset.title)}</span>
                    <span className="rounded border border-divider bg-surface px-1.5 py-0.5 font-mono text-xs text-secondary">
                      {preset.recommended_container_type}
                    </span>
                  </div>
                  <div className="cc-num mt-1.5 flex flex-wrap gap-2 font-mono text-xs text-muted">
                    <span>
                      {preset.origin_port} → {preset.destination_port}
                    </span>
                    <span>·</span>
                    <span>{preset.total_volume_cbm.toFixed(2)} CBM</span>
                    <span>·</span>
                    <span>{preset.total_weight_kg.toLocaleString()} kg</span>
                  </div>
                </button>
              );
            })}
          </div>
        )}

        <div className="mt-3.5 flex flex-wrap items-center justify-between gap-4 border-t border-divider pt-3.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-muted">
              {tx("Container:", "集装箱型：")}
            </span>
            {containerList.map((ctype) => {
              const spec = presetsMeta?.containers[ctype];
              const active = containerType === ctype;
              return (
                <button
                  key={ctype}
                  type="button"
                  aria-pressed={active}
                  onClick={() => handleSwitchContainer(ctype)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? "border-accent bg-raised text-ink"
                      : "border-divider bg-field text-secondary hover:border-control-line"
                  }`}
                >
                  <span className="font-mono font-semibold">{ctype}</span>
                  {spec && (
                    <span className="cc-num ml-1.5 font-mono text-xs font-normal text-muted">
                      {spec.nominal_cbm}m³ / {(spec.max_payload_kg / 1000).toFixed(1)}t
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-muted">
                {tx("Strategy:", "装载策略：")}
              </span>
              {(
                [
                  { id: "space", label: tx("Max Space", "空间最大") },
                  { id: "safety", label: tx("Safety & CoG", "安全与重心") },
                  { id: "efficiency", label: tx("CFS Priority", "CFS 优先") },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  aria-pressed={strategy === opt.id}
                  onClick={() => handleSwitchStrategy(opt.id)}
                  className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                    strategy === opt.id
                      ? "border-accent bg-raised text-ink"
                      : "border-divider bg-field text-secondary hover:border-control-line"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <label className="flex items-center gap-2 text-xs text-secondary">
              <span>{tx("Gap (cm)", "间隙 (cm)")}</span>
              <input
                type="number"
                min={0}
                max={10}
                step={0.5}
                value={clearanceCm}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  if (Number.isFinite(val)) setClearanceCm(Math.min(10, Math.max(0, val)));
                }}
                className="cc-control w-16 !px-2 text-center font-mono"
              />
            </label>
          </div>
        </div>
      </Panel>

      {/* Honest API Error Banner */}
      {apiError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-danger/40 bg-danger-bg p-4 text-xs text-ink"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
            <div>
              <div className="font-semibold text-danger">
                {tx("LCL Consolidation API Unavailable or Request Rejected", "LCL 排箱接口不可用或请求被拒绝")}
              </div>
              <div className="mt-0.5 font-mono text-xs text-secondary">{apiError}</div>
            </div>
          </div>
          <button type="button" onClick={() => void loadPresets()} className="cc-btn-secondary">
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            {tx("Retry API", "重试连接")}
          </button>
        </div>
      )}

      {/* Compact 4-Stat Strip Using Unified KpiCard */}
      {plan && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label={tx("CBM Volume Utilization", "箱容利用率 (CBM)")}
            value={`${plan.summary.volume_utilization_pct.toFixed(1)}%`}
            subtext={`${plan.summary.placed_volume_cbm.toFixed(2)} / ${plan.summary.container_volume_cbm.toFixed(2)} CBM`}
            icon={<Box className="h-4 w-4" aria-hidden="true" />}
            size="secondary"
            progressPct={plan.summary.volume_utilization_pct}
            progressTone="accent"
          />
          <KpiCard
            label={tx("Payload Utilization", "载重利用率")}
            value={`${plan.summary.weight_utilization_pct.toFixed(1)}%`}
            subtext={`${plan.summary.placed_weight_kg.toLocaleString()} / ${plan.summary.effective_max_payload_kg.toLocaleString()} kg`}
            icon={<Scale className="h-4 w-4" aria-hidden="true" />}
            size="secondary"
            tone={plan.summary.is_overweight_request ? "danger" : "neutral"}
            progressPct={plan.summary.weight_utilization_pct}
            progressTone={plan.summary.is_overweight_request ? "danger" : "success"}
          />
          <KpiCard
            label={tx("Weight Balance & CoG", "重心与轴载平衡", "重心與軸載平衡")}
            value={
              plan.weight_balance.is_balanced
                ? tx("Balanced", "平衡", "平衡")
                : tx("Review", "需复核", "需複核")
            }
            subtext={(() => {
              const dxOver = !plan.weight_balance.is_longitudinal_balanced;
              const dyOver = !plan.weight_balance.is_lateral_balanced;
              const dxTxt = `ΔX ${plan.weight_balance.cog_x_dev_pct}%${dxOver ? " (> ±22%)" : ""}`;
              const dyTxt = `ΔY ${plan.weight_balance.cog_y_dev_pct}%${dyOver ? " (> ±14%)" : ""}`;
              return `${tx("Score", "安全分", "安全分")} ${plan.weight_balance.safety_score} · ${dxTxt}, ${dyTxt}`;
            })()}
            icon={<Compass className="h-4 w-4" aria-hidden="true" />}
            size="secondary"
            tone={plan.weight_balance.is_balanced ? "success" : "warning"}
          />
          <KpiCard
            label={tx("Placement & Sequence", "已装载件数与步序")}
            value={`${plan.summary.placed_units} / ${plan.summary.requested_units}`}
            subtext={`${plan.loading_steps.length} ${tx("topo steps", "步拓扑")} · ${plan.summary.unplaced_units} ${tx("unplaced", "未装")} · ${plan.summary.remaining_length_cm} cm ${tx("free L", "余长")}`}
            icon={<Layers className="h-4 w-4" aria-hidden="true" />}
            size="secondary"
            tone={plan.summary.has_unplaced ? "warning" : "neutral"}
          />
        </div>
      )}

      {/* Content-Width >= 960px 72/28 Split Layout (Container Query so 1024px+sidebar never crushes canvas) */}
      {plan && (
        <div className="lcl-workspace-container">
          <div className="lcl-workspace-grid">
            {/* Left 72%: Interactive Blueprint Canvas + Outside Legend + Topological Steps */}
            <Panel
              wrapActions
              title={tx(
                `Container Stowage Blueprint (${plan.container.name})`,
                `集装箱配载工程蓝图（${plan.container.name}）`,
                `貨櫃配載工程藍圖（${plan.container.name}）`,
                `コンテナ積付図（${plan.container.name}）`,
                `Plano de estiba (${plan.container.name})`
              )}
              subtitle={tx(
                "Click any box, loading step, or use the inspector box picker to check coordinates, support, and CoG balance.",
                "点击任一货箱、下方步序或右侧箱号选择器核查三维坐标、承重支撑与重心偏移。",
                "點擊任一貨箱、下方步序或右側箱號選擇器核查三維座標、承重支撐與重心偏移。"
              )}
              right={
                <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
                  <SegmentedTabs
                    fitOnMobile
                    ariaLabel={tx("Container visualization view", "排箱视图模式", "排箱檢視模式")}
                    activeId={viewTab}
                    onChange={setViewTab}
                    items={[
                      {
                        id: "iso",
                        domId: `${viewTabId}-iso`,
                        panelId: `${viewTabId}-panel`,
                        label: tx("3D Isometric", "3D 等轴", "3D 等軸"),
                      },
                      {
                        id: "slices",
                        domId: `${viewTabId}-slices`,
                        panelId: `${viewTabId}-panel`,
                        label: tx("2D Top / Side", "2D 俯侧视", "2D 俯側視"),
                      },
                      {
                        id: "split",
                        domId: `${viewTabId}-split`,
                        panelId: `${viewTabId}-panel`,
                        label: tx("Split View", "分屏", "分屏"),
                      },
                    ]}
                  />

                  <div className="flex items-center gap-1 rounded-lg border border-divider bg-field p-0.5 max-sm:w-full">
                    <Eye className="ml-1.5 h-3.5 w-3.5 text-muted" aria-hidden="true" />
                    {(
                      [
                        { id: "all", label: tx("All", "全部", "全部") },
                        { id: "floor", label: tx("Floor", "底层", "底層") },
                        { id: "stacked", label: tx("Upper", "上层", "上層") },
                      ] as const
                    ).map((lf) => (
                      <button
                        key={lf.id}
                        type="button"
                        aria-pressed={layerFilter === lf.id}
                        onClick={() => setLayerFilter(lf.id)}
                        className={`rounded-md px-2 py-1 text-xs font-medium transition-colors max-sm:min-h-9 max-sm:flex-1 ${
                          layerFilter === lf.id
                            ? "bg-raised text-ink"
                            : "text-muted hover:text-ink"
                        }`}
                      >
                        {lf.label}
                      </button>
                    ))}
                  </div>
                </div>
              }
            >
              {/* Outside-Edge SKU Legend (never occludes cargo) */}
              {skuLegend.length > 0 && (
                <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-secondary">
                  {skuLegend.map((sku) => (
                    <span key={sku.item_id} className="inline-flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 rounded-sm border border-plot"
                        style={{ backgroundColor: sku.cadColor }}
                        aria-hidden="true"
                      />
                      <span className="font-mono text-ink">{sku.item_id}</span>
                      <span className="text-muted">×{sku.count}</span>
                    </span>
                  ))}
                </div>
              )}

              <div
                id={`${viewTabId}-panel`}
                role="tabpanel"
                tabIndex={0}
                aria-labelledby={`${viewTabId}-${viewTab}`}
                className="min-w-0 max-w-full space-y-3 overflow-x-auto"
              >
              {(viewTab === "iso" || viewTab === "split") && (
                <IsometricContainerSvg
                  plan={plan}
                  layerFilter={layerFilter}
                  selectedBoxId={selectedBoxId}
                  activeStep={activeStep}
                  cadColorMap={cadColorMap}
                  onSelectBox={setSelectedBoxId}
                />
              )}
              {(viewTab === "slices" || viewTab === "split") && (
                <OrthographicSlicesSvg
                  plan={plan}
                  layerFilter={layerFilter}
                  selectedBoxId={selectedBoxId}
                  activeStep={activeStep}
                  cadColorMap={cadColorMap}
                  onSelectBox={setSelectedBoxId}
                />
              )}
            </div>

            {/* Topological Loading Sequence Strip */}
            {plan.loading_steps.length > 0 && (
              <div className="mt-4 border-t border-divider pt-3">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-secondary">
                    {tx(
                      `Topological Loading Sequence (${plan.loading_steps.length} steps, ${plan.summary.support_violation_count} gravity violations)`,
                      `拓扑装载步序（${plan.loading_steps.length} 步，${plan.summary.support_violation_count} 处重力违规）`, undefined,
                      `搬入順（${plan.loading_steps.length} 工程、支持違反 ${plan.summary.support_violation_count} 件）`,
                      `Secuencia de carga (${plan.loading_steps.length} pasos, ${plan.summary.support_violation_count} fallos de apoyo)`
                    )}
                  </span>
                  {activeStep !== null && (
                    <button
                      type="button"
                      onClick={() => setActiveStep(null)}
                      className="text-xs font-medium text-accent underline"
                    >
                      {tx("Show all steps", "显示全部步序")}
                    </button>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  {plan.loading_steps.map((step) => {
                    const isAct = activeStep === step.step_number;
                    const cadColor = cadColorMap[step.item_id] ?? getCadCargoColor(step.item_id);
                    return (
                      <button
                        key={step.step_number}
                        type="button"
                        aria-pressed={isAct}
                        onClick={() => setActiveStep(isAct ? null : step.step_number)}
                        className={`inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs transition-colors ${
                          isAct
                            ? "border-accent bg-raised text-ink"
                            : "border-divider bg-field text-secondary hover:border-control-line"
                        }`}
                      >
                        <span
                          className="h-2.5 w-2.5 rounded-sm"
                          style={{ backgroundColor: cadColor }}
                          aria-hidden="true"
                        />
                        <span className="font-mono font-semibold text-ink">
                          #{step.step_number}
                        </span>
                        <span className="font-mono">{step.item_id}</span>
                        <span className="cc-num text-muted">
                          ×{step.count} ({step.zone_x === "front" ? tx("Front", "前") : step.zone_x === "middle" ? tx("Middle", "中", "中", "中央", "Centro") : tx("Rear", "后", "後")}/{step.layer === "floor" ? tx("Floor", "底层", "底層") : tx("Upper", "上层", "上層")})
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </Panel>

          {/* Right 28% (min 260px): Keyboard Box Inspector + CoG Axle Balance & Safety Checks */}
          <div className="flex flex-col gap-4">
            <Panel
              title={tx("Cargo Box Inspector", "单箱检查器")}
              subtitle={tx("Keyboard-accessible box lookup synced with blueprint.", "键盘可选具体箱号，与蓝图点击联动。")}
            >
              <div className="space-y-3">
                <div>
                  <label htmlFor={boxPickerId} className="mb-1.5 block text-xs font-medium text-secondary">
                    {tx("Select Placed Box", "选择已装载箱号")}
                  </label>
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <select
                      id={boxPickerId}
                      value={selectedBoxId ?? ""}
                      onChange={(e) => setSelectedBoxId(e.target.value || null)}
                      className="cc-control min-w-0 flex-1 font-mono"
                    >
                      <option value="">
                        {tx(
                          `— All ${plan.placements.length} placed boxes —`,
                          `— 共 ${plan.placements.length} 件货箱 —`,
                          `— 共 ${plan.placements.length} 件貨箱 —`,
                          `— 配置済み全 ${plan.placements.length} 箱 —`,
                          `— Todas las cajas (${plan.placements.length}) —`
                        )}
                      </option>
                      {plan.placements.map((b) => (
                        <option key={b.box_id} value={b.box_id}>
                          {b.box_id}
                        </option>
                      ))}
                    </select>
                    {selectedBoxId && (
                      <button
                        type="button"
                        onClick={() => setSelectedBoxId(null)}
                        className="cc-btn-secondary shrink-0 !px-2.5"
                      >
                        {tx("Clear", "清除", "清除")}
                      </button>
                    )}
                  </div>
                </div>

                {selectedBox ? (
                  <div className="cc-num space-y-2 rounded-lg border border-accent bg-field p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-ink">
                        {selectedBox.box_id}
                      </span>
                      <span className="inline-flex items-center gap-2 text-muted">
                        <span
                          title={`Original SKU swatch: ${selectedBox.color}`}
                          className="h-2.5 w-2.5 rounded-sm border border-control-line"
                          style={{ backgroundColor: selectedBox.color }}
                        />
                        {tx(`Step #${selectedBox.step_number}`, `第 ${selectedBox.step_number} 步`, `第 ${selectedBox.step_number} 步`,
          `工程 ${selectedBox.step_number}`,
          `Paso ${selectedBox.step_number}`)}
                      </span>
                    </div>
                    <div className="font-medium text-secondary">{selectedBox.name}</div>
                    <dl className="grid grid-cols-2 gap-x-2 gap-y-1.5 border-t border-divider pt-2">
                      <div>
                        <dt className="text-muted">{tx("Coords (cm)", "坐标 (cm)", "座標 (cm)")}</dt>
                        <dd className="font-mono text-ink">
                          ({selectedBox.x}, {selectedBox.y}, {selectedBox.z})
                        </dd>
                      </div>
                      <div>
                        <dt className="text-muted">{tx("Size (cm)", "尺寸 (cm)", "尺寸 (cm)")}</dt>
                        <dd className="font-mono text-ink">
                          {selectedBox.l}×{selectedBox.w}×{selectedBox.h}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-muted">{tx("Weight / Layer", "重量 / 层级", "重量 / 層級")}</dt>
                        <dd className="font-mono text-ink">
                          {selectedBox.weight_kg} kg · L{selectedBox.stack_layer}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-muted">{tx("Flags", "约束属性", "約束屬性")}</dt>
                        <dd className="text-secondary">
                          {selectedBox.rotated
                            ? tx("Rot 90°", "旋转 90°", "旋轉 90°")
                            : tx("0°", "不旋转", "不旋轉")}
                          {selectedBox.fragile ? tx(" · Fragile", " · 易碎", " · 易碎") : ""}
                        </dd>
                      </div>
                      <div className="col-span-2">
                        <dt className="text-muted">{tx("Supported By", "支撑箱体", "支撐箱體")}</dt>
                        <dd className="mt-0.5 break-all font-mono text-secondary">
                          {selectedBox.supported_by.length > 0
                            ? selectedBox.supported_by.join(", ")
                            : tx("Container floor", "箱底地板", "貨櫃地板")}
                        </dd>
                      </div>
                    </dl>
                  </div>
                ) : (
                  <div className="rounded-lg border border-divider bg-field p-3 text-xs leading-5 text-muted">
                    {tx(
                      "Click a box on the blueprint or choose one above to inspect its exact 3D coordinates, support chain, and weight.",
                      "在左侧蓝图点击任意货箱或从上方列表选择箱号，即可查看三维坐标、堆码支撑与重量明细。"
                    )}
                  </div>
                )}
              </div>
            </Panel>

            {/* Always-Visible CoG & Axle Safety Verification */}
            <Panel
              title={tx("CoG & Axle Balance Verification", "重心与轴载安全核验")}
              right={
                <span
                  className={`rounded border px-2 py-0.5 text-xs font-medium ${
                    plan.weight_balance.is_balanced
                      ? "border-success bg-success-bg text-success"
                      : "border-warning bg-warning-bg text-warning"
                  }`}
                >
                  {plan.weight_balance.is_balanced
                    ? tx("Balanced", "平衡")
                    : tx("Review", "需人工复核")}
                </span>
              }
            >
              <div className="cc-num space-y-3 text-xs">
                <div className="rounded-lg border border-divider bg-field px-3 py-2 font-mono text-ink">
                  CoG X:{plan.weight_balance.cog_x_cm} · Y:{plan.weight_balance.cog_y_cm} · Z:
                  {plan.weight_balance.cog_z_cm} cm
                  <div className="mt-0.5 text-muted">
                    ΔX {plan.weight_balance.cog_x_dev_pct}% (±22%) · ΔY{" "}
                    {plan.weight_balance.cog_y_dev_pct}% (±14%)
                  </div>
                </div>

                <div>
                  <div className="mb-1 flex justify-between text-secondary">
                    <span>
                      {tx("Front", "前半")} {plan.weight_balance.front_share_pct.toFixed(1)}%
                    </span>
                    <span>
                      {tx("Rear", "后半")}{" "}
                      {(100 - plan.weight_balance.front_share_pct).toFixed(1)}%
                    </span>
                  </div>
                  <div className="flex h-2 overflow-hidden rounded-lg bg-divider">
                    <div
                      className="bg-accent"
                      style={{ width: `${plan.weight_balance.front_share_pct}%` }}
                    />
                    <div className="flex-1 bg-control-line/40" />
                  </div>
                </div>

                <div>
                  <div className="mb-1 flex justify-between text-secondary">
                    <span>
                      {tx("Left", "左侧")} {plan.weight_balance.left_share_pct.toFixed(1)}%
                    </span>
                    <span>
                      {tx("Right", "右侧")}{" "}
                      {(100 - plan.weight_balance.left_share_pct).toFixed(1)}%
                    </span>
                  </div>
                  <div className="flex h-2 overflow-hidden rounded-lg bg-divider">
                    <div
                      className="bg-accent"
                      style={{ width: `${plan.weight_balance.left_share_pct}%` }}
                    />
                    <div className="flex-1 bg-control-line/40" />
                  </div>
                </div>

                {/* Warnings / Unplaced */}
                <div className="space-y-2 pt-1">
                  {plan.weight_balance.warnings.length === 0 && !plan.summary.has_unplaced ? (
                    <div className="flex items-start gap-2 rounded-lg border border-success bg-success-bg p-2.5 text-xs text-ink">
                      <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" />
                      <span>
                        {tx(
                          "All cargo placed with balanced CoG and zero stacking/ingress violations.",
                          "全部货物均已装载，重心处于允许公差内且零违规。"
                        )}
                      </span>
                    </div>
                  ) : (
                    <>
                      {plan.weight_balance.warnings.map((warn, i) => (
                        <div
                          key={i}
                          className="flex items-start gap-2 rounded-lg border border-warning bg-warning-bg p-2.5 text-xs text-ink"
                        >
                          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
                          <span>{balanceWarning(warn)}</span>
                        </div>
                      ))}
                      {plan.unplaced_items.map((item) => (
                        <div
                          key={`${item.item_id}-${item.reason_code}`}
                          className="flex items-start gap-2 rounded-lg border border-danger bg-danger-bg p-2.5 text-xs text-ink"
                        >
                          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
                          <div>
                            <span className="font-mono font-semibold">{item.item_id}</span> (
                            {item.quantity} {item.package_type}): {item.reason}
                          </div>
                        </div>
                      ))}
                    </>
                  )}
                </div>
              </div>
            </Panel>
          </div>
          </div>
        </div>
      )}

      {/* CTU Code Dunnage & Securing Notes */}
      {plan && plan.dunnage_recommendations.length > 0 && (
        <Panel
          title={tx("CTU Code Dunnage & Securing Notes", "CTU 规范加固与填充建议")}
          subtitle={tx(
            "Automatically detected door-end voids, lateral gaps, and heavy floor securing zones.",
            "自动识别箱门空隙、横向间隙与重货底层加固需求。"
          )}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {plan.dunnage_recommendations.map((rec, idx) => (
              <div
                key={idx}
                className="rounded-lg border border-divider bg-field p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-ink">
                    {cargoLabel(rec.zone)}
                  </span>
                  <span className="rounded border border-warning bg-warning-bg px-2 py-0.5 font-mono text-xs text-warning">
                    {cargoLabel(rec.recommended_material)}
                  </span>
                </div>
                <div className="cc-num mt-1 font-mono text-xs text-muted">
                  {tx("Void", "空隙", "空隙", "空隙", "Hueco")} · {rec.dimensions_cm.l} × {rec.dimensions_cm.w} × {rec.dimensions_cm.h} cm
                </div>
                <p className="mt-1.5 leading-5 text-secondary">{securingNote(rec)}</p>
              </div>
            ))}
          </div>
        </Panel>
      )}

      {/* LCL vs FCL Economic Comparison */}
      {comparison && (
        <Panel
          wrapActions
          title={tx("LCL Consolidation vs FCL Container Economics", "LCL 拼箱 vs FCL 整箱经济对比")}
          subtitle={tx(comparison.disclaimer, "示例海运和 CFS 费率仅供比较，订舱前请核实实时报价。", "範例海運和 CFS 費率僅供比較，訂艙前請核實即時報價。", "運賃・CFS 料金は比較例です。予約前に実際の見積を確認してください。", "Tarifas marítimas y de CFS ilustrativas. Confirme la cotización antes de reservar.")}
          right={
            <div className="cc-num flex flex-wrap gap-2 font-mono text-xs">
              {(["20GP", "40GP", "40HQ"] as const).map((ct) => (
                <span
                  key={ct}
                  className="rounded border border-divider bg-field px-2.5 py-1 text-secondary"
                >
                  {ct} {tx("Breakeven", "平衡点")}:{" "}
                  {comparison.breakeven_wm_thresholds[ct].toFixed(1)} W/M
                </span>
              ))}
            </div>
          }
        >
          <div className="mb-4 flex flex-wrap items-center justify-between gap-4 rounded-lg border border-success bg-success-bg p-3.5 text-xs">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" />
              <div>
                <div className="font-semibold text-ink">
                  <DollarSign className="mr-0.5 inline h-3.5 w-3.5 text-success" aria-hidden="true" />
                  {tx("Recommended Mode: ", "推荐模式：")}
                  {comparison.recommendation.mode} (
                  {formatMoney(comparison.recommendation.estimated_total_usd)})
                </div>
                <div className="mt-0.5 text-secondary">{lang === "en" ? comparison.recommendation.rationale : (
                  <>{comparison.shipment_totals.total_units} {tx("pcs", "件", "件", "個", "uds.")} · {comparison.recommendation.mode} {formatMoney(comparison.recommendation.estimated_total_usd)} / LCL {formatMoney(comparison.lcl_estimate.estimated_total_usd)}</>
                )}</div>
              </div>
            </div>
            <div className="cc-num font-mono text-xs text-ink">
              {tx("Chargeable: ", "计费吨：")}
              {comparison.shipment_totals.chargeable_wm.toFixed(2)} W/M (
              {comparison.shipment_totals.chargeable_basis === "weight_ton"
                ? tx("Weight-driven", "按重计费")
                : tx("Volume-driven", "按体积计费")}
              )
            </div>
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-labelledby={fclCaptionId}
            className="table-wrapper"
          >
            <table className="cc-table cc-num">
              <caption id={fclCaptionId} className="sr-only">
                {tx("LCL vs FCL container cost and 3D packing fit comparison", "拼箱与整箱成本及适配", "併櫃與整櫃成本及適配", "混載・専用費用比較", "Comparación de costes LCL y FCL")}
              </caption>
              <thead>
                <tr>
                  <th scope="col" className="text-left">
                    {tx("Option", "方案")}
                  </th>
                  <th scope="col" className="text-left">
                    {tx("3D Physical Fit", "3D 物理适配")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Vol / Wt Util", "容积 / 载重")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Est. Total (USD)", "预估总价 (USD)")}
                  </th>
                  <th scope="col" className="text-right">
                    USD / CBM
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Savings vs LCL", "较 LCL 节省")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Action", "操作")}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-divider">
                <tr>
                  <th scope="row" className="px-3 py-2.5 text-left font-semibold text-ink">
                    {tx("LCL Consolidation (CFS)", "LCL 拼箱 (CFS)")}
                    {comparison.recommendation.mode === "LCL" && (
                      <span className="ml-2 rounded border border-success bg-success-bg px-1.5 py-0.5 text-xs text-success">
                        {tx("BEST", "推荐", "推薦")}
                      </span>
                    )}
                  </th>
                  <td data-label={tx("3D Physical Fit", "3D 物理适配")} className="px-3 py-2.5 font-mono text-secondary">
                    {comparison.shipment_totals.total_units} {tx("pcs", "件", "件", "個", "uds.")} ·{" "}
                    {comparison.lcl_estimate.chargeable_wm.toFixed(2)} W/M
                  </td>
                  <td data-label={tx("Vol / Wt Util", "容积 / 载重")} className="px-3 py-2.5 text-right text-muted">
                    {tx("Shared box", "拼箱共享")}
                  </td>
                  <td data-label={tx("Est. Total (USD)", "预估总价 (USD)")} className="px-3 py-2.5 text-right font-mono font-semibold text-ink">
                    {formatMoney(comparison.lcl_estimate.estimated_total_usd)}
                  </td>
                  <td data-label="USD / CBM" className="px-3 py-2.5 text-right font-mono text-secondary">
                    {formatMoney(comparison.lcl_estimate.cost_per_cbm_usd)}
                  </td>
                  <td data-label={tx("Savings vs LCL", "较 LCL 节省")} className="px-3 py-2.5 text-right text-muted">
                    {tx("Baseline", "基线")}
                  </td>
                  <td data-label={tx("Action", "操作")} className="px-3 py-2.5 text-right text-xs text-muted">
                    {tx("Reference", "参照")}
                  </td>
                </tr>

                {comparison.fcl_options.map((opt) => {
                  const isRec =
                    comparison.recommendation.mode === opt.container_type ||
                    comparison.recommendation.mode ===
                      `${opt.containers_needed}x${opt.container_type}`;
                  return (
                    <tr
                      key={opt.container_type}
                      className={opt.container_type === containerType ? "bg-raised" : ""}
                    >
                      <th scope="row" className="px-3 py-2.5 text-left font-semibold text-ink">
                        <span className="font-mono">{opt.container_type}</span>{" "}
                        <span className="font-normal text-muted">
                          ({opt.containers_needed ? `${opt.containers_needed}×` : tx("Infeasible", "不可行")})
                        </span>
                        {isRec && (
                          <span className="ml-2 rounded border border-success bg-success-bg px-1.5 py-0.5 text-xs text-success">
                            {tx("BEST", "推荐", "推薦")}
                          </span>
                        )}
                      </th>
                      <td data-label={tx("3D Physical Fit", "3D 物理适配")} className="px-3 py-2.5 text-xs">
                        {opt.fits_single_container ? (
                          <span className="text-success">
                            100% ({opt.placed_units_single}/{opt.requested_units})
                          </span>
                        ) : !opt.feasible_for_cargo_dimensions ? (
                          <span className="text-danger">
                            {tx("Door/Dim Exceeded", "超箱门尺寸")}
                          </span>
                        ) : (
                          <span className="text-warning">
                            {tx("Overflow", "溢出")} ({opt.placed_units_single}/
                            {opt.requested_units})
                          </span>
                        )}
                      </td>
                      <td data-label={tx("Vol / Wt Util", "容积 / 载重")} className="px-3 py-2.5 text-right font-mono text-secondary">
                        {opt.volume_utilization_pct.toFixed(1)}% /{" "}
                        {opt.weight_utilization_pct.toFixed(1)}%
                      </td>
                      <td data-label={tx("Est. Total (USD)", "预估总价 (USD)")} className="px-3 py-2.5 text-right font-mono font-semibold text-ink">
                        {formatMoney(opt.estimated_total_usd)}
                      </td>
                      <td data-label="USD / CBM" className="px-3 py-2.5 text-right font-mono text-secondary">
                        {formatMoney(opt.cost_per_cbm_usd)}
                      </td>
                      <td data-label={tx("Savings vs LCL", "较 LCL 节省")} className="px-3 py-2.5 text-right font-mono">
                        {opt.savings_vs_lcl_usd == null ? (
                          <span className="text-muted">N/A</span>
                        ) : opt.savings_vs_lcl_usd >= 0 ? (
                          <span className="text-success">
                            +{formatMoney(opt.savings_vs_lcl_usd)}
                          </span>
                        ) : (
                          <span className="text-danger">
                            -{formatMoney(Math.abs(opt.savings_vs_lcl_usd))}
                          </span>
                        )}
                      </td>
                      <td data-label={tx("Action", "操作")} className="px-3 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => handleSwitchContainer(opt.container_type)}
                          className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-xs"
                        >
                          {tx(`Inspect ${opt.container_type}`, `查看 ${opt.container_type}`, undefined,
          `${opt.container_type} を確認`,
          `Inspeccionar ${opt.container_type}`)}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {/* Editable Cargo Manifest Table */}
      <Panel
        wrapActions
        title={tx(
          `Editable Cargo Manifest (${items.length} SKUs · ${manifestTotals.units} pcs · ${manifestTotals.cbm.toFixed(2)} CBM · ${manifestTotals.kg.toLocaleString()} kg)`,
          `可编辑货单明细（${items.length} SKU · ${manifestTotals.units} 件 · ${manifestTotals.cbm.toFixed(2)} CBM · ${manifestTotals.kg.toLocaleString()} kg）`, undefined,
          `貨物明細の編集（${items.length} SKU · ${manifestTotals.units} 個 · ${manifestTotals.cbm.toFixed(2)} CBM · ${manifestTotals.kg.toLocaleString()} kg）`,
          `Editar manifiesto (${items.length} SKU · ${manifestTotals.units} uds. · ${manifestTotals.cbm.toFixed(2)} CBM · ${manifestTotals.kg.toLocaleString()} kg)`
        )}
        subtitle={tx(
          "Edit dimensions (cm), unit weight (kg), stacking, fragility, rotation, or priority, then click Apply Changes.",
          "修改尺寸 (cm)、单重 (kg)、可堆码/易碎/旋转或优先级后，点击「应用并重算」。"
        )}
        right={
          <div className="flex flex-wrap items-center gap-2 max-sm:*:flex-auto">
            <button type="button" onClick={handleAddRow} className="cc-btn-secondary">
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {tx("Add Cargo SKU", "新增货物 SKU")}
            </button>
            <button
              type="button"
              onClick={() => void runConsolidation(items, containerType, strategy, clearanceCm)}
              disabled={loadingPlan || items.length === 0}
              className="cc-btn-primary"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingPlan ? "animate-spin" : ""}`} aria-hidden="true" />
              {tx("Apply Changes", "应用并重算")}
            </button>
          </div>
        }
      >
        {loadingPresets ? (
          <div className="py-8 text-center text-xs text-muted">
            {tx("Loading synthetic consolidation presets…", "正在加载合成拼箱货单预设…")}
          </div>
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby={manifestCaptionId}
            className="table-wrapper"
          >
            <table className="cc-table cc-num lcl-manifest">
              <caption id={manifestCaptionId} className="sr-only">
                {tx("Editable LCL cargo items list with dimensions, weight, and stacking constraints", "可编辑货物清单", "可編輯貨物清單", "貨物明細の編集", "Editar manifiesto")}
              </caption>
              <thead>
                <tr>
                  <th scope="col" className="text-left">
                    <Package className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
                    SKU ID
                  </th>
                  <th scope="col" className="text-left">
                    {tx("Commodity", "品名")}
                  </th>
                  <th scope="col" className="text-left">
                    {tx("Pkg", "包装")}
                  </th>
                  <th scope="col" className="text-left">
                    L×W×H (cm)
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Qty", "件数")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Unit kg", "单重 kg")}
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Layers", "限层")}
                  </th>
                  <th scope="col" className="text-left">
                    {tx("Constraints", "约束")}
                  </th>
                  <th scope="col" className="text-left">
                    POD / Prio
                  </th>
                  <th scope="col" className="text-right">
                    {tx("Del", "删")}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-divider text-xs">
                {items.map((item, idx) => (
                  <tr key={`${item.item_id}-${idx}`}>
                    <th scope="row" className="px-2.5 py-2 font-mono">
                      <div className="flex items-center gap-2">
                        <span
                          title={`CAD: ${cadColorMap[item.item_id] ?? ""} · Raw: ${item.color ?? "auto"}`}
                          className="h-2.5 w-2.5 shrink-0 rounded-sm border border-control-line"
                          style={{
                            backgroundColor:
                              cadColorMap[item.item_id] ??
                              item.color ??
                              DEFAULT_ITEM_COLORS[idx % DEFAULT_ITEM_COLORS.length],
                          }}
                        />
                        <input
                          aria-label={`${tx("SKU ID row", "货号", "貨號", "SKU 行", "Fila SKU")} ${idx + 1}`}
                          type="text"
                          value={item.item_id}
                          onChange={(e) => updateItemField(idx, "item_id", e.target.value)}
                          className="cc-control w-24 !min-h-[2rem] !px-2 font-mono !text-xs"
                        />
                      </div>
                    </th>
                    <td data-label={tx("Commodity", "品名")} className="px-2.5 py-2">
                      <input
                        aria-label={`${tx("Commodity name row", "品名", "品名", "品名行", "Mercancía")} ${idx + 1}`}
                        type="text"
                        value={item.name}
                        onChange={(e) => updateItemField(idx, "name", e.target.value)}
                        className="cc-control w-40 !min-h-[2rem] !px-2 !text-xs"
                      />
                    </td>
                    <td data-label={tx("Pkg", "包装")} className="px-2.5 py-2">
                      <select
                        aria-label={`${tx("Package type row", "包装", "包裝", "梱包行", "Bulto")} ${idx + 1}`}
                        value={item.package_type}
                        onChange={(e) =>
                          updateItemField(idx, "package_type", e.target.value as LclPackageType)
                        }
                        className="cc-control !min-h-[2rem] !px-2 !pr-6 font-mono !text-xs"
                      >
                        <option value="PLT">PLT</option>
                        <option value="CTN">CTN</option>
                        <option value="W/C">W/C</option>
                        <option value="PKG">PKG</option>
                      </select>
                    </td>
                    <td data-label="L×W×H (cm)" className="px-2.5 py-2">
                      <div className="flex items-center gap-1 font-mono">
                        <input
                          aria-label={`${tx("Length cm row", "长 cm", "長 cm", "長さ cm", "Largo cm")} ${idx + 1}`}
                          type="number"
                          min={1}
                          value={item.length_cm}
                          onChange={(e) =>
                            updateItemField(idx, "length_cm", Number(e.target.value) || 0)
                          }
                          className="cc-control w-14 !min-h-[2rem] !px-1.5 text-center !text-xs"
                        />
                        <span className="text-muted">×</span>
                        <input
                          aria-label={`${tx("Width cm row", "宽 cm", "寬 cm", "幅 cm", "Ancho cm")} ${idx + 1}`}
                          type="number"
                          min={1}
                          value={item.width_cm}
                          onChange={(e) =>
                            updateItemField(idx, "width_cm", Number(e.target.value) || 0)
                          }
                          className="cc-control w-14 !min-h-[2rem] !px-1.5 text-center !text-xs"
                        />
                        <span className="text-muted">×</span>
                        <input
                          aria-label={`${tx("Height cm row", "高 cm", "高 cm", "高さ cm", "Alto cm")} ${idx + 1}`}
                          type="number"
                          min={1}
                          value={item.height_cm}
                          onChange={(e) =>
                            updateItemField(idx, "height_cm", Number(e.target.value) || 0)
                          }
                          className="cc-control w-14 !min-h-[2rem] !px-1.5 text-center !text-xs"
                        />
                      </div>
                    </td>
                    <td data-label={tx("Qty", "件数")} className="px-2.5 py-2 text-right">
                      <input
                        aria-label={`${tx("Quantity row", "数量", "數量", "数量行", "Cantidad")} ${idx + 1}`}
                        type="number"
                        min={1}
                        max={500}
                        value={item.quantity}
                        onChange={(e) =>
                          updateItemField(
                            idx,
                            "quantity",
                            Math.max(1, Math.floor(Number(e.target.value) || 1))
                          )
                        }
                        className="cc-control w-14 !min-h-[2rem] !px-1.5 text-center font-mono !text-xs"
                      />
                    </td>
                    <td data-label={tx("Unit kg", "单重 kg")} className="px-2.5 py-2 text-right">
                      <input
                        aria-label={`${tx("Unit weight kg row", "单重 kg", "單重 kg", "単重 kg", "Peso kg")} ${idx + 1}`}
                        type="number"
                        min={0.1}
                        step={0.5}
                        value={item.unit_weight_kg}
                        onChange={(e) =>
                          updateItemField(idx, "unit_weight_kg", Number(e.target.value) || 0)
                        }
                        className="cc-control w-16 !min-h-[2rem] !px-1.5 text-center font-mono !text-xs"
                      />
                    </td>
                    <td data-label={tx("Layers", "限层")} className="px-2.5 py-2 text-right">
                      <input
                        aria-label={`${tx("Max stack layers row", "最大层数", "最大層數", "最大段数", "Niveles máximos")} ${idx + 1}`}
                        type="number"
                        min={1}
                        max={12}
                        disabled={!item.stackable}
                        value={item.max_stack_layers}
                        onChange={(e) =>
                          updateItemField(
                            idx,
                            "max_stack_layers",
                            Math.max(1, Math.min(12, Math.floor(Number(e.target.value) || 1)))
                          )
                        }
                        className="cc-control w-12 !min-h-[2rem] !px-1.5 text-center font-mono !text-xs"
                      />
                    </td>
                    <td data-label={tx("Constraints", "约束")} className="px-2.5 py-2">
                      <div className="flex flex-wrap items-center gap-2 text-xs text-secondary">
                        <label className="inline-flex items-center gap-1">
                          <input
                            type="checkbox"
                            checked={item.stackable}
                            onChange={(e) => updateItemField(idx, "stackable", e.target.checked)}
                            className="accent-accent"
                          />
                          {tx("Stack", "堆码")}
                        </label>
                        <label className="inline-flex items-center gap-1">
                          <input
                            type="checkbox"
                            checked={item.fragile}
                            onChange={(e) => updateItemField(idx, "fragile", e.target.checked)}
                            className="accent-warning"
                          />
                          {tx("Fragile", "易碎")}
                        </label>
                        <label className="inline-flex items-center gap-1">
                          <input
                            type="checkbox"
                            checked={item.allow_rotation}
                            onChange={(e) =>
                              updateItemField(idx, "allow_rotation", e.target.checked)
                            }
                            className="accent-accent"
                          />
                          {tx("Rot", "旋转")}
                        </label>
                      </div>
                    </td>
                    <td data-label="POD / Prio" className="px-2.5 py-2">
                      <div className="flex items-center gap-1 font-mono">
                        <input
                          aria-label={`${tx("Destination port row", "目的港", "目的港", "仕向港", "Destino")} ${idx + 1}`}
                          type="text"
                          value={item.destination_port}
                          onChange={(e) =>
                            updateItemField(idx, "destination_port", e.target.value.toUpperCase())
                          }
                          className="cc-control w-16 !min-h-[2rem] !px-1.5 text-center !text-xs"
                        />
                        <select
                          aria-label={`${tx("Priority row", "优先级", "優先級", "優先度", "Prioridad")} ${idx + 1}`}
                          value={item.priority}
                          onChange={(e) => updateItemField(idx, "priority", Number(e.target.value))}
                          className="cc-control !min-h-[2rem] !px-1.5 !pr-5 !text-xs"
                        >
                          {[1, 2, 3, 4, 5].map((p) => (
                            <option key={p} value={p}>
                              P{p}
                            </option>
                          ))}
                        </select>
                      </div>
                    </td>
                    <td data-label={tx("Del", "删")} className="px-2.5 py-2 text-right">
                      <button
                        type="button"
                        aria-label={`${tx("Delete SKU", "删除货号", "刪除貨號", "SKU 削除", "Borrar SKU")} ${item.item_id}`}
                        onClick={() => handleDeleteRow(idx)}
                        className="rounded-lg p-1.5 text-muted transition-colors hover:bg-danger-bg hover:text-danger"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}

export default LclConsolidationStudio;
