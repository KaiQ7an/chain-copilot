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
  content: string;
  rrf_score: number;
  vector_similarity: number | null;
  bm25_score: number | null;
  vector_rank: number | null;
  bm25_rank: number | null;
}

export interface CopilotResponse {
  answer: string;
  language: "zh" | "en";
  provider_used: string;
  model_used: string;
  degraded: boolean;
  fallback_reason: string | null;
  failure_modes: string[];
  abstained: boolean;
  abstention_reason: string | null;
  embedding_mode: string;
  embedding_error: string | null;
  raw_gate_signals: {
    max_vector_sim: number;
    vector_threshold: number;
    max_bm25: number;
    bm25_threshold: number;
  };
  execution_trace: TraceStep[];
  citations: SOPCitation[];
  order: OrderRecord | null;
  prediction: OrderPrediction | null;
  optimization: BatchOptimizeResponse | null;
  total_latency_ms: number;
}
