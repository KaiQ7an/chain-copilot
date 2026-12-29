export type RiskLevel = "High" | "Medium" | "Low";

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  llm_provider_configured: string;
  llm_effective_mode: "openai" | "offline" | string;
  openai_key_present: boolean;
  llm_timeout_seconds: number;
  embedding_backend: string;
  embedding_mode: string;
  rag_thresholds: {
    vector_min_sim_online: number;
    vector_min_sim_offline: number;
    bm25_min_score: number;
  };
  data_source: string;
  model_ready: boolean;
  db_ready: boolean;
}

export interface OrderRecord {
  order_id: string;
  "Order Id"?: number;
  order_date?: string;
  "Shipping Mode": string;
  "Days for shipment (scheduled)": number;
  "Order Region": string;
  Market: string;
  "Category Name": string;
  "Department Name": string;
  "Customer Segment": string;
  Type: string;
  "Order Item Quantity": number;
  Sales: number;
  "Order Item Discount Rate": number;
  "Order Item Product Price": number;
  item_count?: number;
  Late_delivery_risk: number;
  raw_late_prob?: number;
  calibrated_late_prob?: number;
  risk_level?: RiskLevel;
}

export interface ShapComponent {
  feature: string;
  value: string | number;
  shap_value: number;
  direction: "increases_risk" | "reduces_risk";
}

export interface OrderPrediction {
  order_id: string;
  raw_late_prob: number;
  calibrated_late_prob: number;
  risk_level: RiskLevel;
  base_log_odds: number;
  actionable_shap: {
    group_label: string;
    shipping_mode: string;
    scheduled_days: number;
    combined_shap_value: number;
    direction: "increases_risk" | "reduces_risk";
    components: ShapComponent[];
  };
  contextual_shap: ShapComponent[];
  escalation_required: boolean;
  sop_reference: string;
}

export interface AssociationalCounterfactual {
  order_id: string;
  estimate_type: string;
  confounding_caveat: string;
  baseline_shipping_mode: string;
  baseline_scheduled_days: number;
  counterfactual_shipping_mode: string;
  derived_scheduled_days: number;
  baseline_raw_prob: number;
  baseline_calibrated_prob: number;
  counterfactual_raw_prob: number;
  counterfactual_calibrated_prob: number;
  calibrated_prob_delta: number;
  counterfactual_risk_level: RiskLevel;
}

export interface OrderInspectResponse {
  order: OrderRecord;
  prediction: OrderPrediction;
  allowed_upgrade_tiers: string[];
  associational_counterfactuals: AssociationalCounterfactual[];
  confounding_caveat: string;
}

export interface CalibrationBin {
  bin: string;
  bin_center: number;
  mean_predicted: number;
  fraction_positive: number;
  count: number;
}

export interface ModelMetricRow {
  model: string;
  roc_auc: number;
  pr_auc: number;
  f1: number;
  precision: number;
  recall: number;
  accuracy: number;
  brier_score: number;
  ece: number;
  calibration_curve: CalibrationBin[];
}

export interface SensitivityScenario {
  penalty_multiplier: number;
  status: string;
  baseline_loss_usd: number;
  cp_sat_loss_usd: number | null;
  cp_sat_savings_usd: number | null;
  cp_sat_reroute_rate_pct: number | null;
  bang_for_buck_loss_usd: number | null;
  bang_for_buck_savings_usd: number | null;
  risk_first_savings_usd: number | null;
  cp_sat_gain_over_strong_greedy_usd: number | null;
}

export interface RagSubsetMetrics {
  cases: number;
  recall_at_1?: number;
  recall_at_3?: number;
  all_expected_sops_in_top3?: number;
  mrr?: number;
  false_abstention_rate?: number;
  abstention_rate?: number;
  false_answer_rate?: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
}

export interface ShippingOption {
  shipping_mode: string;
  tier_rank: number;
  base_upgrade_cost_usd: number;
  daily_capacity: number;
  carrier_label: string;
}

export interface MetricsResponse {
  kpis: {
    operational_orders: number;
    high_risk_count: number;
    medium_risk_count: number;
    low_risk_count: number;
    observed_late_rate_pct: number;
    avg_calibrated_risk_pct: number;
    revenue_at_risk_usd: number;
  };
  data_prep_report: {
    data_source: string;
    leakage_audit_passed: boolean;
    aggregation_stats: {
      raw_rows: number;
      raw_unique_orders: number;
      dropped_conflicting_orders: number;
      clean_orders: number;
    };
    splits: {
      train: { orders: number; late_rate: number; date_min: string; date_max: string };
      val_calibration: { orders: number; late_rate: number; date_min: string; date_max: string };
      test: { orders: number; late_rate: number; date_min: string; date_max: string };
    };
    shipping_mode_schedule_audit: {
      mapping: Record<string, number>;
    };
  } | null;
  model_metrics: {
    split_protocol: string;
    calibration_note: string;
    selected_model: string;
    models: ModelMetricRow[];
    global_shap_importance: { feature: string; group: string; mean_abs_shap: number }[];
  } | null;
  causal_ipw: {
    test_orders_evaluated: number;
    propensity_model: string;
    propensity_clip_fraction: number;
    transitions: {
      from_mode: string;
      to_mode: string;
      n_control: number;
      n_treated: number;
      naive_unadjusted_ate: number;
      xgb_associational_ate: number;
      ipw_adjusted_ate: number;
      aipw_doubly_robust_ate: number;
      aipw_ci_95: [number, number];
      max_smd_before_ipw: number;
      max_smd_after_ipw: number;
    }[];
    methodology_caveat: string;
  } | null;
  optimizer_sensitivity: {
    batch_size: number;
    total_budget_usd: number;
    scenarios: SensitivityScenario[];
  } | null;
  rag_eval: {
    benchmark_type: string;
    benchmark_note: string;
    embedding_mode: string;
    embedding_backend: string;
    fixed_abstention_thresholds: {
      source?: string;
      vector_sim_threshold: number;
      bm25_score_threshold: number;
    };
    total_cases: number;
    modes: Record<string, Record<string, RagSubsetMetrics>>;
  } | null;
  shipping_options: ShippingOption[];
}

export interface PlanSummary {
  feasible: boolean;
  status?: string;
  runtime_ms?: number;
  mean_late_probability: number;
  market_upgrade_usage: Record<string,number>;
  strategy: string;
  total_expected_loss_usd: number;
  total_upgrade_cost_usd: number;
  expected_savings_usd: number;
  upgraded_orders: number;
  reroute_rate_pct: number;
  tier_usage: Record<string, number>;
}

export interface BatchAllocationRow {
  greedy_mode:string;
  order_hour:number;
  unseen_category:boolean;
  options:Record<string,{upgrade_cost_usd:number;calibrated_prob:number;expected_loss_cents:number}>;
  order_id: string;
  market: string;
  order_region: string;
  category: string;
  sales_usd: number;
  penalty_usd: number;
  current_mode: string;
  recommended_mode: string;
  upgraded: boolean;
  upgrade_cost_usd: number;
  baseline_calibrated_prob: number;
  new_calibrated_prob: number;
  expected_loss_reduction_usd: number;
}

export interface BatchOptimizeResponse {
  status: string;
  replay_day?:string;
  waves?:number[];
  decision_differences?:number;
  estimate_type: string;
  confounding_caveat: string;
  batch_size: number;
  constraints: {
    total_budget_usd: number;
    penalty_multiplier: number;
    shared_capacities: Record<string, number>;
    operational_constraints_enabled?: boolean;
    cutoff_hours?: Record<string, number> | null;
    cutoff_blocked_candidates?: number;
    market_express_cap?: number | null;
    constraint_families_count?: number;
  };
  conflict_diagnosis: string[];
  baseline: PlanSummary;
  cp_sat: PlanSummary | null;
  bang_for_buck_greedy: PlanSummary | null;
  risk_first_greedy: PlanSummary | null;
  combinatorial_gain_vs_strong_greedy_usd: number | null;
  combinatorial_gain_vs_naive_greedy_usd?: number | null;
  allocations: BatchAllocationRow[];
  sensitivity?: {
    batch_size: number;
    total_budget_usd: number;
    scenarios: SensitivityScenario[];
  };
  solver_metadata: {
    engine: string;
    cost_scale: number;
    cp_sat_status: string;
    solve_time_ms: number;
  };
}

export interface TraceStep {
  step: number;
  stage: string;
  status: "ok" | "warning" | "error" | "degraded" | "abstained";
  summary: string;
  latency_ms: number;
}

export interface SOPCitation {
  chunk_id: string;
  sop_id: string;
  sop_title: string;
  section: string;
  section_title: string;
  citation: string;
  source_file: string;
  source?: string;
  version?: string;
  scope?: string;
  content: string;
  rrf_score: number;
  vector_similarity: number | null;
  bm25_score: number | null;
  vector_rank: number | null;
  bm25_rank: number | null;
  tfidf_score?: number | null;
  rerank_score?: number | null;
}

export interface StructuredOrderContext {
  status: "linked" | "not_found" | "none" | string;
  order_id: string | null;
  region?: string | null;
  market?: string | null;
  category?: string | null;
  customer_segment?: string | null;
  shipping_mode?: string | null;
  sales_usd?: number | null;
  calibrated_late_prob?: number | null;
  risk_level?: RiskLevel | null;
  summary: string;
}

export interface ReferencedSOPItem {
  sop_id: string;
  chunk_id: string;
  citation: string;
  title: string;
  version: string;
  scope: string;
  source?: string;
}

export interface StructuredCopilotAnswer {
  current_question: string;
  order_context: StructuredOrderContext;
  referenced_sops: ReferencedSOPItem[];
  actionable_options: string[];
  applicability_conditions: string[];
  risks_and_assumptions: string[];
  supervisor_approval_required: boolean;
  approval_reason: string;
}

export interface CopilotResponse {
  answer: string;
  structured_answer?: StructuredCopilotAnswer | null;
  language: string;
  provider_used: string;
  model_used: string;
  degraded: boolean;
  fallback_reason: string | null;
  failure_modes: string[];
  abstained: boolean;
  abstention_type?: "out_of_scope" | "insufficient_info" | "unauthorized_or_false_premise" | string | null;
  abstention_reason: string | null;
  safety_flags?: string[];
  retrieval_mode?: string;
  embedding_mode: string;
  embedding_error: string | null;
  raw_gate_signals: {
    max_vector_sim: number;
    vector_threshold: number;
    max_bm25: number;
    bm25_threshold: number;
    max_tfidf?: number;
    top_rerank_score?: number;
    rerank_threshold?: number;
    matched_concepts?: string[];
  };
  execution_trace: TraceStep[];
  citations: SOPCitation[];
  order: OrderRecord | null;
  prediction: OrderPrediction | null;
  optimization: BatchOptimizeResponse | null;
  total_latency_ms: number;
}

export interface OnlinePolicySummary {
  policy_id: string;
  display_name: string;
  family: string;
  mean_daily_cost_usd: number;
  mean_solver_obj_usd: number;
  savings_vs_myopic_usd_per_day: number;
  savings_vs_myopic_pct: number;
  same_objective_accounting_recovery_pct: number | null;
  cross_objective_risk_ref_gap_closure_pct: number | null;
  gap_closure_cost_pct: number | null;
  gap_closure_obj_pct: number;
  empirical_accounting_cost_ratio: number;
  empirical_risk_obj_ratio: number;
  competitive_ratio_cost: number;
  competitive_ratio_obj: number;
  daily_loss_cvar95_usd: number;
  fulfillment_rate_pct: number;
  vip_fulfillment_rate_pct: number;
  early_exhaustion_rate_pct: number;
  decision_latency_p50_ms: number | null;
  decision_latency_p95_ms: number | null;
  day_solve_p95_ms?: number | null;
  days_cheaper_than_cpsat_ref?: number | null;
  solver_status_counts?: Record<string, number> | null;
  nonzero_gap_days?: number;
  max_mip_gap?: number | null;
  constraint_violations: number;
  wilcoxon_p_value_vs_myopic: number | null;
  wilcoxon_p_value_vs_wave8h?: number | null;
  block_bootstrap_ci95_vs_myopic?: [number, number] | null;
  bootstrap_ci95_vs_myopic: [number, number] | null;
}

export interface OnlineRegimeEntry {
  regime_id: string;
  description: string;
  oracle_cost_usd: number | null;
  risk_ref_cost_usd?: number | null;
  myopic_cost_usd: number;
  best_cost_policy: string;
  best_obj_policy: string;
  policies: Record<
    string,
    {
      mean_daily_cost_usd: number;
      same_objective_accounting_recovery_pct?: number | null;
      cross_objective_risk_ref_gap_closure_pct?: number | null;
      gap_closure_cost_pct: number | null;
      gap_closure_obj_pct: number;
      competitive_ratio_obj: number;
      fulfillment_rate_pct: number;
      vip_fulfillment_rate_pct: number;
      early_exhaustion_rate_pct: number;
    }
  >;
}

export interface SolverGapDisclosure {
  offline_clairvoyant_cp_sat?: {
    solver: string;
    status_counts: Record<string, number>;
    feasible_day_count: number;
    feasible_days: string[];
  };
  offline_clairvoyant_highs_default?: {
    solver: string;
    status_counts: Record<string, number>;
    nonzero_gap_days: number;
    max_mip_gap: number;
    strict_recheck_verified?: boolean;
    max_abs_obj_diff_vs_strict_usd: number | null;
    nonzero_gap_day_details: Array<{
      day: string;
      default_mip_gap: number;
      strict_mip_gap?: number | null;
      abs_obj_diff_usd: number | null;
    }>;
  };
  offline_accounting_oracle_highs_strict?: {
    solver: string;
    status_counts: Record<string, number>;
    nonzero_gap_days: number;
    max_mip_gap: number;
    days_undercut_by_any_online_policy: number;
  };
}

export interface ThreeWayAttributionAblation {
  methodology?: string;
  scenarios?: Record<
    string,
    {
      threshold_pacing_usd_day: [number, number, number];
      rolling_forecast_usd_day: [number, number, number];
      shadow_price_usd_day: [number, number, number];
    }
  >;
}

export interface SixScenarioJointCell {
  mean_daily_cost_usd: number;
  cvar95_usd: number;
  same_objective_accounting_recovery_pct: number;
  cross_objective_risk_ref_gap_closure_pct: number;
  fulfillment_rate_pct: number;
  vip_fulfillment_rate_pct: number;
  mean_solver_obj_usd: number;
  savings_vs_myopic_block_ci95_usd?: [number, number, number] | null;
  days_cheaper_than_cpsat_ref?: number;
  nonzero_gap_days?: number;
  decision_latency_p95_ms: number | null;
  day_solve_p95_ms: number;
}

export interface SixScenarioJointComparison {
  methodology?: string;
  scenarios?: Record<string, Record<string, SixScenarioJointCell>>;
}

export interface OnlineAvailableDay {
  day_index: number;
  date: string;
  order_count: number;
  exception_count: number;
  regime_tag: string;
  recommended_preset: boolean;
}

export interface OnlineStudyResponse {
  status: "ok" | "degraded_fallback";
  data_available: boolean;
  message?: string;
  provenance: {
    mode: string;
    label: string;
    sample_business_parameters: boolean;
    lane?: string;
    days_evaluated: number;
    total_orders?: number;
    test_window?: string;
    audit_artifact: string;
    replay_data_source: string;
    replay_mode?: string;
    replay_is_synthetic?: boolean;
    statistical_inference?: string;
    causal_prefix_invariance_passed?: boolean;
    oracle_lower_bound_passed?: boolean;
    accounting_oracle_lower_bound_passed?: boolean;
    v26_parity_exact?: boolean;
  };
  policies: OnlinePolicySummary[];
  wave_references: OnlinePolicySummary[];
  regime_sweep: OnlineRegimeEntry[];
  solver_gap_disclosure?: SolverGapDisclosure;
  three_way_attribution_ablation?: ThreeWayAttributionAblation;
  six_scenario_joint_comparison?: SixScenarioJointComparison;
  stratified_summary: Record<
    string,
    {
      n_days: number;
      definition: string;
      oracle_cost_usd: number | null;
      risk_ref_cost_usd?: number | null;
      myopic_cost_usd: number;
      dual_cost_usd: number;
      pacing_cost_usd: number;
      mpc_cost_usd: number;
    }
  >;
  honest_negative_findings: string[];
  available_days: OnlineAvailableDay[];
}

export interface OnlineCandidateAction {
  option_id: string;
  action_code: string;
  action_label: string;
  extra_cost_usd: number;
  sla_penalty_usd: number;
  solver_obj_cost_usd: number;
  residual_delay_risk: number;
  transit_delta_days: number;
  approval_authority: string;
  approval_required: boolean;
  feasible: boolean;
  selected: boolean;
}

export interface OnlineStepCounterfactual {
  compare_policy: string;
  compare_policy_label: string;
  compare_action: string;
  compare_action_label: string;
  compare_estimated_cost_usd: number;
  compare_sla_penalty_usd: number;
  compare_unfulfilled_penalty_usd: number;
  compare_solver_obj_usd: number;
  compare_remaining_budget_usd: number;
  compare_approval_required: boolean;
  cost_delta_usd: number;
  obj_delta_usd: number;
  action_differs: boolean;
}

export interface OnlineReplayStep {
  step_index: number;
  order_id: string;
  order_hour: number;
  timestamp: string;
  priority_tier: "P1" | "P2" | "P3" | "P4";
  customer_priority: string;
  shipping_mode: string;
  cbm: number;
  selling_rate_usd: number;
  buying_rate_usd: number;
  base_delay_risk: number;
  exception_reason: string;
  deadline_eta: string;
  promised_transit_days: number;
  cutoff_hour: number;
  candidate_actions: OnlineCandidateAction[];
  recommended_action: string;
  recommended_action_label: string;
  estimated_cost_usd: number;
  sla_penalty_usd: number;
  unfulfilled_penalty_usd: number;
  solver_obj_cost_usd: number;
  opportunity_cost_usd: number;
  shadow_price_budget: number;
  approval_authority: string;
  approval_required: boolean;
  rationale_code: string;
  rationale_en: string;
  decision_latency_ms: number;
  remaining_budget_usd: number;
  remaining_standby_slots: number;
  remaining_total_slots: number;
  cumulative_budget_spent_usd: number;
  cumulative_arrivals: number;
  forecast_cumulative_arrivals: number;
  counterfactual: OnlineStepCounterfactual | null;
}

export interface OnlineHourlyPoint {
  hour: number;
  label: string;
  actual_cumulative_demand: number;
  forecast_cumulative_demand: number;
  remaining_budget_usd: number;
  remaining_capacity_slots: number;
  remaining_standby_slots: number;
  shadow_price_budget: number;
  compare_remaining_budget_usd: number;
  compare_remaining_capacity_slots: number;
  compare_remaining_standby_slots: number;
}

export interface OnlineReplayOracleSummary {
  total_cost_usd: number;
  solver_obj_total_usd: number;
  fulfillment_rate_pct: number;
  vip_fulfillment_rate_pct: number;
  unresolved_count: number;
  objective_basis?: string;
}

export interface OnlineReplayResponse {
  provenance: {
    mode: string;
    label: string;
    is_synthetic?: boolean;
    is_stress_counterfactual?: boolean;
    replay_data_source: string;
    prior_window: string;
  };
  request: {
    day_index: number;
    date: string;
    policy: string;
    policy_label: string;
    compare_policy: string;
    compare_policy_label: string;
    budget_scale: number;
    capacity_scale: number;
    effective_budget_usd: number;
    effective_total_slots: number;
    effective_standby_slots: number;
  };
  summary: {
    total_orders: number;
    normal_count: number;
    exception_count: number;
    divergent_decision_count: number;
    policy: {
      total_cost_usd: number;
      solver_obj_total_usd: number;
      fulfillment_rate_pct: number;
      vip_fulfillment_rate_pct: number;
      remediated_count: number;
      unresolved_count: number;
      total_remediation_cost_usd: number;
      total_unresolved_penalty_usd: number;
    };
    compare_policy: {
      total_cost_usd: number;
      solver_obj_total_usd: number;
      fulfillment_rate_pct: number;
      vip_fulfillment_rate_pct: number;
      remediated_count: number;
      unresolved_count: number;
      total_remediation_cost_usd: number;
      total_unresolved_penalty_usd: number;
    };
    offline_oracle: OnlineReplayOracleSummary;
    offline_accounting_oracle?: OnlineReplayOracleSummary;
    offline_risk_reference?: OnlineReplayOracleSummary;
    cost_delta_vs_compare_usd: number;
    obj_delta_vs_compare_usd: number;
  };
  exhaustion: {
    policy_budget_exhausted_hour: number | null;
    policy_budget_exhausted_step: number | null;
    policy_capacity_exhausted_hour: number | null;
    compare_budget_exhausted_hour: number | null;
    compare_budget_exhausted_step: number | null;
  };
  hourly_timeline: OnlineHourlyPoint[];
  steps: OnlineReplayStep[];
}
