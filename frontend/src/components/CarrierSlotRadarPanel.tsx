import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  CheckCircle2,
  ClipboardCheck,
  Compass,
  Info,
  Layers,
  Radar,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  UserCheck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { NavigateOptions } from "../App";
import { toTraditionalZh, useI18n } from "../i18n";
import {
  CHART_AXIS_TICK,
  CHART_COLORS,
  CHART_TOOLTIP_STYLE,
} from "./chartTheme";
import { ApprovalBadge, Panel } from "./ui";

// =============================================================================
// TypeScript Contracts (Aligned with src/api/radar_routes.py)
// =============================================================================

type SlotStatus = "SOLD_OUT" | "LOW_STOCK" | "AVAILABLE" | "UNKNOWN_AVAILABLE" | "CANCELLED";
type AlertSeverity = "critical" | "high" | "medium" | "info";

interface WorkflowStep {
  step_number: number;
  step_id: string;
  name: string;
  name_zh: string;
  phase: string;
  primary_owner: string;
  summary: string;
  summary_zh: string;
  input_documents: string[];
  chain_copilot_modules: string[];
  automated_actions: string[];
  human_approval_boundary: string;
}

interface FreightWorkflowResponse {
  workflow_version: string;
  total_steps: number;
  lane_context: string;
  lcl_customs_gate_rule: string;
  approval_governance_note: string;
  steps: WorkflowStep[];
}

interface ScenarioOption {
  option_id: string;
  label: string;
  label_zh: string;
  action_code: string;
  recommended: boolean;
  estimated_cost_usd: number;
  cost_delta_vs_baseline_usd: number;
  incremental_surcharge_usd: number;
  transit_delta_days: number;
  expected_fulfillment_pct: number;
  expected_margin_pct: number;
  cvar95_risk_usd: number;
  approval_level: string;
  pros: string[];
  cons: string[];
}

interface HumanApprovalItem {
  approval_id: string;
  role: string;
  decision_item: string;
  threshold_or_trigger: string;
  why_human_required: string;
  cannot_auto_execute: boolean;
}

interface DemoScenario {
  scenario_id: string;
  code: string;
  title: string;
  title_zh: string;
  category: string;
  lane: string;
  workflow_steps_triggered: number[];
  chain_copilot_modules: string[];
  is_illustrative_case: boolean;
  audit_grounding: string;
  what_happened: {
    headline: string;
    headline_zh: string;
    summary: string;
    trigger_source: string;
    lane: string;
    affected_volume: string;
    baseline_impact: string;
  };
  options: ScenarioOption[];
  why_recommended: {
    recommended_option_id: string;
    recommended_option_label: string;
    rationale_points: string[];
    evidence_metrics: Record<string, string | number>;
  };
  risks_borne: string[];
  human_approvals: HumanApprovalItem[];
}

interface RadarSailingRow {
  sailing_key: string;
  carrier_code: string;
  carrier_name: string;
  service_loop: string;
  vessel: string;
  voyage: string;
  origin: string;
  destination: string;
  lane: string;
  etd: string;
  eta: string;
  equipment_type: string;
  remaining_teu: number | null;
  required_teu: number;
  rate_usd: number | null;
  rate_type: string;
  transit_days: number;
  reliability_score: number;
  previous_status: SlotStatus | "NEW";
  slot_status: SlotStatus;
  captured_at: string;
}

interface RadarAlert {
  alert_id: string;
  sailing_key: string;
  carrier_code: string;
  carrier_name: string;
  vessel: string;
  voyage: string;
  lane: string;
  etd: string;
  eta: string;
  equipment_type: string;
  previous_status: SlotStatus | "NEW";
  current_status: SlotStatus;
  previous_teu: number | null;
  current_teu: number | null;
  required_teu: number;
  rate_usd: number | null;
  transition_type: string;
  severity: AlertSeverity;
  reason: string;
  suppressed_by_cooldown: boolean;
  channels_routed: string[];
  sound_silenced: boolean;
  recommended_next_step: string;
  evaluated_at: string;
}

interface AlternativeCarrier {
  carrier_code: string;
  carrier_name: string;
  service_loop: string;
  vessel: string;
  voyage: string;
  lane: string;
  etd: string;
  eta: string;
  equipment_type: string;
  remaining_teu: number | null;
  rate_usd: number | null;
  rate_type: string;
  rate_delta_vs_benchmark_usd: number | null;
  transit_days: number;
  reliability_score: number;
  composite_score: number;
  coverage_ratio: number;
  approval_tier: string;
  rationale: string;
}

interface ReleaseTrendPoint {
  hour_utc8: number;
  observations: number;
  release_hits: number;
  hit_rate_pct: number;
}

interface RadarFeedResponse {
  schema_version: string;
  data_provenance: string;
  read_only_monitoring: boolean;
  auto_booking_enabled: boolean;
  evaluated_at: string;
  lane: string;
  selected_lane?: string;
  available_lanes?: string[];
  summary: {
    total_snapshots_received: number;
    monitored_sailings: number;
    filtered_out: number;
    pruned_expired_states: number;
    available_sailings: number;
    low_stock_sailings: number;
    sold_out_sailings: number;
    active_alerts: number;
    suppressed_by_cooldown: number;
    sound_silenced: boolean;
  };
  sailings: RadarSailingRow[];
  alerts: RadarAlert[];
  alternative_carriers: AlternativeCarrier[];
  release_window_trends?: ReleaseTrendPoint[];
  extension_contract?: {
    schema_version: string;
    ingest_endpoint: string;
    security_guarantees: string[];
  };
}

// =============================================================================
// Embedded Fallback Preview Data (used only if /api/v1/freight/* is unmounted)
// =============================================================================

const FALLBACK_WORKFLOW: FreightWorkflowResponse = {
  workflow_version: "v2.6",
  total_steps: 10,
  lane_context: "Tianjin Xingang (CNTXG) -> Europe (DEHAM / NLRTM) Export LCL/FCL",
  lcl_customs_gate_rule:
    "Master Manifest -> Verify Receipt & Link House Manifests -> Clear All House Bills -> Terminal Gate-In (Auto Arrival Report) -> Full-Container Release -> Vessel Loading",
  approval_governance_note:
    "Illustrative Tianjin-Europe LCL approval tiers adapted from SOP-02: <= $35/order Auto, $35-$150/order Supervisor, > $150/order Operations Manager; all carrier bookings remain human-executed.",
  steps: [
    {
      step_number: 1,
      step_id: "customer_inquiry",
      name: "Customer Inquiry",
      name_zh: "客户询盘",
      phase: "Pre-Booking",
      primary_owner: "Sales / Account Manager",
      summary: "Capture shipper lane, Incoterms, CBM, gross weight, and target delivery window.",
      summary_zh: "收集客户航线、贸易条款、体积/毛重与期望交期。",
      input_documents: ["Shipper Inquiry / RFQ", "Preliminary Packing List", "Target ETD"],
      chain_copilot_modules: ["Copilot"],
      automated_actions: ["Normalize ports to UN/LOCODE and validate equipment type."],
      human_approval_boundary: "Sales confirms credit standing and cargo acceptability.",
    },
    {
      step_number: 2,
      step_id: "quotation_pricing",
      name: "Quotation & Pricing",
      name_zh: "报价与核价",
      phase: "Pre-Booking",
      primary_owner: "Pricing Desk / Sales",
      summary: "Compare contract vs spot carrier buying rates and local surcharges before quoting.",
      summary_zh: "核对合约/现货运价、杂费及毛利率底线。",
      input_documents: ["Carrier Rate Card", "Local Tariff", "Margin Policy"],
      chain_copilot_modules: ["Radar", "Copilot"],
      automated_actions: ["Pull benchmark rate bands from Carrier Slot Radar."],
      human_approval_boundary: "Pricing Manager approves below-floor margin quotes.",
    },
    {
      step_number: 3,
      step_id: "booking_confirmation",
      name: "Booking Confirmation",
      name_zh: "订舱确认",
      phase: "Pre-Booking",
      primary_owner: "CS / Ocean OP",
      summary: "Convert accepted quote into official booking order with SI/VGM/CY cut-offs.",
      summary_zh: "生成正式托书并锁定截单、截关、截港时间。",
      input_documents: ["Booking Note (S/O)", "Invoice & Packing List", "Cut-Off Calendar"],
      chain_copilot_modules: ["Copilot"],
      automated_actions: ["Validate mandatory fields and schedule intraday milestones."],
      human_approval_boundary: "CS/OP submits official booking on carrier portal.",
    },
    {
      step_number: 4,
      step_id: "carrier_capacity_check",
      name: "Carrier Capacity Check",
      name_zh: "承运人放舱与舱位核查",
      phase: "Execution & Consolidation",
      primary_owner: "Ocean OP / Space Control",
      summary: "Monitor carrier slot windows, TEU transitions, blank sailings, and alternate carriers.",
      summary_zh: "实时监控放舱跃迁、停航预警与备选承运人运力。",
      input_documents: ["Carrier Slot Snapshots", "Weekly Allocation Cap", "30-Day Release Trends"],
      chain_copilot_modules: ["Radar"],
      automated_actions: ["Detect SOLD_OUT -> AVAILABLE / LOW_STOCK transitions with cooldown dedup."],
      human_approval_boundary: "Read-only monitoring: auto-booking strictly disabled.",
    },
    {
      step_number: 5,
      step_id: "cargo_consolidation",
      name: "Cargo Consolidation",
      name_zh: "拼箱集货与舱单配载",
      phase: "Execution & Consolidation",
      primary_owner: "CFS Warehouse / Customs Broker",
      summary: "Consolidate LCL cargo, verify Master Manifest receipt before linking House Manifests, and clear all bills prior to gate-in.",
      summary_zh: "拼箱装柜并按主舱单→小票Link→全票申报→集港运抵→整箱放行顺序执行。",
      input_documents: ["CFS Load Plan", "Master & House Manifests", "Gate-In Receipt"],
      chain_copilot_modules: ["LCL"],
      automated_actions: ["Optimize container CBM packing and flag pre-gate manifest mismatches."],
      human_approval_boundary: "Customs broker files declarations; Supervisor approves splits/rollovers.",
    },
    {
      step_number: 6,
      step_id: "risk_prediction",
      name: "Risk Prediction",
      name_zh: "履约延误风险预测",
      phase: "Intelligence & Optimization",
      primary_owner: "Risk Analytics / Control Tower",
      summary: "Score pre-cutoff orders with calibrated XGBoost delay probability and Actionable/Contextual SHAP.",
      summary_zh: "输出校准延误概率与可控/环境 SHAP 风险归因。",
      input_documents: ["Pre-Cutoff Order Features", "Calibrated XGBoost Bundle"],
      chain_copilot_modules: ["XGBoost+SHAP"],
      automated_actions: ["Assign Low/Medium/High risk tier with associational caveats."],
      human_approval_boundary: "Advisory risk score only; operators verify VIP context.",
    },
    {
      step_number: 7,
      step_id: "exception_management",
      name: "Exception Management",
      name_zh: "异常响应与处置",
      phase: "Intelligence & Optimization",
      primary_owner: "Exception Desk / Ocean OP",
      summary: "Triage slot rollovers, blank sailings, inspections, and surges into Actions A-F.",
      summary_zh: "对爆舱、停航、查验与激增进行异常分级并匹配 SOP 处置动作。",
      input_documents: ["Radar Transition Alerts", "Customs Notices", "SOP-02 Playbook"],
      chain_copilot_modules: ["Radar", "LCL", "Copilot"],
      automated_actions: ["Retrieve SOP clauses via Hybrid RAG and structure candidate actions."],
      human_approval_boundary: "CS notifies shippers and obtains surcharge authorization.",
    },
    {
      step_number: 8,
      step_id: "optimization",
      name: "Optimization",
      name_zh: "约束优化与鲁棒缓冲",
      phase: "Intelligence & Optimization",
      primary_owner: "Operations Research / Planning",
      summary: "Solve daily OR-Tools CP-SAT remediation under slot, CBM, air kg, budget, and approval caps.",
      summary_zh: "在舱位、空运计费重、日预算与审批上限约束下联合求解最优补救方案。",
      input_documents: ["At-Risk Order Batch", "Pool Caps & Rates", "Stage-1 MILP / CVaR95"],
      chain_copilot_modules: ["CP-SAT+CVaR"],
      automated_actions: ["Quantify cost, fulfillment, net margin, and CVaR95 across options."],
      human_approval_boundary: "Solver cannot override budget caps or commit capital autonomously.",
    },
    {
      step_number: 9,
      step_id: "human_approval",
      name: "Human Approval",
      name_zh: "人工复核与分级审批",
      phase: "Governance & Review",
      primary_owner: "Supervisor / Branch Manager",
      summary: "Review 5-part decision packet and sign off on carrier switches, spot purchases, or sea-to-air.",
      summary_zh: "基于 5 段式决策卡执行分级人工审批门禁。",
      input_documents: ["5-Part Decision Packet", "SOP-02 Approval Matrix", "Customer Consent"],
      chain_copilot_modules: ["Copilot", "CP-SAT+CVaR"],
      automated_actions: ["Log approver identity, timestamp, and risk disclosures."],
      human_approval_boundary: "Mandatory human sign-off for Spot, Air, and carrier changes.",
    },
    {
      step_number: 10,
      step_id: "post_shipment_review",
      name: "Post-Shipment Review",
      name_zh: "出运复盘与审计追踪",
      phase: "Governance & Review",
      primary_owner: "Operations Analytics / QA",
      summary: "Reconcile actual cost, fulfillment, carrier reliability, and preserve negative audit findings.",
      summary_zh: "复盘成本、履约率与船司准班率，如实留存负面发现。",
      input_documents: ["Carrier Invoice Ledger", "Actual ATA / POD", "Frozen Audit Logs"],
      chain_copilot_modules: ["Radar", "XGBoost+SHAP", "CP-SAT+CVaR"],
      automated_actions: ["Update 30-day release window trends and carrier scores."],
      human_approval_boundary: "Leadership approves quarterly allocation and SOP threshold changes.",
    },
  ],
};

const FALLBACK_SCENARIOS: DemoScenario[] = [
  {
    scenario_id: "scenario_01_capacity_shortage",
    code: "SCENARIO-01",
    title: "Capacity Shortage — Tianjin to Hamburg Slot Depletion",
    title_zh: "舱位不足（天津新港 → 汉堡爆舱预警）",
    category: "capacity_shortage",
    lane: "CNTXG -> DEHAM",
    workflow_steps_triggered: [4, 6, 7, 8, 9],
    chain_copilot_modules: ["Radar", "XGBoost+SHAP", "CP-SAT+CVaR", "Copilot"],
    is_illustrative_case: true,
    audit_grounding:
      "Grounded in V2.5 isolated retrospective audit (slot_reduction -50%, 147 test days): unmitigated fulfillment drops to 43.07% (-15.89% margin) vs 95.44% (+2.46% margin) with proactive reallocation.",
    what_happened: {
      headline: "Primary carrier OCEAN-ALPHA dropped from 6 TEU to SOLD_OUT 72 hours before cut-off.",
      headline_zh: "主船司 OCEAN-ALPHA 截港前 72 小时余舱由 6 TEU 骤降至 0（SOLD_OUT）。",
      summary:
        "Slot Radar detected SOLD_OUT depletion on OCEAN-ALPHA (648W) exposing 6 high-risk orders (4 FEU equivalent). OCEAN-BETA opened 7 TEU (+$210/FEU, +1d ETD) while OCEAN-GAMMA offers 4 TEU spot (+$670/FEU).",
      trigger_source: "Carrier Slot Radar (SLOT_DEPLETED) + XGBoost High-Risk Triage",
      lane: "CNTXG -> DEHAM",
      affected_volume: "6 priority shipments (4 FEU / 22.8 CBM)",
      baseline_impact: "Unmitigated rollover risks 43.07% fulfillment and -15.89% margin.",
    },
    options: [
      {
        option_id: "opt_switch_carrier",
        label: "Option B: Switch to Alternate Carrier (OCEAN-BETA)",
        label_zh: "方案 B：更换至备选船司 OCEAN-BETA（推荐）",
        action_code: "B",
        recommended: true,
        estimated_cost_usd: 20591.27,
        cost_delta_vs_baseline_usd: -3872.16,
        incremental_surcharge_usd: 840,
        transit_delta_days: 1,
        expected_fulfillment_pct: 95.44,
        expected_margin_pct: 2.46,
        cvar95_risk_usd: 74674.32,
        approval_level: "Supervisor",
        pros: ["7 TEU covers 100% of need with 91% reliability.", "69% cheaper than spot ocean."],
        cons: ["+1 day ETD shift requires S/O re-issuance."],
      },
      {
        option_id: "opt_buy_spot_slots",
        label: "Option C: Purchase Spot Ocean Slots (OCEAN-GAMMA)",
        label_zh: "方案 C：采购现货舱位 OCEAN-GAMMA",
        action_code: "C",
        recommended: false,
        estimated_cost_usd: 21894.99,
        cost_delta_vs_baseline_usd: -2568.44,
        incremental_surcharge_usd: 2680,
        transit_delta_days: 0,
        expected_fulfillment_pct: 93.8,
        expected_margin_pct: -0.85,
        cvar95_risk_usd: 79735.72,
        approval_level: "Operations Manager",
        pros: ["Zero ETD slip for VIP accounts."],
        cons: ["+$670/FEU spot premium pushes margin negative without co-pay."],
      },
      {
        option_id: "opt_defer_next_sailing",
        label: "Option D: Defer to Next Weekly Sailing (OCEAN-DELTA)",
        label_zh: "方案 D：顺延至下一周船期 OCEAN-DELTA",
        action_code: "D",
        recommended: false,
        estimated_cost_usd: 22258.16,
        cost_delta_vs_baseline_usd: -2205.27,
        incremental_surcharge_usd: -360,
        transit_delta_days: 7,
        expected_fulfillment_pct: 72.89,
        expected_margin_pct: -5.44,
        cvar95_risk_usd: 81063.45,
        approval_level: "Auto",
        pros: ["Lowest direct freight buying rate."],
        cons: ["+7 day delay breaches priority SLAs."],
      },
      {
        option_id: "opt_no_remediation",
        label: "Baseline A: No Remediation",
        label_zh: "基线 A：不补救（被动甩柜）",
        action_code: "A_NONE",
        recommended: false,
        estimated_cost_usd: 24463.43,
        cost_delta_vs_baseline_usd: 0,
        incremental_surcharge_usd: 0,
        transit_delta_days: 14,
        expected_fulfillment_pct: 43.07,
        expected_margin_pct: -15.89,
        cvar95_risk_usd: 91338.02,
        approval_level: "Auto",
        pros: ["No immediate rework."],
        cons: ["56.93% unfulfilled ratio and $91,338 CVaR95 tail risk."],
      },
    ],
    why_recommended: {
      recommended_option_id: "opt_switch_carrier",
      recommended_option_label: "Option B: Switch to Alternate Carrier (OCEAN-BETA)",
      rationale_points: [
        "OCEAN-BETA verified 7 TEU release (#1 composite score) with only +1d ETD shift.",
        "Saves $1,840 vs spot slots while preserving +2.46% benchmark net margin.",
      ],
      evidence_metrics: {
        fulfillment_gain_vs_no_action_pp: 52.37,
        daily_cost_reduction_vs_no_action_usd: 3872.16,
      },
    },
    risks_borne: [
      "Non-binding release window: OCEAN-BETA slots may sell out within 15-30 min before manual booking.",
      "Pre-gate LCL re-linking: requires cancelling old Master Manifest link and re-linking House Manifests.",
    ],
    human_approvals: [
      {
        approval_id: "APR-S1-01",
        role: "Ocean Operations Supervisor",
        decision_item: "Approve carrier switch to OCEAN-BETA (+$210/FEU) and S/O re-issuance.",
        threshold_or_trigger: "Surcharge $35-$150/order or carrier change within 72h",
        why_human_required: "Confirm CFS drayage window and booking ledger.",
        cannot_auto_execute: true,
      },
      {
        approval_id: "APR-S1-02",
        role: "Customer Service",
        decision_item: "Confirm +1d ETD shift with shipper (verify L/C latest shipment date).",
        threshold_or_trigger: "Any ETD/vessel amendment post booking",
        why_human_required: "Commercial & L/C compliance.",
        cannot_auto_execute: true,
      },
    ],
  },
  {
    scenario_id: "scenario_02_demand_surge",
    code: "SCENARIO-02",
    title: "Demand Surge — Dynamic Dispatch vs Pre-Booked Standby Buffer",
    title_zh: "突发批量订单激增（动态调度 vs 预留舱位权衡）",
    category: "demand_surge",
    lane: "CNTXG -> NLRTM / DEHAM",
    workflow_steps_triggered: [3, 4, 6, 8, 9],
    chain_copilot_modules: ["Radar", "XGBoost+SHAP", "CP-SAT+CVaR", "Copilot"],
    is_illustrative_case: false,
    audit_grounding:
      "V2.5 isolated & 7-policy ablation audits (demand_surge 1.56x/2.20x over 147 test days): E/F/G saves $1,575.85/day over D, yet net margin stays negative (-0.23% to -0.28%) and E=F=G.",
    what_happened: {
      headline: "Intraday export demand surged 1.56x-2.20x, saturating primary container pools.",
      headline_zh: "日内出口订舱激增 1.56x–2.20x，常规主舱池超载。",
      summary:
        "Sudden replenishment demand exceeded daily primary capacity caps. Compare pre-booked standby (24 slots, $192/day) + CP-SAT against zero-reservation CP-SAT and rule heuristics.",
      trigger_source: "Intraday Booking Surge + CP-SAT Capacity Saturation",
      lane: "CNTXG -> NLRTM / DEHAM",
      affected_volume: "147-day retrospective stress benchmark (1.56x-2.20x surge days)",
      baseline_impact: "No-remediation drops to 49.35% fulfillment and -13.09% net margin.",
    },
    options: [
      {
        option_id: "opt_prebooked_cpsat",
        label: "Policy E/F/G: Pre-Booked Standby (24 slots) + Daily CP-SAT",
        label_zh: "方案 E/F/G：预留 Standby（24槽/$192日）+ CP-SAT（推荐）",
        action_code: "E_F_G",
        recommended: true,
        estimated_cost_usd: 35676.61,
        cost_delta_vs_baseline_usd: -4557.34,
        incremental_surcharge_usd: 192,
        transit_delta_days: 3,
        expected_fulfillment_pct: 85.5,
        expected_margin_pct: -0.28,
        cvar95_risk_usd: 148069.99,
        approval_level: "Operations Manager",
        pros: ["Saves $1,575.85/day and +10.47 pp fulfillment vs zero-booking CP-SAT (D)."],
        cons: [
          "Negative finding: net margin remains -0.23% to -0.28%.",
          "Negative finding: E, F, and G all hit corner standby=24 (no extra CVaR weight gain).",
        ],
      },
      {
        option_id: "opt_dynamic_cpsat_only",
        label: "Policy D: Dynamic CP-SAT Only (Zero Reservation)",
        label_zh: "方案 D：仅动态 CP-SAT（零预留）",
        action_code: "D_ONLY",
        recommended: false,
        estimated_cost_usd: 37252.46,
        cost_delta_vs_baseline_usd: -2981.49,
        incremental_surcharge_usd: 0,
        transit_delta_days: 4,
        expected_fulfillment_pct: 75.03,
        expected_margin_pct: -4.71,
        cvar95_risk_usd: 154485.97,
        approval_level: "Supervisor",
        pros: ["Zero fixed standby fee."],
        cons: ["24.97% unfulfilled and -$231.7k worse than E/F/G over 147 days."],
      },
      {
        option_id: "opt_static_heuristic",
        label: "Policy B: Fixed Priority Rule (A->B->D->E->C->F)",
        label_zh: "方案 B：固定顺序规则",
        action_code: "B_RULE",
        recommended: false,
        estimated_cost_usd: 37944.08,
        cost_delta_vs_baseline_usd: -2289.87,
        incremental_surcharge_usd: 0,
        transit_delta_days: 4,
        expected_fulfillment_pct: 76.41,
        expected_margin_pct: -6.66,
        cvar95_risk_usd: 160553.81,
        approval_level: "Auto",
        pros: ["Sub-second deterministic rule."],
        cons: ["High CVaR95 ($160,554) and -6.66% margin."],
      },
      {
        option_id: "opt_no_action_surge",
        label: "Policy A: No Remediation",
        label_zh: "基线 A：不补救",
        action_code: "A_NONE",
        recommended: false,
        estimated_cost_usd: 40233.95,
        cost_delta_vs_baseline_usd: 0,
        incremental_surcharge_usd: 0,
        transit_delta_days: 10,
        expected_fulfillment_pct: 49.35,
        expected_margin_pct: -13.09,
        cvar95_risk_usd: 165723.59,
        approval_level: "Auto",
        pros: ["Reference control."],
        cons: ["50.65% unfulfilled ratio."],
      },
    ],
    why_recommended: {
      recommended_option_id: "opt_prebooked_cpsat",
      recommended_option_label: "Policy E/F/G: Pre-Booked Standby (24 slots) + Daily CP-SAT",
      rationale_points: [
        "Cuts daily cost by $1,575.85/day and lifts fulfillment +10.47 pp over zero-booking CP-SAT.",
        "Honestly credits the paid standby + CP-SAT bundle rather than claiming CVaR superiority.",
      ],
      evidence_metrics: {
        cost_saving_vs_policy_d_usd_per_day: 1575.85,
        net_margin_pct_ablation_efg: -0.28,
      },
    },
    risks_borne: [
      "Net gross margin remains negative (-0.23% isolation / -0.28% ablation) unless Peak Season Surcharge is charged.",
      "D -> E introduces both mean forecast and paid standby ($192/day), so gains are not purely from forecasting.",
    ],
    human_approvals: [
      {
        approval_id: "APR-S2-01",
        role: "Trade-Lane Manager",
        decision_item: "Approve $192/day standing standby reservation.",
        threshold_or_trigger: "Any recurring paid capacity commitment",
        why_human_required: "Carries dead-freight utilization risk.",
        cannot_auto_execute: true,
      },
      {
        approval_id: "APR-S2-02",
        role: "Commercial Director",
        decision_item: "Decide on Peak Season Surcharge (PSS) when projected margin < 0%.",
        threshold_or_trigger: "Negative lane margin forecast",
        why_human_required: "Commercial repricing cannot be automated.",
        cannot_auto_execute: true,
      },
    ],
  },
  {
    scenario_id: "scenario_03_sailing_cancellation",
    code: "SCENARIO-03",
    title: "Sailing Cancellation — Defer, Split, and Sea-to-Air Trade-Off",
    title_zh: "航次取消（延期、拆票与海运转空运权衡）",
    category: "sailing_cancellation",
    lane: "CNTXG -> NLRTM / DEHAM",
    workflow_steps_triggered: [4, 5, 7, 8, 9],
    chain_copilot_modules: ["Radar", "LCL", "XGBoost+SHAP", "CP-SAT+CVaR", "Copilot"],
    is_illustrative_case: false,
    audit_grounding:
      "Preserves V2.5 negative finding: pre-booked primary standby fails on blank-sailing days, making locked policy worse than static heuristic ($20,901.41 vs $20,834.57/day; CVaR95 $78,404 vs $77,834).",
    what_happened: {
      headline: "Carrier blank sailing cancelled CNTXG -> NLRTM 48h pre-cutoff, invalidating primary standby.",
      headline_zh: "截港前 48 小时航次取消（Blank Sailing），主舱与原船 Standby 预留同步失效。",
      summary:
        "Slot Radar flagged OCEAN-ALPHA (701W) as CANCELLED. Operations must balance alternate ocean, cargo splitting, next-week deferral, and selective VIP Sea-to-Air.",
      trigger_source: "Blank-Sailing Notice (SAILING_CANCELLED) + LCL Cut-Off Triage",
      lane: "CNTXG -> NLRTM",
      affected_volume: "Full weekly sailing allocation (~18-24 orders)",
      baseline_impact: "Unmitigated cancellation drops fulfillment to 47.27% and margin to -12.26%.",
    },
    options: [
      {
        option_id: "opt_hybrid_air_split_alt",
        label: "Hybrid Triage: Alt Ocean (B) + Split (E) + VIP Sea-to-Air (F)",
        label_zh: "方案组合：备选海运 (B) + 拆票 (E) + VIP 定向海转空 (F)（推荐）",
        action_code: "B_E_F",
        recommended: true,
        estimated_cost_usd: 20834.57,
        cost_delta_vs_baseline_usd: -2864.49,
        incremental_surcharge_usd: 1150,
        transit_delta_days: -2,
        expected_fulfillment_pct: 86.5,
        expected_margin_pct: 1.3,
        cvar95_risk_usd: 77834.01,
        approval_level: "Operations Manager",
        pros: ["Shifts immediately to non-correlated OCEAN-BETA + reserves air strictly for VIP lightweight lots."],
        cons: ["Requires warehouse split packing and customer air-surcharge sign-off."],
      },
      {
        option_id: "opt_split_alt_ocean_only",
        label: "Option E+B: Split & Alternate Ocean Only",
        label_zh: "方案 E+B：拆票 + 备选海运（不走空运）",
        action_code: "E_B",
        recommended: false,
        estimated_cost_usd: 21297.76,
        cost_delta_vs_baseline_usd: -2401.3,
        incremental_surcharge_usd: 620,
        transit_delta_days: 3,
        expected_fulfillment_pct: 81.8,
        expected_margin_pct: -0.89,
        cvar95_risk_usd: 79752.07,
        approval_level: "Supervisor",
        pros: ["Avoids air freight premium."],
        cons: ["Cannot rescue strict <=7d VIP production lines."],
      },
      {
        option_id: "opt_defer_all_next_week",
        label: "Option D: Defer All to Next Sailing (+7d)",
        label_zh: "方案 D：全批顺延下一航次（+7天）",
        action_code: "D",
        recommended: false,
        estimated_cost_usd: 22389.87,
        cost_delta_vs_baseline_usd: -1309.19,
        incremental_surcharge_usd: 0,
        transit_delta_days: 7,
        expected_fulfillment_pct: 69.37,
        expected_margin_pct: -6.06,
        cvar95_risk_usd: 83025.59,
        approval_level: "Supervisor",
        pros: ["Zero warehouse stripping rework."],
        cons: ["Heavy SLA penalties across urgent orders."],
      },
      {
        option_id: "opt_standby_locked_reference",
        label: "Negative-Finding Ref: V2.5 Locked Standby Policy",
        label_zh: "负面发现对照：V2.5 锁定 Standby 策略（取消日失效）",
        action_code: "STANDBY_REF",
        recommended: false,
        estimated_cost_usd: 20901.41,
        cost_delta_vs_baseline_usd: -2797.65,
        incremental_surcharge_usd: 192,
        transit_delta_days: 4,
        expected_fulfillment_pct: 85.16,
        expected_margin_pct: 0.99,
        cvar95_risk_usd: 78403.97,
        approval_level: "Operations Manager",
        pros: ["Helps on non-cancelled days."],
        cons: [
          "Structural failure on cancellation days: worse cost ($20,901 vs $20,835), worse CVaR95 ($78,404 vs $77,834), and lower margin (0.99% vs 1.30%) than static heuristic.",
        ],
      },
    ],
    why_recommended: {
      recommended_option_id: "opt_hybrid_air_split_alt",
      recommended_option_label: "Hybrid Triage: Alt Ocean (B) + Split (E) + VIP Sea-to-Air (F)",
      rationale_points: [
        "Resolves V2.5 structural blank-sailing failure by relying on non-correlated alternate carriers instead of primary standby.",
        "Bounds air freight cost to lightweight VIP sub-lots (<450 kg/slot) with written customer co-pay.",
      ],
      evidence_metrics: {
        locked_standby_mean_cost_usd: 20901.41,
        static_heuristic_mean_cost_usd: 20834.57,
      },
    },
    risks_borne: [
      "Preserved V2.5/V2.6 negative finding: primary standby slots fail structurally on blank-sailing days (64/64 Stage-1 training scenarios had cancelled=False).",
      "Air budget & weight ceiling: heavy single lots (~1,030 kg / $1,610) exceed daily budget and 450 kg/slot cap.",
    ],
    human_approvals: [
      {
        approval_id: "APR-S3-01",
        role: "Operations Manager",
        decision_item: "Approve Sea-to-Air conversion (Action F) and budget waiver.",
        threshold_or_trigger: "Any Sea-to-Air action or cost > $150/order",
        why_human_required: "5x-10x freight cost multiplier.",
        cannot_auto_execute: true,
      },
      {
        approval_id: "APR-S3-02",
        role: "Shipper Written Consent (via CS)",
        decision_item: "Signed approval for air surcharge pass-through or +7d delay acceptance.",
        threshold_or_trigger: "Any pass-through air surcharge or ETA breach",
        why_human_required: "Forwarder cannot unilaterally bill air surcharges.",
        cannot_auto_execute: true,
      },
    ],
  },
];

const FALLBACK_RADAR: RadarFeedResponse = {
  schema_version: "carrier-slot-radar-v1.0",
  data_provenance:
    "Synthetic carrier slot feed using standardized Browser Extension / Carrier EDI read-only contract (zero credentials, zero auto-booking).",
  read_only_monitoring: true,
  auto_booking_enabled: false,
  evaluated_at: "2026-12-28T10:15:00+08:00",
  lane: "CNTXG -> DEHAM",
  selected_lane: "CNTXG-DEHAM",
  available_lanes: ["CNTXG-DEHAM", "CNTXG-NLRTM"],
  summary: {
    total_snapshots_received: 5,
    monitored_sailings: 5,
    filtered_out: 0,
    pruned_expired_states: 0,
    available_sailings: 3,
    low_stock_sailings: 1,
    sold_out_sailings: 1,
    active_alerts: 4,
    suppressed_by_cooldown: 0,
    sound_silenced: false,
  },
  sailings: [
    {
      sailing_key: "OCEAN-ALPHA|MV NORDIC POLARIS|648W|2027-01-04|40HQ",
      carrier_code: "OCEAN-ALPHA",
      carrier_name: "NorthSea Alpha Line",
      service_loop: "AE-NORTH-1",
      vessel: "MV NORDIC POLARIS",
      voyage: "648W",
      origin: "CNTXG",
      destination: "DEHAM",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-04",
      eta: "2027-02-06",
      equipment_type: "40HQ",
      remaining_teu: 0,
      required_teu: 4,
      rate_usd: 2480,
      rate_type: "CONTRACT",
      transit_days: 33,
      reliability_score: 0.88,
      previous_status: "AVAILABLE",
      slot_status: "SOLD_OUT",
      captured_at: "2026-12-28T10:15:00+08:00",
    },
    {
      sailing_key: "OCEAN-GAMMA|MV BALTIC AURORA|804W|2027-01-04|40HQ",
      carrier_code: "OCEAN-GAMMA",
      carrier_name: "Baltic Star Container",
      service_loop: "SPOT-DIRECT-1",
      vessel: "MV BALTIC AURORA",
      voyage: "804W",
      origin: "CNTXG",
      destination: "DEHAM",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-04",
      eta: "2027-02-05",
      equipment_type: "40HQ",
      remaining_teu: 4,
      required_teu: 4,
      rate_usd: 3150,
      rate_type: "SPOT",
      transit_days: 32,
      reliability_score: 0.84,
      previous_status: "LOW_STOCK",
      slot_status: "AVAILABLE",
      captured_at: "2026-12-28T10:15:00+08:00",
    },
    {
      sailing_key: "OCEAN-BETA|MV HANSEATIC CREST|219W|2027-01-05|40HQ",
      carrier_code: "OCEAN-BETA",
      carrier_name: "EuroBridge Maritime",
      service_loop: "EU-EXPRESS-2",
      vessel: "MV HANSEATIC CREST",
      voyage: "219W",
      origin: "CNTXG",
      destination: "DEHAM",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-05",
      eta: "2027-02-08",
      equipment_type: "40HQ",
      remaining_teu: 7,
      required_teu: 4,
      rate_usd: 2690,
      rate_type: "CONTRACT",
      transit_days: 34,
      reliability_score: 0.91,
      previous_status: "SOLD_OUT",
      slot_status: "AVAILABLE",
      captured_at: "2026-12-28T10:15:00+08:00",
    },
    {
      sailing_key: "OCEAN-DELTA|MV BOHAI MERIDIAN|512W|2027-01-08|40HQ",
      carrier_code: "OCEAN-DELTA",
      carrier_name: "SinoEuro Express",
      service_loop: "NORTH-LOOP-4",
      vessel: "MV BOHAI MERIDIAN",
      voyage: "512W",
      origin: "CNTXG",
      destination: "DEHAM",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-08",
      eta: "2027-02-14",
      equipment_type: "40HQ",
      remaining_teu: 6,
      required_teu: 4,
      rate_usd: 2390,
      rate_type: "CONTRACT",
      transit_days: 37,
      reliability_score: 0.82,
      previous_status: "AVAILABLE",
      slot_status: "AVAILABLE",
      captured_at: "2026-12-28T10:15:00+08:00",
    },
    {
      sailing_key: "OCEAN-ALPHA|MV NORDIC ORION|649W|2027-01-11|20GP",
      carrier_code: "OCEAN-ALPHA",
      carrier_name: "NorthSea Alpha Line",
      service_loop: "AE-NORTH-1",
      vessel: "MV NORDIC ORION",
      voyage: "649W",
      origin: "CNTXG",
      destination: "DEHAM",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-11",
      eta: "2027-02-13",
      equipment_type: "20GP",
      remaining_teu: 2,
      required_teu: 3,
      rate_usd: 1580,
      rate_type: "CONTRACT",
      transit_days: 33,
      reliability_score: 0.88,
      previous_status: "SOLD_OUT",
      slot_status: "LOW_STOCK",
      captured_at: "2026-12-28T10:15:00+08:00",
    },
  ],
  alerts: [
    {
      alert_id: "ALRT-001-OCEAN-ALPHA-648W",
      sailing_key: "OCEAN-ALPHA|MV NORDIC POLARIS|648W|2027-01-04|40HQ",
      carrier_code: "OCEAN-ALPHA",
      carrier_name: "NorthSea Alpha Line",
      vessel: "MV NORDIC POLARIS",
      voyage: "648W",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-04",
      eta: "2027-02-06",
      equipment_type: "40HQ",
      previous_status: "AVAILABLE",
      current_status: "SOLD_OUT",
      previous_teu: 6,
      current_teu: 0,
      required_teu: 4,
      rate_usd: 2480,
      transition_type: "SLOT_DEPLETED",
      severity: "critical",
      reason: "Capacity depleted (AVAILABLE 6 TEU -> SOLD_OUT 0 TEU) on OCEAN-ALPHA MV NORDIC POLARIS/648W.",
      suppressed_by_cooldown: false,
      channels_routed: ["ops_console", "desktop", "webhook_chat", "sound"],
      sound_silenced: false,
      recommended_next_step: "Activate alternate carrier ranking before cut-off; escalate if premium > $35/order.",
      evaluated_at: "2026-12-28T10:15:00+08:00",
    },
    {
      alert_id: "ALRT-002-OCEAN-BETA-219W",
      sailing_key: "OCEAN-BETA|MV HANSEATIC CREST|219W|2027-01-05|40HQ",
      carrier_code: "OCEAN-BETA",
      carrier_name: "EuroBridge Maritime",
      vessel: "MV HANSEATIC CREST",
      voyage: "219W",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-05",
      eta: "2027-02-08",
      equipment_type: "40HQ",
      previous_status: "SOLD_OUT",
      current_status: "AVAILABLE",
      previous_teu: 0,
      current_teu: 7,
      required_teu: 4,
      rate_usd: 2690,
      transition_type: "SLOT_RELEASED_SUFFICIENT",
      severity: "high",
      reason: "Fresh slot release: SOLD_OUT -> AVAILABLE (7 TEU >= required 4 TEU).",
      suppressed_by_cooldown: false,
      channels_routed: ["ops_console", "desktop", "webhook_chat", "sound"],
      sound_silenced: false,
      recommended_next_step: "Review rate & cut-off window; operator confirms booking manually.",
      evaluated_at: "2026-12-28T10:15:00+08:00",
    },
  ],
  alternative_carriers: [
    {
      carrier_code: "OCEAN-BETA",
      carrier_name: "EuroBridge Maritime",
      service_loop: "EU-EXPRESS-2",
      vessel: "MV HANSEATIC CREST",
      voyage: "219W",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-05",
      eta: "2027-02-08",
      equipment_type: "40HQ",
      remaining_teu: 7,
      rate_usd: 2690,
      rate_type: "CONTRACT",
      rate_delta_vs_benchmark_usd: 210,
      transit_days: 34,
      reliability_score: 0.91,
      composite_score: 88.0,
      coverage_ratio: 1,
      approval_tier: "Supervisor",
      rationale: "EuroBridge Maritime offers 7/4 TEU (100% coverage), $2,690/FEU (+210 vs benchmark), 34d transit, 91% reliability.",
    },
    {
      carrier_code: "OCEAN-DELTA",
      carrier_name: "SinoEuro Express",
      service_loop: "NORTH-LOOP-4",
      vessel: "MV BOHAI MERIDIAN",
      voyage: "512W",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-08",
      eta: "2027-02-14",
      equipment_type: "40HQ",
      remaining_teu: 6,
      rate_usd: 2390,
      rate_type: "CONTRACT",
      rate_delta_vs_benchmark_usd: -90,
      transit_days: 37,
      reliability_score: 0.82,
      composite_score: 87.4,
      coverage_ratio: 1,
      approval_tier: "Auto",
      rationale: "SinoEuro Express offers 6/4 TEU (100% coverage), $2,390/FEU (-90 vs benchmark), 37d transit, 82% reliability.",
    },
    {
      carrier_code: "OCEAN-GAMMA",
      carrier_name: "Baltic Star Container",
      service_loop: "SPOT-DIRECT-1",
      vessel: "MV BALTIC AURORA",
      voyage: "804W",
      lane: "CNTXG -> DEHAM",
      etd: "2027-01-04",
      eta: "2027-02-05",
      equipment_type: "40HQ",
      remaining_teu: 4,
      rate_usd: 3150,
      rate_type: "SPOT",
      rate_delta_vs_benchmark_usd: 670,
      transit_days: 32,
      reliability_score: 0.84,
      composite_score: 83.2,
      coverage_ratio: 1,
      approval_tier: "Operations Manager",
      rationale: "Baltic Star Container offers 4/4 TEU (100% coverage), $3,150/FEU (+670 vs benchmark), 32d transit, 84% reliability.",
    },
  ],
  release_window_trends: [
    { hour_utc8: 10, observations: 22, release_hits: 9, hit_rate_pct: 40.9 },
    { hour_utc8: 9, observations: 30, release_hits: 9, hit_rate_pct: 30.0 },
    { hour_utc8: 14, observations: 20, release_hits: 5, hit_rate_pct: 25.0 },
    { hour_utc8: 16, observations: 16, release_hits: 4, hit_rate_pct: 25.0 },
  ],
};

// =============================================================================
// Visual Helpers
// =============================================================================

function statusDisplayLabel(
  status: SlotStatus | "NEW",
  tx: (en: string, cn: string, tw?: string) => string
): string {
  const map: Record<SlotStatus | "NEW", { en: string; cn: string; tw: string }> = {
    AVAILABLE: { en: "Available", cn: "可订舱", tw: "可訂艙" },
    LOW_STOCK: { en: "Low stock", cn: "低库存", tw: "低庫存" },
    SOLD_OUT: { en: "Sold out", cn: "已售罄", tw: "已售罄" },
    CANCELLED: { en: "Cancelled", cn: "已取消", tw: "已取消" },
    UNKNOWN_AVAILABLE: { en: "Open (unverified)", cn: "有舱待核", tw: "有艙待核" },
    NEW: { en: "New", cn: "新监测", tw: "新監測" },
  };
  return tx(map[status].en, map[status].cn, map[status].tw);
}

function SlotStatusBadge({
  status,
  tx,
}: {
  status: SlotStatus;
  tx: (en: string, cn: string, tw?: string) => string;
}) {
  const dotColor: Record<SlotStatus, string> = {
    AVAILABLE: "bg-success",
    LOW_STOCK: "bg-warning",
    SOLD_OUT: "bg-danger",
    CANCELLED: "bg-danger",
    UNKNOWN_AVAILABLE: "bg-accent",
  };
  return (
    <span
      title={status}
      className="inline-flex items-center gap-2 text-xs font-medium text-ink whitespace-nowrap"
    >
      <span className={`cc-dot ${dotColor[status]}`} aria-hidden="true" />
      {statusDisplayLabel(status, tx)}
    </span>
  );
}

function severityRailColor(severity: AlertSeverity): string {
  switch (severity) {
    case "critical":
      return "border-l-danger";
    case "high":
      return "border-l-warning";
    case "medium":
      return "border-l-accent";
    default:
      return "border-l-control-line";
  }
}

function SeverityBadge({
  severity,
  tx,
}: {
  severity: AlertSeverity;
  tx: (en: string, cn: string, tw?: string) => string;
}) {
  const dotColor: Record<AlertSeverity, string> = {
    critical: "bg-danger",
    high: "bg-warning",
    medium: "bg-accent",
    info: "bg-control-line",
  };
  const labels: Record<AlertSeverity, { en: string; cn: string; tw: string }> = {
    critical: { en: "Critical", cn: "严重", tw: "嚴重" },
    high: { en: "High", cn: "高优先", tw: "高優先" },
    medium: { en: "Medium", cn: "中优先", tw: "中優先" },
    info: { en: "Info", cn: "提示", tw: "提示" },
  };
  return (
    <span className="inline-flex items-center gap-2 text-xs font-medium text-ink whitespace-nowrap">
      <span className={`cc-dot ${dotColor[severity]}`} aria-hidden="true" />
      {tx(labels[severity].en, labels[severity].cn, labels[severity].tw)}
    </span>
  );
}

function formatUsd(val: number | null | undefined): string {
  if (val === null || val === undefined) return "Restricted";
  return `$${val.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;
}

function cleanBackticks(text: string): string {
  return text.replace(/`/g, "");
}

interface LocalizedScenarioCopy {
  trigger: string;
  summary: string;
  primaryRisk: string;
  rationale: string[];
  approvals: { role: string; item: string; trigger: string }[];
}

function getLocalizedScenarioCopy(
  scenarioId: string,
  lang: string
): LocalizedScenarioCopy | null {
  const isTW = lang === "zh-TW";
  const isCN = lang === "zh-CN";
  if (lang === "ja" || lang === "es") {
    const local = (ja: string, es: string) => lang === "ja" ? ja : es;
    if (scenarioId === "scenario_01_capacity_shortage") return {
      trigger: local("船腹レーダー・遅延リスク", "Radar de cupos y riesgo de retraso"),
      summary: local("OCEAN-ALPHA の 6 TEU が完売。優先 6 件に対し BETA は 7 TEU (+$210/FEU)、GAMMA は 4 TEU (+$670/FEU)。", "OCEAN-ALPHA agotó 6 TEU. Para seis pedidos prioritarios BETA ofrece 7 TEU (+$210/FEU) y GAMMA 4 TEU (+$670/FEU)."),
      primaryRisk: local("手動予約前に 15～30 分で売り切れる可能性があります。", "Los cupos podrían agotarse en 15–30 minutos antes de reservar manualmente."),
      rationale: [local("BETA の信頼性は 91%、出航は 1 日遅れ。スポット比で $1,840 削減。", "BETA ofrece 91 % de fiabilidad, un día de retraso y $1.840 de ahorro frente a la tarifa puntual.")],
      approvals: [
        { role: local("海運責任者", "Supervisor marítimo"), item: local("船社変更と S/O 再発行", "Cambio de naviera y reemisión de S/O"), trigger: local("締切前 72 時間以内", "A 72 h del cierre") },
        { role: local("顧客担当", "Atención al cliente"), item: local("出航日変更の通知", "Comunicar el cambio de salida"), trigger: local("予約後の変更", "Cambio tras la reserva") },
        { role: local("通関担当", "Agente de aduanas"), item: local("混載書類を再照合", "Verificar manifiestos LCL"), trigger: local("搬入前の船社変更", "Cambio antes de la entrada") },
      ],
    };
    if (scenarioId === "scenario_02_demand_surge") return {
      trigger: local("需要急増・容量飽和", "Demanda y saturación"),
      summary: local("需要が 1.56～2.20 倍。日次 24 枠の予約と動的配車を比較。", "La demanda se multiplica por 1,56–2,20. Se comparan 24 reservas diarias con asignación dinámica."),
      primaryRisk: local("純利益率は依然 −0.23%～−0.28%。", "El margen sigue negativo entre −0,23 % y −0,28 %."),
      rationale: [local("予備枠と CP-SAT により日次 $1,575.85 削減、履行率 +10.47 ポイント。", "Reservas y CP-SAT ahorran $1.575,85 al día y mejoran el cumplimiento 10,47 puntos.")],
      approvals: [
        { role: local("航路責任者", "Gerente de ruta"), item: local("日次 $192 の予約", "Autorizar $192 diarios"), trigger: local("継続予約", "Reserva recurrente") },
        { role: local("営業責任者", "Dirección comercial"), item: local("繁忙期加算を検討", "Evaluar recargo de temporada"), trigger: local("赤字予測", "Margen negativo") },
        { role: local("運用責任者", "Supervisor de operaciones"), item: local("緊急時の予算増額", "Aprobar el aumento urgente de presupuesto"), trigger: local("日次 $1,200 到達", "Límite de $1.200 al día") },
      ],
    };
    return {
      trigger: local("欠航・混載再調整", "Cancelación y reasignación LCL"),
      summary: local("701W 欠航で予備枠も無効。代替船・分割・翌週便・航空便を比較。", "La cancelación de 701W anuló las reservas. Se comparan navieras, división, aplazamiento y avión."),
      primaryRisk: local("予約固定費用 $20,901.41 は静的方式 $20,834.57 を超えます。", "La reserva fija cuesta $20.901,41 frente a $20.834,57 de la regla estática."),
      rationale: [local("代替船で分散し、航空便は書面承認済みの VIP 貨物（450 kg 未満）に限定。", "Diversificar navieras y limitar el avión a carga VIP de menos de 450 kg con autorización escrita.")],
      approvals: [
        { role: local("運用責任者", "Gerente de operaciones"), item: local("航空便と予算超過の承認", "Autorizar avión y exceso"), trigger: local("航空便または $150 超", "Avión o más de $150") },
        { role: local("荷主", "Expedidor"), item: local("追加料金または 7 日延期を承認", "Aceptar recargo o demora de 7 días"), trigger: local("料金・納期変更", "Cambio de tarifa o plazo") },
        { role: local("倉庫・通関責任者", "Supervisor de almacén y aduanas"), item: local("貨物分割と書類再提出を承認", "Aprobar división y reenvío de manifiestos"), trigger: local("積載後の分割・欠航", "División o cancelación tras la carga") },
      ],
    };
  }
  if (!isCN && !isTW) return null;

  if (scenarioId === "scenario_01_capacity_shortage") {
    return isTW
      ? {
          trigger: "放艙雷達（艙位耗盡告警）+ XGBoost 高風險分診",
          summary:
            "放艙雷達監測到主船司 OCEAN-ALPHA (648W) 截港前 72 小時由 6 TEU 驟降至已售罄，影響 6 筆高風險訂單（約 4 FEU）。備選船司 OCEAN-BETA 釋出 7 TEU（+$210/FEU，ETD +1 天），OCEAN-GAMMA 現貨需 +$670/FEU。",
          primaryRisk: "放艙窗口不具備鎖定效力：OCEAN-BETA 餘艙可能在人工訂艙前 15–30 分鐘內售罄。",
          rationale: [
            "OCEAN-BETA 實時驗證 7 TEU 可覆蓋 100% 需求，準班率 91%，僅延後 1 天 ETD。",
            "較現貨艙位節省 $1,840，同時維持 +2.46% 基準淨毛利率。",
          ],
          approvals: [
            {
              role: "海運營運主管",
              item: "審批更換至 OCEAN-BETA（+$210/FEU）並重新簽發訂艙單 (S/O)。",
              trigger: "單單附加費 $35–$150 或截港前 72h 內更換船司",
            },
            {
              role: "客戶服務 (CS)",
              item: "與發貨人確認 ETD 延後 1 天（核查信用狀最遲裝運期）。",
              trigger: "訂艙後涉及 ETD 或船名航次變更",
            },
          ],
        }
      : {
          trigger: "放舱雷达（舱位耗尽告警）+ XGBoost 高风险分诊",
          summary:
            "放舱雷达监测到主船司 OCEAN-ALPHA (648W) 截港前 72 小时由 6 TEU 骤降至已售罄，影响 6 笔高风险订单（约 4 FEU）。备选船司 OCEAN-BETA 释放 7 TEU（+$210/FEU，ETD +1 天），OCEAN-GAMMA 现货需 +$670/FEU。",
          primaryRisk: "放舱窗口不具备锁定效力：OCEAN-BETA 余舱可能在人工订舱前 15–30 分钟内售罄。",
          rationale: [
            "OCEAN-BETA 实时验证 7 TEU 可覆盖 100% 需求，准班率 91%，仅延后 1 天 ETD。",
            "较现货舱位节省 $1,840，同时维持 +2.46% 基准净毛利率。",
          ],
          approvals: [
            {
              role: "海运运营主管",
              item: "审批更换至 OCEAN-BETA（+$210/FEU）并重新签发订舱单 (S/O)。",
              trigger: "单单附加费 $35–$150 或截港前 72h 内更换船司",
            },
            {
              role: "客户服务 (CS)",
              item: "与发货人确认 ETD 延后 1 天（核查信用证最迟装运期）。",
              trigger: "订舱后涉及 ETD 或船名航次变更",
            },
          ],
        };
  }

  if (scenarioId === "scenario_02_demand_surge") {
    return isTW
      ? {
          trigger: "日內訂艙暴漲 + CP-SAT 運力飽和",
          summary:
            "突發補貨需求超出日常主艙池上限（1.56×–2.20×）。比較預留 Standby（24 槽/$192 日）+ CP-SAT 與零預留動態調度及固定順序啟發式。",
          primaryRisk: "誠實負面發現：即便採用預留 + CP-SAT，激增衝擊下淨毛利率仍為負（-0.23% 至 -0.28%）。",
          rationale: [
            "相比零預留 CP-SAT (D)，日均成本節省 $1,575.85，履約率提升 +10.47 個百分點。",
            "明確歸因於付費預留槽位與 CP-SAT 聯合方案，不誇大風險權重增益。",
          ],
          approvals: [
            {
              role: "航線經理",
              item: "審批每日 $192 常態預留 Standby 艙位額度。",
              trigger: "任何持續性付費預留承諾",
            },
            {
              role: "商務總監",
              item: "當預測毛利率低於 0% 時決策是否開徵旺季附加費 (PSS)。",
              trigger: "航線預測淨毛利轉負",
            },
          ],
        }
      : {
          trigger: "日内订舱暴涨 + CP-SAT 运力饱和",
          summary:
            "突发补货需求超出日常主舱池上限（1.56×–2.20×）。比较预留 Standby（24 槽/$192 日）+ CP-SAT 与零预留动态调度及固定顺序启发式。",
          primaryRisk: "诚实负面发现：即便采用预留 + CP-SAT，激增冲击下净毛利率仍为负（-0.23% 至 -0.28%）。",
          rationale: [
            "相比零预留 CP-SAT (D)，日均成本节省 $1,575.85，履约率提升 +10.47 个百分点。",
            "明确归因于付费预留槽位与 CP-SAT 联合方案，不夸大风险权重增益。",
          ],
          approvals: [
            {
              role: "航线经理",
              item: "审批每日 $192 常态预留 Standby 舱位额度。",
              trigger: "任何持续性付费预留承诺",
            },
            {
              role: "商务总监",
              item: "当预测毛利率低于 0% 时决策是否加收旺季附加费 (PSS)。",
              trigger: "航线预测净毛利转负",
            },
          ],
        };
  }

  return isTW
    ? {
        trigger: "船司停航通知（航次取消）+ LCL 截關分診",
        summary:
          "放艙雷達標記 OCEAN-ALPHA (701W) 已取消，原船 Standby 預留同步失效。營運團隊需權衡備選海運、拆票裝櫃、順延下週與 VIP 定向海轉空。",
        primaryRisk: "保留負面發現：航次取消日鎖定 Standby 策略失效，日均成本（$20,901.41）高於固定啟發式（$20,834.57）。",
        rationale: [
          "透過無相關備選船司替代原船 Standby，規避停航日預留結構性失效。",
          "將海轉空嚴格限制於輕質高價 VIP 拆單（<450 kg/槽）並須客戶書面確認。",
        ],
        approvals: [
          {
            role: "營運經理",
            item: "審批定向海轉空（Action F）與單日預算豁免。",
            trigger: "任何海轉空動作或單單成本 > $150",
          },
          {
            role: "發貨人書面確認（經 CS）",
            item: "簽核空運附加費轉嫁或接受順延 7 天 ETA。",
            trigger: "涉及空運附加費或交期變更",
          },
        ],
      }
    : {
        trigger: "船司停航通知（航次取消）+ LCL 截关分诊",
        summary:
          "放舱雷达标记 OCEAN-ALPHA (701W) 已取消，原船 Standby 预留同步失效。运营团队需权衡备选海运、拆票装柜、顺延下周与 VIP 定向海转空。",
        primaryRisk: "保留负面发现：航次取消日锁定 Standby 策略失效，日均成本（$20,901.41）高于固定启发式（$20,834.57）。",
        rationale: [
          "通过无相关备选船司替代原船 Standby，规避停航日预留结构性失效。",
          "将海转空严格限制于轻质高价 VIP 拆单（<450 kg/槽）并须客户书面确认。",
        ],
        approvals: [
          {
            role: "运营经理",
            item: "审批定向海转空（Action F）与单日预算豁免。",
            trigger: "任何海转空动作或单单成本 > $150",
          },
          {
            role: "发货人书面确认（经 CS）",
            item: "签核空运附加费转嫁或接受顺延 7 天 ETA。",
            trigger: "涉及空运附加费或交期变更",
          },
        ],
      };
}

function scenarioShortMeta(
  scenarioId: string,
  lang: string
): { num: string; title: string; trigger: string } {
  const isTW = lang === "zh-TW";
  const isCN = lang === "zh-CN";
  if (scenarioId === "scenario_01_capacity_shortage") {
    return isTW
      ? { num: "01", title: "艙位耗盡", trigger: "截港前 72h · 6 → 0 TEU" }
      : isCN
        ? { num: "01", title: "舱位耗尽", trigger: "截港前 72h · 6 → 0 TEU" }
        : { num: "01", title: "Capacity Shortage", trigger: "72h pre-cutoff · 6 → 0 TEU" };
  }
  if (scenarioId === "scenario_02_demand_surge") {
    return isTW
      ? { num: "02", title: "需求激增", trigger: "日內 1.56×–2.20× 爆量" }
      : isCN
        ? { num: "02", title: "需求激增", trigger: "日内 1.56×–2.20× 爆量" }
        : { num: "02", title: "Demand Surge", trigger: "1.56×–2.20× intraday surge" };
  }
  return isTW
    ? { num: "03", title: "航次取消", trigger: "截港前 48h · Blank Sailing" }
    : isCN
      ? { num: "03", title: "航次取消", trigger: "截港前 48h · Blank Sailing" }
      : { num: "03", title: "Sailing Cancellation", trigger: "48h pre-cutoff · Blank Sailing" };
}

function moduleTarget(mod: string): { page: "operations" | "risk" | "optimizer" | "simulation" | "copilot"; opts?: NavigateOptions } {
  if (mod === "Radar") return { page: "operations", opts: { subTab: "radar" } };
  if (mod === "LCL") return { page: "operations", opts: { subTab: "lcl" } };
  if (mod === "XGBoost+SHAP") return { page: "risk" };
  if (mod === "CP-SAT+CVaR") return { page: "optimizer" };
  return { page: "copilot" };
}

// =============================================================================
// Main Component
// =============================================================================

export type CarrierSlotViewMode = "all" | "overview" | "radar";

export interface CarrierSlotRadarPanelProps {
  apiBase?: string;
  viewMode?: CarrierSlotViewMode;
  onNavigate?: (
    pageId: "operations" | "risk" | "optimizer" | "simulation" | "copilot",
    opts?: string | NavigateOptions
  ) => void;
}

interface ScenarioLinkDef {
  label: string;
  labelZh: string;
  page: "operations" | "risk" | "optimizer" | "simulation" | "copilot";
  opts?: NavigateOptions;
  primary?: boolean;
}

const SCENARIO_DEEP_LINKS: Record<string, ScenarioLinkDef[]> = {
  scenario_01_capacity_shortage: [
    { label: "Open Slot Radar", labelZh: "查看放舱雷达", page: "operations", opts: { subTab: "radar" }, primary: true },
    { label: "LCL Studio", labelZh: "LCL 排箱", page: "operations", opts: { subTab: "lcl" } },
    { label: "Optimizer", labelZh: "CP-SAT 优化器", page: "optimizer" },
  ],
  scenario_02_demand_surge: [
    {
      label: "Open Surge Matrix",
      labelZh: "查看需求激增矩阵",
      page: "simulation",
      opts: { subTab: "cvar", matrixScenario: "demand_surge" },
      primary: true,
    },
    { label: "Delay Risk & SHAP", labelZh: "延误风险与 SHAP", page: "risk" },
  ],
  scenario_03_sailing_cancellation: [
    {
      label: "Open Cancellation Matrix",
      labelZh: "查看航次取消矩阵",
      page: "simulation",
      opts: { subTab: "cvar", matrixScenario: "sailing_cancellation" },
      primary: true,
    },
    { label: "Ask AI Copilot", labelZh: "查询 AI 助手", page: "copilot" },
  ],
};

export function CarrierSlotRadarPanel({
  apiBase = "",
  viewMode = "all",
  onNavigate,
}: CarrierSlotRadarPanelProps) {
  const { lang, tx } = useI18n();
  const isZhTW = lang === "zh-TW";
  const zh = lang.startsWith("zh");
  const zhField = (en: string, zhText: string) =>
    zh ? (isZhTW ? toTraditionalZh(zhText) : zhText) : tx(en, zhText);

  const [workflow, setWorkflow] = useState<FreightWorkflowResponse>(FALLBACK_WORKFLOW);
  const [scenarios, setScenarios] = useState<DemoScenario[]>(FALLBACK_SCENARIOS);
  const [radar, setRadar] = useState<RadarFeedResponse>(FALLBACK_RADAR);

  const [selectedStepNum, setSelectedStepNum] = useState<number>(4);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>(
    "scenario_01_capacity_shortage"
  );
  const [selectedLane, setSelectedLane] = useState<string>("CNTXG-DEHAM");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [dataSourceMode, setDataSourceMode] = useState<"live_api" | "embedded_preview">(
    "embedded_preview"
  );
  const [loading, setLoading] = useState<boolean>(false);
  const [simulating, setSimulating] = useState<boolean>(false);
  const [simMessage, setSimMessage] = useState<string | null>(null);
  const [changedKeys, setChangedKeys] = useState<Set<string>>(new Set());

  const fetchAll = useCallback(
    async (lane: string) => {
      setLoading(true);
      try {
        const [wfRes, scRes, rdRes] = await Promise.all([
          fetch(`${apiBase}/api/v1/freight/workflow`),
          fetch(`${apiBase}/api/v1/freight/scenarios`),
          fetch(`${apiBase}/api/v1/freight/radar/feed?lane=${encodeURIComponent(lane)}`),
        ]);
        if (!wfRes.ok || !scRes.ok || !rdRes.ok) {
          throw new Error("Freight API routes unavailable");
        }
        const wfJson = (await wfRes.json()) as FreightWorkflowResponse;
        const scJson = (await scRes.json()) as { scenarios: DemoScenario[] };
        const rdJson = (await rdRes.json()) as RadarFeedResponse;
        setWorkflow(wfJson);
        if (scJson.scenarios?.length) {
          setScenarios(scJson.scenarios);
        }
        setRadar(rdJson);
        setChangedKeys(new Set());
        setDataSourceMode("live_api");
      } catch {
        setDataSourceMode("embedded_preview");
      } finally {
        setLoading(false);
      }
    },
    [apiBase]
  );

  useEffect(() => {
    void fetchAll(selectedLane);
  }, [fetchAll, selectedLane]);

  const activeScenario = useMemo(
    () => scenarios.find((s) => s.scenario_id === selectedScenarioId) ?? scenarios[0],
    [scenarios, selectedScenarioId]
  );

  const recommendedOption = useMemo(
    () => activeScenario.options.find((o) => o.recommended) ?? activeScenario.options[0],
    [activeScenario]
  );

  const activeStep = useMemo(
    () => workflow.steps.find((s) => s.step_number === selectedStepNum) ?? workflow.steps[0],
    [workflow.steps, selectedStepNum]
  );

  const filteredSailings = useMemo(() => {
    if (statusFilter === "ALL") return radar.sailings;
    return radar.sailings.filter((r) => r.slot_status === statusFilter);
  }, [radar.sailings, statusFilter]);

  const optionChartData = useMemo(
    () =>
      activeScenario.options.map((opt) => ({
        name: opt.action_code,
        costUsd: Math.round(opt.estimated_cost_usd),
        fulfillmentPct: Number(opt.expected_fulfillment_pct.toFixed(1)),
      })),
    [activeScenario]
  );

  const handleSimulateSlotRelease = async () => {
    setSimulating(true);
    setSimMessage(null);
    const [origin, destination] = selectedLane.split("-");
    const targetKey = "OCEAN-ALPHA|MV NORDIC POLARIS|648W|2027-01-04|40HQ";
    const payload = {
      task: {
        task_id: `SIM-${selectedLane}`,
        name: `Simulated Poll (${origin} -> ${destination})`,
        origin,
        destination,
        start_date: "2027-01-01",
        end_date: "2027-01-20",
        equipment_types: ["40HQ"],
        required_quantities: { "40HQ": 4 },
        delta_threshold: 2,
        low_stock_threshold: 3,
        cooldown_minutes: 30,
      },
      previous_states: [
        {
          sailing_key: targetKey,
          status: "SOLD_OUT",
          remaining_teu: 0,
          reference_teu: 0,
          last_rate_usd: 2480,
          etd: "2027-01-04",
        },
      ],
      current_snapshots: [
        {
          carrier_code: "OCEAN-ALPHA",
          carrier_name: "NorthSea Alpha Line",
          service_loop: "AE-NORTH-1",
          vessel: "MV NORDIC POLARIS",
          voyage: "648W",
          origin,
          destination,
          etd: "2027-01-04",
          eta: "2027-02-06",
          equipment_type: "40HQ",
          remaining_teu: 5,
          rate_usd: 2480,
          availability_flag: true,
          sailing_status: "OPEN",
          transit_days: 33,
          reliability_score: 0.88,
          rate_type: "CONTRACT",
        },
        {
          carrier_code: "OCEAN-BETA",
          carrier_name: "EuroBridge Maritime",
          service_loop: "EU-EXPRESS-2",
          vessel: "MV HANSEATIC CREST",
          voyage: "219W",
          origin,
          destination,
          etd: "2027-01-05",
          eta: "2027-02-08",
          equipment_type: "40HQ",
          remaining_teu: 7,
          rate_usd: 2690,
          availability_flag: true,
          sailing_status: "OPEN",
          transit_days: 34,
          reliability_score: 0.91,
          rate_type: "CONTRACT",
        },
      ],
      evaluated_at_iso: "2026-12-28T10:50:00+08:00",
      benchmark_rate_usd: 2480,
    };

    try {
      const res = await fetch(`${apiBase}/api/v1/freight/radar/evaluate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("Evaluate API unreachable");
      const nextRadar = (await res.json()) as RadarFeedResponse;
      setRadar((prev) => ({
        ...nextRadar,
        selected_lane: selectedLane,
        available_lanes: prev.available_lanes,
        release_window_trends: prev.release_window_trends,
      }));
      setChangedKeys(new Set([targetKey]));
      setDataSourceMode("live_api");
      setSimMessage(
        tx(
          `Simulated release transition: OCEAN-ALPHA 40HQ moved SOLD_OUT (0 TEU) → AVAILABLE (5 TEU); ${nextRadar.summary.suppressed_by_cooldown} suppressed by 30m cooldown.`,
          `已模拟放舱跃迁：OCEAN-ALPHA 40HQ 由已售罄 (0 TEU) 变为可订舱 (5 TEU)；冷却抑制 ${nextRadar.summary.suppressed_by_cooldown} 条。`, undefined,
          `放出模擬：OCEAN-ALPHA 40HQ 満席 → 5 TEU。30 分以内の ${nextRadar.summary.suppressed_by_cooldown} 件を抑制。`,
          `Simulación OCEAN-ALPHA 40HQ de 0 a 5 TEU. Se omitieron ${nextRadar.summary.suppressed_by_cooldown} avisos en 30 min.`
        )
      );
    } catch {
      setRadar((prev) => ({
        ...prev,
        evaluated_at: "2026-12-28T10:50:00+08:00",
        summary: {
          ...prev.summary,
          available_sailings: prev.summary.available_sailings + 1,
          sold_out_sailings: Math.max(0, prev.summary.sold_out_sailings - 1),
          active_alerts: prev.summary.active_alerts + 1,
        },
        sailings: prev.sailings.map((row) =>
          row.carrier_code === "OCEAN-ALPHA" && row.equipment_type === "40HQ"
            ? { ...row, previous_status: "SOLD_OUT", slot_status: "AVAILABLE", remaining_teu: 5 }
            : row
        ),
        alerts: [
          {
            alert_id: "ALRT-SIM-RELEASE",
            sailing_key: targetKey,
            carrier_code: "OCEAN-ALPHA",
            carrier_name: "NorthSea Alpha Line",
            vessel: "MV NORDIC POLARIS",
            voyage: "648W",
            lane: prev.lane,
            etd: "2027-01-04",
            eta: "2027-02-06",
            equipment_type: "40HQ",
            previous_status: "SOLD_OUT",
            current_status: "AVAILABLE",
            previous_teu: 0,
            current_teu: 5,
            required_teu: 4,
            rate_usd: 2480,
            transition_type: "SLOT_RELEASED_SUFFICIENT",
            severity: "high",
            reason: "Simulated fresh slot release: SOLD_OUT (0 TEU) -> AVAILABLE (5 TEU >= required 4 TEU).",
            suppressed_by_cooldown: false,
            channels_routed: ["ops_console", "desktop", "webhook_chat", "sound"],
            sound_silenced: false,
            recommended_next_step: "Operator verifies rate and books manually on carrier portal.",
            evaluated_at: "2026-12-28T10:50:00+08:00",
          },
          ...prev.alerts,
        ],
      }));
      setChangedKeys(new Set([targetKey]));
      setSimMessage(
        tx(
          "Simulated transition applied in preview mode: OCEAN-ALPHA SOLD_OUT (0 TEU) → AVAILABLE (5 TEU).",
          "预览模式已应用放舱模拟：OCEAN-ALPHA 40HQ 由已售罄 (0 TEU) 变为可订舱 (5 TEU)。"
        )
      );
    } finally {
      setSimulating(false);
    }
  };

  const showOverview = viewMode === "all" || viewMode === "overview";
  const showRadar = viewMode === "all" || viewMode === "radar";
  const scenarioLinks = SCENARIO_DEEP_LINKS[activeScenario.scenario_id] ?? [];
  const locCopy = getLocalizedScenarioCopy(activeScenario.scenario_id, lang);
  const evidence = (text: string) => tx(cleanBackticks(text), cleanBackticks(text), cleanBackticks(text));

  return (
    <div className="space-y-4 text-ink">
      {/* =================================================================== */}
      {/* OVERVIEW MODE: Compact Scenarios Above Fold (1366x768) -> 10 Steps  */}
      {/* =================================================================== */}
      {showOverview && (
        <>
          {/* SECTION 1: 3 One-Click Disruption Demo Scenarios (Merged Read-Only Provenance in Header) */}
          <Panel
            className="!p-4"
            title={tx("Disruption Decision Scenarios", "三大海运异常一键决策演示", "三大海運異常一鍵決策演示")}
            subtitle={tx(
              "Synthetic & retrospective evidence · Read-only monitoring · Zero auto-booking.",
              "合成演示与历史审计 · 只读决策监控 · 严禁自动订舱。",
              "合成演示與歷史審計 · 唯讀決策監控 · 嚴禁自動訂艙。"
            )}
            right={
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-muted">
                  {dataSourceMode === "live_api"
                    ? tx("API Connected", "API 已连接", "API 已連線")
                    : tx("Offline Preview", "离线预览", "離線預覽")}
                </span>
                <button
                  type="button"
                  onClick={() => void fetchAll(selectedLane)}
                  disabled={loading}
                  className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-xs"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
                  {tx("Refresh", "刷新", "重新整理")}
                </button>
              </div>
            }
          >
            {/* 3 Equal-Width Scenario Selectors */}
            <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
              {scenarios.map((sc) => {
                const active = sc.scenario_id === activeScenario.scenario_id;
                const meta = scenarioShortMeta(sc.scenario_id, lang);
                return (
                  <button
                    key={sc.scenario_id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedScenarioId(sc.scenario_id)}
                    className={`rounded-lg border px-3 py-2.5 text-left transition-colors ${
                      active
                        ? "border-accent bg-raised"
                        : "border-divider bg-field hover:border-control-line hover:bg-raised"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`font-mono text-xs font-semibold ${
                          active ? "text-accent" : "text-muted"
                        }`}
                      >
                        {meta.num} · {sc.lane}
                      </span>
                      {active && (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
                      )}
                    </div>
                    <div className="mt-1 text-sm font-semibold text-ink">{tx(meta.title, meta.title, meta.title)}</div>
                    <div className="mt-0.5 text-xs text-secondary">{tx(meta.trigger, meta.trigger, meta.trigger)}</div>
                  </button>
                );
              })}
            </div>

            {/* Live screen-reader announcement on scenario change */}
            <div className="sr-only" aria-live="polite">
              {tx(
                `Selected scenario: ${zhField(activeScenario.title, activeScenario.title_zh)}. Recommended: ${zhField(recommendedOption.label, recommendedOption.label_zh)}. Approval: ${tx(recommendedOption.approval_level, recommendedOption.approval_level)}.`,
                `当前已选场景：${activeScenario.title_zh}，推荐方案：${recommendedOption.label_zh}，审批层级：${tx(recommendedOption.approval_level, recommendedOption.approval_level)}`,
                `目前所選場景：${zhField(activeScenario.title, activeScenario.title_zh)}，推薦方案：${zhField(recommendedOption.label, recommendedOption.label_zh)}，審批層級：${tx(recommendedOption.approval_level, recommendedOption.approval_level)}`,
                `選択：${zhField(activeScenario.title, activeScenario.title_zh)}。推奨：${zhField(recommendedOption.label, recommendedOption.label_zh)}。承認：${tx(recommendedOption.approval_level, recommendedOption.approval_level)}。`,
                `Caso ${zhField(activeScenario.title, activeScenario.title_zh)}. Recomendación ${zhField(recommendedOption.label, recommendedOption.label_zh)}. Aprobación ${tx(recommendedOption.approval_level, recommendedOption.approval_level)}.`
              )}
            </div>

            {/* Executive Decision Summary Card (Fits cleanly within 1366x768 fold!) */}
            <div className="mt-3 rounded-lg border border-divider bg-field p-3.5">
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                <div className="space-y-1.5 lg:col-span-7">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                    <span className="font-mono font-semibold text-accent">
                      {activeScenario.code}
                    </span>
                    <span>·</span>
                    <span>
                      {locCopy
                        ? locCopy.trigger
                        : cleanBackticks(activeScenario.what_happened.trigger_source)}
                    </span>
                  </div>
                  <h3 className="text-sm font-semibold leading-5 text-ink">
                    {cleanBackticks(zhField(recommendedOption.label, recommendedOption.label_zh))}
                  </h3>
                  <p className="text-xs leading-5 text-secondary">
                    {cleanBackticks(
                      zhField(
                        activeScenario.what_happened.headline,
                        activeScenario.what_happened.headline_zh
                      )
                    )}
                  </p>
                  <div className="cc-num flex flex-wrap gap-x-5 gap-y-1 pt-0.5 text-xs">
                    <span className="text-secondary">
                      {tx("Daily Cost: ", "日均成本：", "日均成本：")}
                      <strong className="text-ink">
                        {formatUsd(recommendedOption.estimated_cost_usd)}
                      </strong>
                    </span>
                    <span className="text-secondary">
                      {tx("Fulfillment: ", "履约率：", "履約率：")}
                      <strong className="text-success">
                        {recommendedOption.expected_fulfillment_pct.toFixed(2)}%
                      </strong>
                    </span>
                    <span className="text-secondary">
                      {tx("Net Margin: ", "净毛利率：", "淨毛利率：")}
                      <strong
                        className={
                          recommendedOption.expected_margin_pct < 0
                            ? "text-danger"
                            : "text-success"
                        }
                      >
                        {recommendedOption.expected_margin_pct >= 0 ? "+" : ""}
                        {recommendedOption.expected_margin_pct.toFixed(2)}%
                      </strong>
                    </span>
                  </div>
                </div>

                <div className="flex flex-col justify-between gap-2 border-t border-divider pt-2.5 lg:col-span-5 lg:border-l lg:border-t-0 lg:pl-4 lg:pt-0">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-medium text-muted">
                        {tx("Required Approval", "审批责任", "審批責任")}
                      </span>
                      <ApprovalBadge level={recommendedOption.approval_level} zh={zh} />
                    </div>
                    <p className="text-xs leading-5 text-warning">
                      {locCopy ? locCopy.primaryRisk : cleanBackticks(activeScenario.risks_borne[0])}
                    </p>
                  </div>

                  {onNavigate && scenarioLinks.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {scenarioLinks.map((lnk) => (
                        <button
                          key={`${lnk.page}-${lnk.opts?.subTab ?? ""}-${lnk.opts?.matrixScenario ?? ""}`}
                          type="button"
                          onClick={() => onNavigate(lnk.page, lnk.opts)}
                          className={lnk.primary ? "cc-btn-primary" : "cc-btn-secondary"}
                        >
                          <span>{tx(lnk.label, lnk.labelZh)}</span>
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* 5-Part Complete Decision Packet */}
            <div className="mt-4 space-y-4">
              {/* 1. What Happened */}
              <div className="rounded-lg border border-divider bg-surface p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-muted">
                  <span className="inline-flex items-center gap-2 text-ink">
                    <Info className="h-4 w-4 text-accent" aria-hidden="true" />
                    {tx("1. What Happened", "1. 事件概况", "1. 事件概況")}
                  </span>
                  <span className="font-mono text-muted">{activeScenario.lane}</span>
                </div>
                <p className="mt-2 text-sm leading-6 text-secondary">
                  {locCopy ? locCopy.summary : cleanBackticks(activeScenario.what_happened.summary)}
                </p>
                <div className="mt-3 grid gap-2 border-t border-divider pt-3 text-xs sm:grid-cols-2">
                  <div className="text-secondary">
                    <span className="font-medium text-ink">
                      {tx("Affected Volume: ", "受影响货量：", "受影響貨量：")}
                    </span>
                    {evidence(activeScenario.what_happened.affected_volume)}
                  </div>
                  <div className="text-danger">
                    <span className="font-medium">
                      {tx("Unmitigated Baseline: ", "无补救基线影响：", "無補救基線影響：")}
                    </span>
                    {evidence(activeScenario.what_happened.baseline_impact)}
                  </div>
                </div>
              </div>

              {/* 2. Quantified Options Table + Bar Chart */}
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                <div className="rounded-lg border border-divider bg-surface p-4 xl:col-span-8">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="inline-flex items-center gap-2 text-sm font-semibold text-ink">
                      <Compass className="h-4 w-4 text-accent" aria-hidden="true" />
                      {tx("2. Quantified Options Comparison", "2. 量化备选方案对比")}
                    </h3>
                    <span className="text-xs text-muted">
                      {tx("Includes approval tier & CVaR95 tail risk", "含审批层级与 CVaR95 尾部风险")}
                    </span>
                  </div>
                  <div className="table-wrapper-matrix">
                    <table className="cc-table cc-num min-w-[640px]">
                      <thead>
                        <tr>
                          <th scope="col" className="text-left">
                            {tx("Option", "方案")}
                          </th>
                          <th scope="col" className="text-right">
                            {tx("Daily Cost", "日均成本")}
                          </th>
                          <th scope="col" className="text-right">
                            {tx("Transit Δ", "船期变化")}
                          </th>
                          <th scope="col" className="text-right">
                            {tx("Fulfillment", "履约率")}
                          </th>
                          <th scope="col" className="text-right">
                            {tx("Net Margin", "净毛利")}
                          </th>
                          <th scope="col" className="text-right">
                            CVaR95/d
                          </th>
                          <th scope="col" className="text-left">
                            {tx("Approval", "审批权限")}
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-divider">
                        {activeScenario.options.map((opt) => (
                          <tr
                            key={opt.option_id}
                            className={opt.recommended ? "bg-raised" : ""}
                          >
                            <th scope="row" className="px-3 py-2.5 text-left font-normal">
                              <div className="flex items-center gap-2 font-medium text-ink">
                                {opt.recommended && (
                                  <CheckCircle2
                                    className="h-3.5 w-3.5 shrink-0 text-success"
                                    aria-hidden="true"
                                  />
                                )}
                                <span>{cleanBackticks(zhField(opt.label, opt.label_zh))}</span>
                              </div>
                            </th>
                            <td className="px-3 py-2.5 text-right whitespace-nowrap text-ink">
                              {formatUsd(opt.estimated_cost_usd)}
                            </td>
                            <td className="px-3 py-2.5 text-right whitespace-nowrap text-secondary">
                              {opt.transit_delta_days >= 0
                                ? `+${opt.transit_delta_days}d`
                                : `${opt.transit_delta_days}d`}
                            </td>
                            <td className="px-3 py-2.5 text-right whitespace-nowrap text-ink">
                              {opt.expected_fulfillment_pct.toFixed(2)}%
                            </td>
                            <td
                              className={`px-3 py-2.5 text-right font-medium whitespace-nowrap ${
                                opt.expected_margin_pct < 0
                                  ? "text-danger"
                                  : "text-success"
                              }`}
                            >
                              {opt.expected_margin_pct >= 0 ? "+" : ""}
                              {opt.expected_margin_pct.toFixed(2)}%
                            </td>
                            <td className="px-3 py-2.5 text-right font-semibold whitespace-nowrap text-ink">
                              {formatUsd(opt.cvar95_risk_usd)}
                            </td>
                            <td className="px-3 py-2.5 text-left">
                              <ApprovalBadge level={opt.approval_level} zh={zh} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="rounded-lg border border-divider bg-surface p-4 xl:col-span-4">
                  <div className="mb-2 text-xs font-semibold text-ink">
                    {tx("Daily Cost vs Fulfillment %", "日均成本 vs 履约率对比")}
                  </div>
                  <div className="h-52 w-full rounded-lg bg-plot p-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={optionChartData}
                        margin={{ top: 8, right: 6, left: -12, bottom: 0 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke={CHART_COLORS.grid} />
                        <XAxis dataKey="name" tick={CHART_AXIS_TICK} />
                        <YAxis yAxisId="left" tick={CHART_AXIS_TICK} />
                        <YAxis
                          yAxisId="right"
                          orientation="right"
                          domain={[0, 100]}
                          tick={CHART_AXIS_TICK}
                        />
                        <Tooltip {...CHART_TOOLTIP_STYLE} />
                        <Legend wrapperStyle={{ fontSize: 12, color: CHART_COLORS.tickInk }} />
                        <Bar
                          yAxisId="left"
                          dataKey="costUsd"
                          name={tx("Daily Cost ($)", "日均成本 ($)")}
                          fill={CHART_COLORS.accent}
                          radius={[3, 3, 0, 0]}
                          isAnimationActive={false}
                        />
                        <Bar
                          yAxisId="right"
                          dataKey="fulfillmentPct"
                          name={tx("Fulfillment (%)", "履约率 (%)")}
                          fill={CHART_COLORS.neutralSeries}
                          radius={[3, 3, 0, 0]}
                          isAnimationActive={false}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <details className="mt-2 text-xs leading-5 text-muted" open={lang === "en"}>
                    <summary>{tx("Raw audit notes", "审计原文", "稽核原文")}</summary>
                    {cleanBackticks(activeScenario.audit_grounding)}
                  </details>
                </div>
              </div>

              {/* 3. Why Recommended + 4. Risks Borne + 5. Read-Only Mandatory Human Approvals */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <div className="rounded-lg border border-divider bg-field p-4">
                  <h3 className="flex items-center gap-2 text-xs font-semibold text-success">
                    <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {tx("3. Why Recommended", "3. 推荐依据")}
                  </h3>
                  <div className="mt-2 text-xs font-semibold text-ink">
                    {cleanBackticks(
                      zhField(
                        activeScenario.why_recommended.recommended_option_label,
                        recommendedOption.label_zh
                      )
                    )}
                  </div>
                  <ul className="mt-2 space-y-2 text-xs leading-5 text-secondary">
                    {(locCopy ? locCopy.rationale : activeScenario.why_recommended.rationale_points).map((pt) => (
                      <li key={pt} className="flex items-start gap-2">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-success" aria-hidden="true" />
                        <span>{cleanBackticks(pt)}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-lg border border-divider bg-field p-4">
                  <h3 className="flex items-center gap-2 text-xs font-semibold text-warning">
                    <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {tx("4. Risks Borne & Honest Limitations", "4. 承担风险与诚实局限", "4. 承擔風險與誠實局限")}
                  </h3>
                  <ul className="mt-2.5 space-y-2 text-xs leading-5 text-secondary">
                    {locCopy ? (
                      <li className="flex items-start gap-2">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                        <span>{locCopy.primaryRisk}</span>
                      </li>
                    ) : (
                      activeScenario.risks_borne.map((risk) => (
                        <li key={risk} className="flex items-start gap-2">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                          <span>{cleanBackticks(risk)}</span>
                        </li>
                      ))
                    )}
                  </ul>
                  {locCopy && (
                    <details className="cc-details mt-2.5 border-t border-divider pt-2 text-xs text-muted">
                      <summary className="font-medium text-secondary">
                        {tx("Raw audit notes", "查看原始英文审计说明", "檢視原始英文審計說明")}
                      </summary>
                      <ul className="mt-1.5 space-y-1">
                        {activeScenario.risks_borne.map((risk) => (
                          <li key={risk}>{cleanBackticks(risk)}</li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>

                <div className="rounded-lg border border-divider bg-field p-4">
                  <h3 className="flex items-center gap-2 text-xs font-semibold text-ink">
                    <ClipboardCheck className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
                    {tx("5. Mandatory Human Approvals (Read-Only)", "5. 必须人工审批清单（只读）", "5. 必須人工審批清單（唯讀）")}
                  </h3>
                  <div className="mt-2.5 space-y-2.5">
                    {activeScenario.human_approvals.map((item, idx) => {
                      const locAppr = locCopy?.approvals[idx];
                      return (
                        <div
                          key={item.approval_id}
                          className="rounded-lg border border-divider bg-surface p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-ink">
                              {locAppr ? locAppr.role : item.role}
                            </span>
                            <ApprovalBadge
                              level={tx("Manual Sign-Off", "必须人工签核", "必須人工簽核")}
                              zh={zh}
                            />
                          </div>
                          <p className="mt-1.5 leading-5 text-secondary">
                            {locAppr ? locAppr.item : cleanBackticks(item.decision_item)}
                          </p>
                          <p className="mt-1 text-xs text-muted">
                            {tx("Trigger: ", "触发条件：", "觸發條件：")}
                            {locAppr ? locAppr.trigger : cleanBackticks(item.threshold_or_trigger)}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>
          </Panel>

          {/* SECTION 2: 10-Step End-to-End Freight Forwarding Workflow (Below Scenarios) */}
          <Panel
            title={tx("10-Step End-to-End Freight Forwarding Workflow", "海运货代十步全流程与系统映射")}
            subtitle={tx(
              `${workflow.lane_context} — Separates scenario-triggered steps from the step currently inspected.`,
              `${workflow.lane_context} — 区分当前场景涉及步骤与当前查看步骤，点击任一步查看单证与审批边界。`, undefined,
              `${workflow.lane_context} · 対象工程と閲覧中の工程を区別します。`,
              `${workflow.lane_context} · Se distinguen las etapas afectadas de la consultada.`
            )}
            right={
              <div className="flex items-center gap-4 text-xs text-muted">
                <span className="inline-flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-success" aria-hidden="true" />
                  {tx("Triggered by scenario", "当前场景涉及")}
                </span>
                <span className="inline-flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-accent" aria-hidden="true" />
                  {tx("Inspecting", "正在查看")}
                </span>
              </div>
            }
          >
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
              {workflow.steps.map((step) => {
                const isSelected = step.step_number === activeStep.step_number;
                const isScenarioActive = activeScenario.workflow_steps_triggered.includes(
                  step.step_number
                );
                return (
                  <button
                    key={step.step_id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => setSelectedStepNum(step.step_number)}
                    className={`flex flex-col justify-between rounded-lg border p-3 text-left transition-colors ${
                      isSelected
                        ? "border-accent bg-raised"
                        : "border-divider bg-field hover:border-control-line"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`font-mono text-xs font-semibold ${
                          isSelected ? "text-accent" : "text-muted"
                        }`}
                      >
                        {String(step.step_number).padStart(2, "0")}
                      </span>
                      {isScenarioActive && (
                        <span
                          title={tx("Triggered in selected scenario", "当前演示场景涉及", "目前演示場景涉及")}
                          className="inline-flex items-center gap-1 text-xs text-success"
                        >
                          <span className="h-1.5 w-1.5 rounded-full bg-success" aria-hidden="true" />
                          {tx("Active", "涉及", "涉及")}
                        </span>
                      )}
                    </div>
                    <div className="mt-1.5 text-sm font-medium text-ink">
                      {zhField(step.name, step.name_zh)}
                    </div>
                    <div className="mt-2 text-xs text-muted">
                      {step.chain_copilot_modules.join(" · ")}
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Single Selected Step Detail Drawer */}
            <div className="mt-4 grid grid-cols-1 gap-4 rounded-lg border border-divider bg-field p-4 lg:grid-cols-3">
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <Layers className="h-4 w-4 text-accent" aria-hidden="true" />
                  {tx(
                    `Step ${activeStep.step_number}: ${zhField(activeStep.name, activeStep.name_zh)}`,
                    `步骤 ${activeStep.step_number}：${activeStep.name_zh}`, undefined,
                    `工程 ${activeStep.step_number}：${zhField(activeStep.name, activeStep.name_zh)}`,
                    `Etapa ${activeStep.step_number}: ${zhField(activeStep.name, activeStep.name_zh)}`
                  )}
                </div>
                <p className="text-xs leading-5 text-secondary">
                  {cleanBackticks(zhField(activeStep.summary, activeStep.summary_zh))}
                </p>
                <div className="pt-1 text-xs text-muted">
                  <span className="font-medium text-ink">
                    {tx("Owner: ", "负责岗位：")}
                  </span>
                  {evidence(activeStep.primary_owner)} ·{" "}
                  <span className="font-medium text-ink">
                    {tx("Phase: ", "阶段：")}
                  </span>
                  {evidence(activeStep.phase)}
                </div>
                {onNavigate && (
                  <div className="flex flex-wrap gap-2 pt-2">
                    {activeStep.chain_copilot_modules.map((mod) => {
                      const target = moduleTarget(mod);
                      return (
                        <button
                          key={mod}
                          type="button"
                          onClick={() => onNavigate(target.page, target.opts)}
                          className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-xs"
                        >
                          <span>{mod}</span>
                          <ArrowRight className="h-3 w-3" aria-hidden="true" />
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="space-y-2">
                <div className="text-xs font-semibold text-ink">
                  {tx("Input Documents & Automated Checks", "输入单证与自动核查动作")}
                </div>
                <ul className="space-y-1 text-xs text-secondary">
                  {activeStep.input_documents.map((doc) => (
                    <li key={doc} className="flex items-start gap-2">
                      <ArrowRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted" aria-hidden="true" />
                      <span>{evidence(doc)}</span>
                    </li>
                  ))}
                </ul>
                <div className="pt-1 text-xs font-semibold text-success">
                  {tx("Automated Assistance", "系统自动辅助")}
                </div>
                <ul className="space-y-1 text-xs text-secondary">
                  {activeStep.automated_actions.map((act) => (
                    <li key={act} className="flex items-start gap-2">
                      <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success" aria-hidden="true" />
                      <span>{evidence(act)}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="flex flex-col justify-between rounded-lg border border-warning bg-warning-bg p-3.5">
                <div>
                  <div className="flex items-center gap-2 text-xs font-semibold text-warning">
                    <UserCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {tx("Human Approval Boundary", "人工审批边界")}
                  </div>
                  <p className="mt-2 text-xs leading-5 text-ink">
                    {evidence(activeStep.human_approval_boundary)}
                  </p>
                </div>
                <div className="mt-3 border-t border-divider pt-2 text-xs text-secondary">
                  {evidence(workflow.approval_governance_note)}
                </div>
              </div>
            </div>
          </Panel>
        </>
      )}

      {/* =================================================================== */}
      {/* RADAR MODE: Single-Row Toolbar + Compact KPIs -> Table Header y<=340 */}
      {/* =================================================================== */}
      {showRadar && (
        <Panel className="!p-4">
          {/* Compact Single-Row Radar Toolbar (replaces multi-line title+subtitle block) */}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-lg border border-divider bg-field p-0.5">
                {(radar.available_lanes ?? ["CNTXG-DEHAM", "CNTXG-NLRTM"]).map((lane) => (
                  <button
                    key={lane}
                    type="button"
                    aria-pressed={selectedLane === lane}
                    onClick={() => setSelectedLane(lane)}
                    className={`rounded-md px-2.5 py-1 font-mono text-xs font-medium transition-colors ${
                      selectedLane === lane
                        ? "bg-raised text-ink"
                        : "text-muted hover:text-ink"
                    }`}
                  >
                    {lane}
                  </button>
                ))}
              </div>
              <span className="text-xs text-secondary">
                {tx(
                  "Synthetic feed · Read-only · Zero auto-booking",
                  "合成数据 · 只读监控 · 严禁自动订舱",
                  "合成資料 · 唯讀監控 · 嚴禁自動訂艙"
                )}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void fetchAll(selectedLane)}
                disabled={loading}
                className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-xs"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
                {tx("Refresh", "刷新", "重新整理")}
              </button>
              <button
                type="button"
                onClick={() => void handleSimulateSlotRelease()}
                disabled={simulating}
                className="cc-btn-primary !min-h-[2rem] !px-3 !py-1 !text-xs"
              >
                <Radar className={`h-3.5 w-3.5 ${simulating ? "animate-spin" : ""}`} aria-hidden="true" />
                {tx("Simulate Slot Release", "模拟放舱跃迁", "模擬放艙躍遷")}
              </button>
            </div>
          </div>
          {/* Live Transition Announcement */}
          {simMessage && (
            <div
              role="status"
              aria-live="polite"
              className="mb-3 rounded-lg border border-success bg-success-bg px-3.5 py-2 text-xs text-ink"
            >
              {simMessage}
            </div>
          )}

          {/* Compact 1-Row Summary Strip (keeps table header high in viewport) */}
          <div className="cc-num mb-3 grid grid-cols-1 min-[420px]:grid-cols-2 gap-4 lg:grid-cols-4">
            <div className="rounded-lg border border-divider bg-field px-3 py-2">
              <div className="text-xs text-muted">{tx("Available Sailings", "可用航次")}</div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-2">
                <span className="text-xl font-semibold text-success">
                  {radar.summary.available_sailings}
                </span>
                <span className="text-xs text-muted">
                  / {radar.summary.monitored_sailings} ({radar.summary.low_stock_sailings}{" "}
                  {tx("low", "低库存")} · {radar.summary.sold_out_sailings}{" "}
                  {tx("sold out", "售罄")})
                </span>
              </div>
            </div>

            <div className="rounded-lg border border-divider bg-field px-3 py-2">
              <div className="text-xs text-muted">{tx("Active Alerts", "活跃跃迁告警")}</div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-2">
                <span className="text-xl font-semibold text-danger">
                  {radar.summary.active_alerts}
                </span>
                <span className="text-xs text-muted">
                  {radar.summary.suppressed_by_cooldown} {tx("cooldown suppressed", "条冷却抑制")}
                </span>
              </div>
            </div>

            <div className="rounded-lg border border-divider bg-field px-3 py-2">
              <div className="text-xs text-muted">{tx("Top Alternate", "首选备选船司")}</div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-2">
                <span className="font-mono text-xl font-semibold text-ink">
                  {radar.alternative_carriers[0]?.carrier_code ?? "—"}
                </span>
                {radar.alternative_carriers[0] && (
                  <span className="text-xs text-secondary">
                    {tx("Score", "评分")} {radar.alternative_carriers[0].composite_score.toFixed(1)}
                  </span>
                )}
              </div>
            </div>

            <div className="rounded-lg border border-divider bg-field px-3 py-2">
              <div className="text-xs text-muted">{tx("Alternate Rate", "备选参考运价")}</div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-2">
                <span className="text-xl font-semibold text-ink">
                  {radar.alternative_carriers[0]
                    ? `${formatUsd(radar.alternative_carriers[0].rate_usd)}/FEU`
                    : "—"}
                </span>
                <span className="text-xs text-muted">{radar.lane}</span>
              </div>
            </div>
          </div>

          {/* Status Filter Strip */}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-muted">{tx("Filter:", "状态筛选：")}</span>
              {(["ALL", "AVAILABLE", "LOW_STOCK", "SOLD_OUT", "CANCELLED"] as const).map((st) => (
                <button
                  key={st}
                  type="button"
                  aria-pressed={statusFilter === st}
                  onClick={() => setStatusFilter(st)}
                  className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                    statusFilter === st
                      ? "border-accent bg-raised text-ink"
                      : "border-divider bg-field text-muted hover:text-ink"
                  }`}
                >
                  {st === "ALL" ? tx("All", "全部") : statusDisplayLabel(st, tx)}
                </button>
              ))}
            </div>
            <span className="font-mono text-xs text-muted">
              {dataSourceMode === "live_api"
                ? tx("Synthetic · API", "合成数据 · API 实时")
                : tx("Synthetic · Preview", "合成数据 · 预览")}
            </span>
          </div>

          {/* Sailing Availability Table */}
          {filteredSailings.length === 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-divider bg-field p-4 text-xs text-secondary">
              <span>
                {tx("No monitored sailings match the selected status filter.", "当前状态下暂无匹配的监测航次。")}
              </span>
              <button
                type="button"
                onClick={() => setStatusFilter("ALL")}
                className="cc-btn-secondary !min-h-[2rem] !px-2.5 !py-1 !text-xs"
              >
                {tx("Clear filter", "清除筛选")}
              </button>
            </div>
          ) : (
            <div
              tabIndex={0}
              role="region"
              aria-label={tx("Carrier sailing slot availability table", "承运人放舱监测表")}
              className="table-wrapper-matrix"
            >
              <table className="cc-table cc-num min-w-[780px]">
                <thead>
                  <tr>
                    <th scope="col" className="text-left">
                      {tx("Carrier / Loop", "承运人 / 航线环")}
                    </th>
                    <th scope="col" className="text-left">
                      {tx("Vessel / Voyage", "船名 / 航次")}
                    </th>
                    <th scope="col" className="text-left">
                      ETD / ETA
                    </th>
                    <th scope="col" className="text-left">
                      {tx("Equip", "箱型")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Remaining TEU", "余舱 TEU")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Rate (USD)", "运价 (USD)")}
                    </th>
                    <th scope="col" className="text-right">
                      {tx("Reliability", "准班率")}
                    </th>
                    <th scope="col" className="text-left">
                      {tx("Transition & Status", "状态变化")}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-divider">
                  {filteredSailings.map((row) => {
                    const isChanged = changedKeys.has(row.sailing_key);
                    const unchanged = row.previous_status === row.slot_status;
                    return (
                      <tr
                        key={row.sailing_key}
                        className={isChanged ? "bg-raised" : ""}
                      >
                        <th scope="row" className="px-3 py-2.5 text-left font-normal">
                          <div className="font-medium text-ink">{row.carrier_name}</div>
                          <div className="font-mono text-xs text-muted">
                            {row.carrier_code} · {row.service_loop}
                          </div>
                        </th>
                        <td className="px-3 py-2.5">
                          <div className="text-ink">{row.vessel}</div>
                          <div className="font-mono text-xs text-muted">Voy {row.voyage}</div>
                        </td>
                        <td className="px-3 py-2.5 font-mono text-xs text-ink">
                          <div>{row.etd}</div>
                          <div className="text-secondary">
                            ETA {row.eta} ({row.transit_days}d)
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono text-ink">
                          {row.equipment_type}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono font-semibold text-ink">
                          {row.remaining_teu === null
                            ? tx("Unknown", "待核")
                            : `${row.remaining_teu} / ${row.required_teu}`}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono text-ink">
                          <div>{formatUsd(row.rate_usd)}</div>
                          <div className="text-xs text-muted">{row.rate_type}</div>
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono text-secondary">
                          {Math.round(row.reliability_score * 100)}%
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap items-center gap-2">
                            {unchanged ? (
                              <span className="text-xs text-muted">
                                {tx("No change ·", "无变化 ·")}
                              </span>
                            ) : (
                              <span className="text-xs text-secondary">
                                {statusDisplayLabel(row.previous_status, tx)} →
                              </span>
                            )}
                            <SlotStatusBadge status={row.slot_status} tx={tx} />
                            {isChanged && (
                              <span className="rounded border border-accent bg-field px-1.5 py-0.5 text-xs font-medium text-accent">
                                {tx("Updated", "刚更新", "剛更新")}
                              </span>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Bottom 1:1 Grid: Alerts Stream (3px Severity Rail) + Ranked Alternate Carriers */}
          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-divider bg-field p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <Bell className="h-4 w-4 text-muted" aria-hidden="true" />
                  {tx("State-Transition Alert Stream", "状态跃迁告警流")}
                </h3>
                <span className="font-mono text-xs text-muted">
                  {tx("Quiet 22:00–08:00 · 30m Cooldown", "静默 22:00–08:00 · 30m 冷却")}
                </span>
              </div>
              <div className="space-y-2.5">
                {radar.alerts.map((alrt) => (
                  <div
                    key={alrt.alert_id}
                    className={`rounded-lg border border-divider border-l-2 bg-surface p-3 text-xs ${severityRailColor(
                      alrt.severity
                    )}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <SeverityBadge severity={alrt.severity} tx={tx} />
                        <span className="min-w-0 font-mono text-xs font-semibold text-ink [overflow-wrap:anywhere]">
                          {alrt.transition_type}
                        </span>
                      </div>
                      <span className="font-mono text-xs text-muted">
                        {alrt.carrier_code} · ETD {alrt.etd}
                      </span>
                    </div>
                    <p className="mt-1.5 leading-5 text-secondary">{lang === "en" ? cleanBackticks(alrt.reason) : (
                      <>{alrt.previous_teu ?? "—"} → {alrt.current_teu ?? "—"} TEU · {tx("Required", "需求", "需求", "必要", "Requerido")} {alrt.required_teu} TEU</>
                    )}</p>
                    <p className="mt-1 leading-5 text-ink">
                      <span className="text-muted">{tx("Next: ", "建议动作：")}</span>
                      {evidence(alrt.recommended_next_step)}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-divider bg-field p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <Compass className="h-4 w-4 text-accent" aria-hidden="true" />
                  {tx("Ranked Alternate Carrier Routing", "备选船司综合排序")}
                </h3>
                <span className="text-xs text-muted">
                  {tx("Coverage + Rate + Reliability + Transit", "覆盖率 + 运价 + 准班率 + 航程")}
                </span>
              </div>
              <div className="space-y-2.5">
                {radar.alternative_carriers.map((alt, index) => (
                  <div
                    key={`${alt.carrier_code}-${alt.voyage}-${alt.equipment_type}`}
                    className={`rounded-lg border p-3 text-xs ${
                      index === 0
                        ? "border-control-line bg-raised"
                        : "border-divider bg-surface"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-semibold text-ink">
                        #{index + 1} {alt.carrier_name}{" "}
                        <span className="font-mono font-normal text-muted">
                          ({alt.vessel} / {alt.voyage})
                        </span>
                      </div>
                      <span className="cc-num rounded border border-divider bg-field px-2 py-0.5 font-mono text-xs font-semibold text-ink">
                        {tx("Score", "评分")} {alt.composite_score.toFixed(1)}
                      </span>
                    </div>
                    <p className="mt-1.5 leading-5 text-secondary">{lang === "en" ? cleanBackticks(alt.rationale) : (
                      <>{alt.service_loop} · {alt.remaining_teu ?? "—"} TEU · {tx("Coverage", "覆盖率", "覆蓋率")} {(alt.coverage_ratio * 100).toFixed(0)}% · {formatUsd(alt.rate_usd)}/FEU · Δ {formatUsd(alt.rate_delta_vs_benchmark_usd)} · {tx("Reliability", "准班率", "準班率")} {(alt.reliability_score * 100).toFixed(0)}%</>
                    )}</p>
                    <div className="cc-num mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                      <span>
                        ETD <strong className="font-mono text-ink">{alt.etd}</strong> ·{" "}
                        {alt.transit_days}d
                      </span>
                      <ApprovalBadge level={alt.approval_tier} zh={zh} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </Panel>
      )}
    </div>
  );
}

export default CarrierSlotRadarPanel;
