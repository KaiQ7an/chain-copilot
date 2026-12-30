import { workbenchCopy } from "./workbenchCopy";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { APP_VERSION_TAG } from "./version";

export type LangCode = "en" | "zh-CN" | "zh-TW" | "ja" | "es";

export const SUPPORTED_LANGUAGES: { code: LangCode; nativeLabel: string; shortLabel: string }[] = [
  { code: "en", nativeLabel: "English", shortLabel: "EN" },
  { code: "zh-CN", nativeLabel: "简体中文", shortLabel: "简中" },
  { code: "zh-TW", nativeLabel: "繁體中文", shortLabel: "繁中" },
  { code: "ja", nativeLabel: "日本語", shortLabel: "日本語" },
  { code: "es", nativeLabel: "Español", shortLabel: "ES" },
];

export interface QuickPromptItem {
  tag: string;
  label: string;
  build: (orderId: string) => string;
}

export interface TranslationDict {
  brandSubtitle: string;
  navOverviewLabel: string;
  navOverviewDesc: string;
  navOperationsLabel: string;
  navOperationsDesc: string;
  navRiskLabel: string;
  navRiskDesc: string;
  navOptimizerLabel: string;
  navOptimizerDesc: string;
  navSimulationLabel: string;
  navSimulationDesc: string;
  navTriageLabel: string;
  navTriageDesc: string;
  navCopilotLabel: string;
  navCopilotDesc: string;
  languageLabel: string;
  themeLabel: string;
  themeSystem: string;
  themeLight: string;
  themeDark: string;
  backendApi: string;
  llmMode: string;
  ragEmbed: string;
  dataset: string;
  activeOrder: string;
  headerSubline: string;
  pageSubtitleOverview: string;
  pageSubtitleOperations: string;
  pageSubtitleRisk: string;
  pageSubtitleOptimizer: string;
  pageSubtitleSimulation: string;
  pageSubtitleCopilot: string;
  loadingTelemetry: string;
  // Page 1 KPI & sections
  kpiModelLabel: string;
  kpiHighRiskLabel: string;
  kpiCpsatGainLabel: string;
  kpiRagModeLabel: string;
  guideTitle: string;
  guideStep1Title: string;
  guideStep1Desc: string;
  guideStep2Title: string;
  guideStep2Desc: string;
  guideStep3Title: string;
  guideStep3Desc: string;
  guideHideBtn: string;
  guideShowBtn: string;
  uploadCsvBtn: string;
  scoringCsvBtn: string;
  csvTemplateBtn: string;
  resetDataCoBtn: (filename: string, count: number) => string;
  exportDispatchBtn: string;
  exportBriefBtn: string;
  cutoffHourLabel: string;
  marketCapLabel: string;
  activeConstraintsLine: (families: number, blocked: number) => string;
  triageTitle: string;
  triageSubtitle: string;
  searchPlaceholder: string;
  allRiskTiers: string;
  riskHighOpt: string;
  riskMedOpt: string;
  riskLowOpt: string;
  colOrderId: string;
  colRegionMarket: string;
  colShippingMode: string;
  colSchedDays: string;
  colSales: string;
  colCalRisk: string;
  colTier: string;
  colAction: string;
  askCopilotBtn: string;
  showingOrders: (shown: number, total: number) => string;
  targetLabel: string;
  // Inline SHAP & Counterfactuals
  computingShap: string;
  actionableShapTitle: string;
  contextualShapTitle: string;
  counterfactualTitle: string;
  counterfactualWarn: string;
  schedSuffix: string;
  currentTag: string;
  // Batch CP-SAT
  batchTitle: string;
  batchSubtitle: string;
  runCpsatBtn: string;
  solvingBtn: string;
  batchSizeLabel: string;
  budgetLabel: string;
  penaltyLabel: string;
  penaltyOptLow: string;
  penaltyOptBase: string;
  penaltyOptHigh: string;
  regimeBoundaryLabel: string;
  presetTopRisk: string;
  presetMixedTier: string;
  sharedCapacitiesLabel: string;
  cpsatCardTitle: string;
  bfbCardTitle: string;
  rfCardTitle: string;
  upgradedSpendLine: (count: number, pct: number, spend: string) => string;
  cpsatGainLabel: string;
  cpsatGainNaiveLabel: string;
  savingsChartTitle: string;
  barSavingsName: string;
  barSpendName: string;
  sensitivityTitle: string;
  colPenaltyMult: string;
  colGain: string;
  colReroute: string;
  viewAllocations: (count: number) => string;
  colOrder: string;
  colTransition: string;
  colCost: string;
  colProbShift: string;
  colNetSaving: string;
  // Methodology Evidence
  methodologySummary: string;
  mlBenchTitle: string;
  colModel: string;
  ragAblationTitle: string;
  colMode: string;
  // Page 2 Copilot
  copilotWelcome: string;
  activeOrderContext: string;
  synthesisProvider: string;
  providerAuto: string;
  providerOnline: string;
  providerOffline: string;
  onlineStatus: string;
  offlineStatus: string;
  inputPlaceholder: string;
  sendBtn: string;
  sendingBtn: string;
  traceTitle: string;
  citationsTitle: string;
  quickPrompts: QuickPromptItem[];
}

const TRANSLATIONS: Record<LangCode, TranslationDict> = {
  en: {
    brandSubtitle: "Supply Chain Decision Intelligence",
    navOverviewLabel: "Executive Overview",
    navOverviewDesc: "KPIs, 10-Step Workflow & Demo Cases",
    navOperationsLabel: "Shipment Operations",
    navOperationsDesc: "Carrier Slot Radar & 3D LCL Studio",
    navRiskLabel: "Risk Intelligence",
    navRiskDesc: "Delay Risk, CSV Upload & SHAP",
    navOptimizerLabel: "Decision Optimizer",
    navOptimizerDesc: "Multi-Order CP-SAT & Shift Replay",
    navSimulationLabel: "Simulation Lab",
    navSimulationDesc: "Isolated CVaR95, SAA & Stress Lab",
    navTriageLabel: "Risk & Batch CP-SAT",
    navTriageDesc: "Triage, Actionable SHAP & Optimizer",
    navCopilotLabel: "AI Copilot",
    navCopilotDesc: "Hybrid RAG SOP & Exception Assistant",
    languageLabel: "Language",
    themeLabel: "Appearance",
    themeSystem: "Auto",
    themeLight: "Light",
    themeDark: "Dark",
    backendApi: "Backend API",
    llmMode: "LLM Mode",
    ragEmbed: "RAG Embed",
    dataset: "Dataset",
    activeOrder: "Active Order",
    headerSubline: "Calibrated XGBoost · OR-Tools CP-SAT · Raw-Score RAG Gate",
    pageSubtitleOverview: "Compare responses to capacity shortages, demand surges and cancellations, then check who must approve.",
    pageSubtitleOperations: "Monitor carrier slot releases and plan 3D LCL container consolidation with axle-load verification.",
    pageSubtitleRisk: "Rank held-out or uploaded orders by calibrated late risk, then inspect actionable and contextual SHAP.",
    pageSubtitleOptimizer: "Allocate shared shipping slots and upgrade budget across concurrent orders under hard operational constraints.",
    pageSubtitleSimulation: "Audit 147-day isolated CVaR95 stress matrices, two-stage SAA Pareto frontiers, and drift convergence.",
    pageSubtitleCopilot: "Inspect single-order risk and logistics SOP citations with deterministic raw-score abstention gates.",
    loadingTelemetry: "Loading calibrated risk telemetry, CP-SAT benchmarks & RAG ablation metrics…",
    kpiModelLabel: "Production Model (Calibrated XGB)",
    kpiHighRiskLabel: "High-Risk Operational Orders",
    kpiCpsatGainLabel: "CP-SAT vs Bang-for-Buck Gain",
    kpiRagModeLabel: "50-Query RAG Mode",
    guideTitle: "New here? 3 steps to use ChainCopilot (plain-English guide)",
    guideStep1Title: "1. Spot High-Risk Orders",
    guideStep1Desc: "Red badges flag orders likely to arrive late. Click any row to see why — or upload your own CSV file.",
    guideStep2Title: "2. Pick Best Upgrades",
    guideStep2Desc: "Set your total budget & cut-off hour; the optimizer chooses which orders to expedite to save the most SLA cost, then exports a dispatch CSV.",
    guideStep3Title: "3. Ask the AI Assistant",
    guideStep3Desc: "Open ChainCopilot AI on the left and ask in plain language — it checks the order, runs the math, and cites company SOPs.",
    guideHideBtn: "Hide guide",
    guideShowBtn: "3-Step Guide",
    uploadCsvBtn: "Upload Orders CSV",
    scoringCsvBtn: "Scoring CSV…",
    csvTemplateBtn: "CSV Template",
    resetDataCoBtn: (filename, count) => `Reset to DataCo (${filename}: ${count})`,
    exportDispatchBtn: "Export Dispatch CSV",
    exportBriefBtn: "Export Executive Brief (.md)",
    cutoffHourLabel: "Same-Day Cut-Off Hour (0–23h, Constraint #3)",
    marketCapLabel: "Regional Hub Express Cap / Market (Constraint #4)",
    activeConstraintsLine: (families, blocked) =>
      `Active Constraints: ${families} families (Tier Cap · Budget · Cut-Off · Regional Hub) · Cut-off blocked ${blocked} upgrade candidates`,
    triageTitle: "Operational Risk Triage & Inline SHAP Inspector",
    triageSubtitle: "Click any order row to inspect calibrated probability, separated Actionable vs Contextual SHAP, and associational counterfactuals.",
    searchPlaceholder: "Search orders…",
    allRiskTiers: "All Risk Tiers",
    riskHighOpt: "High Risk (≥70%)",
    riskMedOpt: "Medium (40–69%)",
    riskLowOpt: "Low (<40%)",
    colOrderId: "Order ID",
    colRegionMarket: "Region / Market",
    colShippingMode: "Shipping Mode",
    colSchedDays: "Sched. Days",
    colSales: "Sales",
    colCalRisk: "Calibrated Risk",
    colTier: "Tier",
    colAction: "Action",
    askCopilotBtn: "Copilot",
    showingOrders: (shown, total) => `Showing ${shown} of ${total} filtered orders`,
    targetLabel: "Target",
    computingShap: "Computing Actionable vs Contextual SHAP & associational counterfactuals…",
    actionableShapTitle: "Actionable SHAP (Intervenable Lever)",
    contextualShapTitle: "Contextual SHAP (Non-Intervenable Top-6)",
    counterfactualTitle: "Associational Counterfactual Rescoring (Upgrade-Only, Derived Scheduled Days)",
    counterfactualWarn: "Observational correlation — not causal effect",
    schedSuffix: "d sched",
    currentTag: "current",
    batchTitle: "Multi-Order Batch CP-SAT Optimizer",
    batchSubtitle: "Jointly allocates shared daily tier slots & global budget across N concurrent high-risk orders (integerized ×100 cents).",
    runCpsatBtn: "Run CP-SAT Solver",
    solvingBtn: "Solving…",
    batchSizeLabel: "Batch Size (Orders)",
    budgetLabel: "Total Upgrade Budget ($ USD)",
    penaltyLabel: "SLA Penalty Multiplier (× Order Sales)",
    penaltyOptLow: "Low SLA cost",
    penaltyOptBase: "Base SLA cost",
    penaltyOptHigh: "High SLA cost",
    regimeBoundaryLabel: "Cohort Regime Boundary (compare tie vs combinatorial contention):",
    presetTopRisk: "Top-30 Homogeneous High-Risk ($250)",
    presetMixedTier: "Mixed-Tier Tight Contention ($110)",
    sharedCapacitiesLabel: "Shared Daily Tier Capacities (reduce below baseline demand to test INFEASIBLE diagnostics)",
    cpsatCardTitle: "CP-SAT Exact Optimal",
    bfbCardTitle: "Bang-for-Buck Greedy (Strong)",
    rfCardTitle: "Risk-First Greedy (Naive)",
    upgradedSpendLine: (count, pct, spend) => `${count} upgraded (${pct}%) · Spend $${spend}`,
    cpsatGainLabel: "CP-SAT combinatorial gain:",
    cpsatGainNaiveLabel: "CP-SAT gain vs naive:",
    savingsChartTitle: "Expected Savings vs Upgrade Spend ($ USD)",
    barSavingsName: "Expected Savings ($)",
    barSpendName: "Upgrade Spend ($)",
    sensitivityTitle: "Penalty Multiplier Sensitivity Sweep (0.05 / 0.15 / 0.30)",
    colPenaltyMult: "Penalty ×",
    colGain: "Gain",
    colReroute: "Reroute",
    viewAllocations: (count) => `View Upgraded Batch Allocations (${count} orders)`,
    colOrder: "Order",
    colTransition: "Transition",
    colCost: "Cost",
    colProbShift: "Prob Shift",
    colNetSaving: "Net Saving",
    methodologySummary: "Methodology Evidence: Calibration Curve & 50-Query Segmented RAG Ablation",
    mlBenchTitle: "Chronological Test Split Benchmark (4 Models)",
    colModel: "Model",
    ragAblationTitle: "50-Query Self-Authored Ablation (Subsets Never Pooled)",
    colMode: "Mode",
    copilotWelcome:
      `Welcome to **ChainCopilot ${APP_VERSION_TAG}** — a **deterministic-first** multilingual fulfillment assistant (\`Order Lookup → Calibrated ML & Actionable/Contextual SHAP → Batch CP-SAT → Hybrid RAG Raw-Score Gate → LLM Synthesis\`).\n\nAsk in **English, 中文, 日本語, or Español**. If the LLM is unavailable or times out (20s), the pipeline degrades cleanly to the **Deterministic Offline Synthesizer**.`,
    activeOrderContext: "Active Order Context",
    synthesisProvider: "Synthesis Provider",
    providerAuto: "Auto (Online → Offline Fallback)",
    providerOnline: "Force Online LLM",
    providerOffline: "Force Deterministic Offline",
    onlineStatus: "ONLINE LLM ACTIVE",
    offlineStatus: "OFFLINE DETERMINISTIC",
    inputPlaceholder: "Ask about an order, batch CP-SAT optimization, or logistics SOPs…",
    sendBtn: "Send",
    sendingBtn: "Running…",
    traceTitle: "Deterministic Execution Trace",
    citationsTitle: "SOP Citations (RRF Ranking + Raw Scores)",
    quickPrompts: [
      {
        tag: "EN",
        label: "Diagnose active order + reroute",
        build: (id) =>
          `Diagnose ${id} under a $60 budget and cite the applicable escalation & rerouting SOPs.`,
      },
      {
        tag: "EN",
        label: "Batch CP-SAT ($250)",
        build: () => "Run batch multi-order shared capacity optimization with a $250 budget.",
      },
      {
        tag: "EN",
        label: "Out-of-scope abstention test",
        build: () => "What is the best sourdough bread recipe with rosemary and garlic?",
      },
    ],
  },
  "zh-CN": {
    brandSubtitle: "供应链决策智能",
    navOverviewLabel: "运营与案例总览",
    navOverviewDesc: "核心 KPI、十步货代流程与一键案例",
    navOperationsLabel: "货代运营工作台",
    navOperationsDesc: "承运人放舱雷达与 LCL 3D 智能排箱",
    navRiskLabel: "AI 风险智能",
    navRiskDesc: "订单延误预测、CSV 上传与 SHAP",
    navOptimizerLabel: "智能决策优化",
    navOptimizerDesc: "CP-SAT 多单重路由与人工审批边界",
    navSimulationLabel: "不确定性仿真实验室",
    navSimulationDesc: "严格隔离 CVaR95、SAA 与压力测试",
    navTriageLabel: "风险看板与批量优化",
    navTriageDesc: "订单分诊、可干预 SHAP 与 CP-SAT",
    navCopilotLabel: "AI 异常决策助手",
    navCopilotDesc: "混合 RAG SOP 检索与确定性问答",
    languageLabel: "界面语言",
    themeLabel: "界面外观",
    themeSystem: "跟随系统",
    themeLight: "浅色",
    themeDark: "深色",
    backendApi: "后端接口",
    llmMode: "大模型模式",
    ragEmbed: "RAG 向量库",
    dataset: "数据集",
    activeOrder: "当前订单",
    headerSubline: "概率校准 XGBoost · OR-Tools 批量优化 · 原始分拒答 RAG",
    pageSubtitleOverview: "遇到缺舱、需求激增或航次取消，比较备选方案并确认审批责任。",
    pageSubtitleOperations: "追踪承运人放舱状态跃迁，并完成 3D 拼箱配载与重心轴载校核。",
    pageSubtitleRisk: "按校准延误概率排序留出或上传订单，逐单核查可干预与背景 SHAP 解释。",
    pageSubtitleOptimizer: "在共享舱位、预算、截单与区域上限约束下，对多笔高风险订单求解改派方案。",
    pageSubtitleSimulation: "审计 147 天严格隔离 CVaR95 压力矩阵、两阶段 SAA 前沿与需求漂移收敛证据。",
    pageSubtitleCopilot: "结合当前订单上下文与 SOP 原文引用，提供可核验的异常处置建议。",
    loadingTelemetry: "正在加载概率校准指标、CP-SAT 基准与 50 题 RAG 消融数据…",
    kpiModelLabel: "生产模型（Isotonic 校准 XGB）",
    kpiHighRiskLabel: "高风险留出订单数",
    kpiCpsatGainLabel: "CP-SAT 相对强基线增益",
    kpiRagModeLabel: "50 题 RAG 运行模式",
    guideTitle: "第一次用？3 步看懂 ChainCopilot（零术语引导）",
    guideStep1Title: "1. 先看红单（找风险）",
    guideStep1Desc: "红色标签代表最可能延误的订单。点开任意一行就能看延误原因，也可以直接上传你自己的订单 CSV。",
    guideStep2Title: "2. 再算省钱方案（一键派单）",
    guideStep2Desc: "设好总预算和截单时间，系统自动挑出最划算的升级单，算完一键导出改派清单（CSV）或汇报文档。",
    guideStep3Title: "3. 不懂就问助手（查规则）",
    guideStep3Desc: "点左侧「ChainCopilot 助手」直接用中文提问，它会自动查订单、算方案并翻出公司 SOP 原文给你写好建议。",
    guideHideBtn: "收起引导",
    guideShowBtn: "3 步上手引导",
    uploadCsvBtn: "上传订单 CSV",
    scoringCsvBtn: "正在打分…",
    csvTemplateBtn: "下载 CSV 模板",
    resetDataCoBtn: (filename, count) => `恢复内置 DataCo（${filename}：${count} 单）`,
    exportDispatchBtn: "导出改派清单 CSV",
    exportBriefBtn: "导出决策简报 (.md)",
    cutoffHourLabel: "当日达截单时间（0–23点，约束 #3）",
    marketCapLabel: "各区域仓每日快运上限（约束 #4）",
    activeConstraintsLine: (families, blocked) =>
      `当前生效约束：${families} 类（档位运力 · 总预算 · 截单时间 · 区域仓上限）· 截单拦截 ${blocked} 个超时升级候选`,
    triageTitle: "履约风险分诊与内嵌 SHAP 归因面板",
    triageSubtitle: "点击任意订单展开校准延误概率、可干预 vs 不可干预 SHAP 归因，以及关联性反事实重算。",
    searchPlaceholder: "搜索订单…",
    allRiskTiers: "全部风险等级",
    riskHighOpt: "高风险 (≥70%)",
    riskMedOpt: "中风险 (40–69%)",
    riskLowOpt: "低风险 (<40%)",
    colOrderId: "订单号",
    colRegionMarket: "区域 / 市场",
    colShippingMode: "运输方式",
    colSchedDays: "计划天数",
    colSales: "订单金额",
    colCalRisk: "校准延误概率",
    colTier: "风险等级",
    colAction: "操作",
    askCopilotBtn: "问助手",
    showingOrders: (shown, total) => `当前显示 ${shown} / ${total} 笔筛选订单`,
    targetLabel: "目标标签",
    computingShap: "正在计算可干预/不可干预 SHAP 归因与关联性反事实…",
    actionableShapTitle: "可干预 SHAP 归因（运营杠杆）",
    contextualShapTitle: "不可干预上下文 SHAP（Top-6 特征）",
    counterfactualTitle: "关联性反事实重算（仅允许升级，计划天数自动派生）",
    counterfactualWarn: "观测相关性估计 — 非严格因果效应",
    schedSuffix: "天计划",
    currentTag: "当前方案",
    batchTitle: "多订单共享运力 CP-SAT 批量优化器",
    batchSubtitle: "在共享每日运力槽位与全局预算约束下，联合优化 N 笔并发高风险订单（目标函数整数化×100美分）。",
    runCpsatBtn: "运行 CP-SAT 求解",
    solvingBtn: "求解中…",
    batchSizeLabel: "批量订单数",
    budgetLabel: "总升级预算 ($ USD)",
    penaltyLabel: "SLA 违约惩罚系数 (× 订单金额)",
    penaltyOptLow: "低违约成本",
    penaltyOptBase: "基准违约成本",
    penaltyOptHigh: "高违约成本",
    regimeBoundaryLabel: "批次情景边界对比（观察同成本打平 vs 异质紧约束争抢）：",
    presetTopRisk: "Top-30 同档位高风险 ($250)",
    presetMixedTier: "多档位紧约束争抢 ($110)",
    sharedCapacitiesLabel: "共享每日档位运力上限（调低至基线需求以下可触发 INFEASIBLE 诊断）",
    cpsatCardTitle: "CP-SAT 精确最优解",
    bfbCardTitle: "性价比贪心（强基线）",
    rfCardTitle: "高风险优先贪心（弱基线）",
    upgradedSpendLine: (count, pct, spend) => `升级 ${count} 单 (${pct}%) · 花费 $${spend}`,
    cpsatGainLabel: "CP-SAT 相对强基线增益：",
    cpsatGainNaiveLabel: "CP-SAT 相对弱基线增益：",
    savingsChartTitle: "期望损失节省 vs 升级花费 ($ USD)",
    barSavingsName: "期望节省 ($)",
    barSpendName: "升级花费 ($)",
    sensitivityTitle: "SLA 惩罚系数敏感性分析 (0.05 / 0.15 / 0.30)",
    colPenaltyMult: "惩罚系数",
    colGain: "组合增益",
    colReroute: "改派率",
    viewAllocations: (count) => `展开查看已升级订单明细（共 ${count} 单）`,
    colOrder: "订单号",
    colTransition: "改派方案",
    colCost: "升级成本",
    colProbShift: "延误概率变化",
    colNetSaving: "净节省",
    methodologySummary: "方法论证据：概率校准曲线 & 50 题分组 RAG 消融实验",
    mlBenchTitle: "严格时间切分测试集基准（4 模型对比）",
    colModel: "模型",
    ragAblationTitle: "50 题自建 RAG 消融对比（中英文绝不混平均）",
    colMode: "检索模式",
    copilotWelcome:
      `欢迎使用 **ChainCopilot ${APP_VERSION_TAG}** —— **确定性优先**的多语言供应链异常处置助手（\`订单查询 → 校准 ML 与可干预 SHAP → 批量 CP-SAT → 混合 RAG 原始分拒答门 → 大模型综合\`）。\n\n支持 **简体中文、繁體中文、English、日本語、Español** 提问与回答；若外部 LLM 超时（20s）或无 Key，将自动无损降级至确定性离线模板。`,
    activeOrderContext: "当前绑定订单",
    synthesisProvider: "生成引擎",
    providerAuto: "自动（在线优先 → 离线兜底）",
    providerOnline: "强制在线大模型",
    providerOffline: "强制离线确定性模式",
    onlineStatus: "在线大模型已连接",
    offlineStatus: "离线确定性模式",
    inputPlaceholder: "输入订单诊断、批量改派优化或物流 SOP 规则问题…",
    sendBtn: "发送",
    sendingBtn: "分析中…",
    traceTitle: "确定性执行轨迹",
    citationsTitle: "SOP 原文引用（RRF 排序 + 原始分）",
    quickPrompts: [
      {
        tag: "简中",
        label: "诊断当前订单 + 60美元改派",
        build: (id) => `请诊断订单 ${id} 的延误风险，在 60 美元预算内给出改派建议，并引用对应的升级与赔付 SOP 条款。`,
      },
      {
        tag: "简中",
        label: "运行 250 美元批量优化",
        build: () => "请在 250 美元总预算下运行多订单共享运力批量优化，并对比 CP-SAT 与强基线结果。",
      },
      {
        tag: "简中",
        label: "超纲问题拒答测试",
        build: () => "航空锂电池 UN3480 的包装规范和员工年假天数是多少？",
      },
    ],
  },
  "zh-TW": {
    brandSubtitle: "供應鏈決策智慧",
    navOverviewLabel: "營運與案例總覽",
    navOverviewDesc: "核心 KPI、十步貨代流程與一鍵案例",
    navOperationsLabel: "貨代營運工作台",
    navOperationsDesc: "承運人放艙雷達與 LCL 3D 智慧排箱",
    navRiskLabel: "AI 風險智慧",
    navRiskDesc: "訂單延誤預測、CSV 上傳與 SHAP",
    navOptimizerLabel: "智慧決策最佳化",
    navOptimizerDesc: "CP-SAT 多單重路由與人工審批邊界",
    navSimulationLabel: "不確定性模擬實驗室",
    navSimulationDesc: "嚴格隔離 CVaR95、SAA 與壓力測試",
    navTriageLabel: "風險看板與批次最佳化",
    navTriageDesc: "訂單分診、可干預 SHAP 與 CP-SAT",
    navCopilotLabel: "AI 異常決策助理",
    navCopilotDesc: "混合 RAG SOP 檢索與確定性問答",
    languageLabel: "介面語言",
    themeLabel: "介面外觀",
    themeSystem: "跟隨系統",
    themeLight: "淺色",
    themeDark: "深色",
    backendApi: "後端介面",
    llmMode: "LLM 模式",
    ragEmbed: "RAG 向量庫",
    dataset: "資料集",
    activeOrder: "目前訂單",
    headerSubline: "機率校準 XGBoost · OR-Tools 批次最佳化 · 原始分拒答 RAG",
    pageSubtitleOverview: "遇到缺艙、需求激增或航次取消，比較備選方案並確認審批責任。",
    pageSubtitleOperations: "追蹤承運人放艙狀態躍遷，並完成 3D 拼箱配載與重心軸載校核。",
    pageSubtitleRisk: "依校準延誤機率排序留出或上傳訂單，逐單核查可干預與背景 SHAP 解釋。",
    pageSubtitleOptimizer: "在共享艙位、預算、截單與區域上限約束下，對多筆高風險訂單求解改派方案。",
    pageSubtitleSimulation: "審計 147 天嚴格隔離 CVaR95 壓力矩陣、兩階段 SAA 前沿與需求漂移收斂證據。",
    pageSubtitleCopilot: "結合目前訂單上下文與 SOP 原文引用，提供可核驗的異常處置建議。",
    loadingTelemetry: "正在載入機率校準指標、CP-SAT 基準與 50 題 RAG 消融資料…",
    kpiModelLabel: "正式模型（Isotonic 校準 XGB）",
    kpiHighRiskLabel: "高風險留出訂單數",
    kpiCpsatGainLabel: "CP-SAT 相對強基線增益",
    kpiRagModeLabel: "50 題 RAG 運行模式",
    guideTitle: "第一次使用？3 步驟看懂 ChainCopilot（白話導覽）",
    guideStep1Title: "1. 先看紅單（找風險）",
    guideStep1Desc: "紅色標籤代表最可能延誤的訂單。點擊任一列即可查看原因，或直接上傳自己的訂單 CSV。",
    guideStep2Title: "2. 計算省錢方案（一鍵派單）",
    guideStep2Desc: "設定總預算與截單時間，系統自動挑出最划算的升級訂單，並可一鍵匯出改派表或簡報。",
    guideStep3Title: "3. 直接問助理（查 SOP）",
    guideStep3Desc: "切換左側「ChainCopilot 助理」直接提問，系統會自動查單、試算並附上公司 SOP 原文引用。",
    guideHideBtn: "隱藏導覽",
    guideShowBtn: "3 步導覽",
    uploadCsvBtn: "上傳訂單 CSV",
    scoringCsvBtn: "正在評分…",
    csvTemplateBtn: "下載 CSV 範本",
    resetDataCoBtn: (filename, count) => `恢復內建 DataCo（${filename}：${count} 單）`,
    exportDispatchBtn: "匯出改派清單 CSV",
    exportBriefBtn: "匯出決策簡報 (.md)",
    cutoffHourLabel: "當日達截單時間（0–23點，約束 #3）",
    marketCapLabel: "各區域倉每日快運上限（約束 #4）",
    activeConstraintsLine: (families, blocked) =>
      `目前生效約束：${families} 類（檔位運力 · 總預算 · 截單時間 · 區域倉上限）· 截單攔截 ${blocked} 個超時升級候選`,
    triageTitle: "履約風險分診與內嵌 SHAP 歸因面板",
    triageSubtitle: "點擊任一訂單展開校準延誤機率、可干預 vs 不可干預 SHAP 歸因與關聯性反事實重算。",
    searchPlaceholder: "搜尋訂單…",
    allRiskTiers: "全部風險等級",
    riskHighOpt: "高風險 (≥70%)",
    riskMedOpt: "中風險 (40–69%)",
    riskLowOpt: "低風險 (<40%)",
    colOrderId: "訂單編號",
    colRegionMarket: "區域 / 市場",
    colShippingMode: "運輸方式",
    colSchedDays: "計畫天數",
    colSales: "訂單金額",
    colCalRisk: "校準延誤機率",
    colTier: "風險等級",
    colAction: "操作",
    askCopilotBtn: "問助理",
    showingOrders: (shown, total) => `顯示 ${shown} / ${total} 筆篩選訂單`,
    targetLabel: "目標標籤",
    computingShap: "正在計算可干預/不可干預 SHAP 與關聯性反事實…",
    actionableShapTitle: "可干預 SHAP 歸因（營運槓桿）",
    contextualShapTitle: "不可干預上下文 SHAP（Top-6 特徵）",
    counterfactualTitle: "關聯性反事實重算（僅允許升級，計畫天數自動派生）",
    counterfactualWarn: "觀測相關性估計 — 非嚴格因果效應",
    schedSuffix: "天計畫",
    currentTag: "目前方案",
    batchTitle: "多訂單共享運力 CP-SAT 批次最佳化器",
    batchSubtitle: "在共享每日運力名額與全域預算約束下，聯合最佳化 N 筆並發高風險訂單（整數化×100美分）。",
    runCpsatBtn: "執行 CP-SAT 求解",
    solvingBtn: "求解中…",
    batchSizeLabel: "批次訂單數",
    budgetLabel: "總升級預算 ($ USD)",
    penaltyLabel: "SLA 違約懲罰係數 (× 訂單金額)",
    penaltyOptLow: "低違約成本",
    penaltyOptBase: "基準違約成本",
    penaltyOptHigh: "高違約成本",
    regimeBoundaryLabel: "批次情境邊界對比（觀察同成本打平 vs 異質緊約束爭搶）：",
    presetTopRisk: "Top-30 同檔位高風險 ($250)",
    presetMixedTier: "多檔位緊約束爭搶 ($110)",
    sharedCapacitiesLabel: "共享每日檔位運力上限（調低於基線需求可測試 INFEASIBLE 診斷）",
    cpsatCardTitle: "CP-SAT 精確最佳解",
    bfbCardTitle: "性價比貪心（強基線）",
    rfCardTitle: "高風險優先貪心（弱基線）",
    upgradedSpendLine: (count, pct, spend) => `升級 ${count} 單 (${pct}%) · 花費 $${spend}`,
    cpsatGainLabel: "CP-SAT 相對強基線增益：",
    cpsatGainNaiveLabel: "CP-SAT 相對弱基線增益：",
    savingsChartTitle: "期望損失節省 vs 升級花費 ($ USD)",
    barSavingsName: "期望節省 ($)",
    barSpendName: "升級花費 ($)",
    sensitivityTitle: "SLA 懲罰係數敏感性分析 (0.05 / 0.15 / 0.30)",
    colPenaltyMult: "懲罰係數",
    colGain: "組合增益",
    colReroute: "改派率",
    viewAllocations: (count) => `展開查看已升級訂單明細（共 ${count} 單）`,
    colOrder: "訂單編號",
    colTransition: "改派方案",
    colCost: "升級成本",
    colProbShift: "延誤機率變化",
    colNetSaving: "淨節省",
    methodologySummary: "方法論證據：機率校準曲線 & 50 題分組 RAG 消融實驗",
    mlBenchTitle: "嚴格時間切分測試集基準（4 模型對比）",
    colModel: "模型",
    ragAblationTitle: "50 題自建 RAG 消融對比（中英文絕不混平均）",
    colMode: "檢索模式",
    copilotWelcome:
      `歡迎使用 **ChainCopilot ${APP_VERSION_TAG}** —— **確定性優先**的多語言供應鏈異常處置助理。\n\n支援 **繁體中文、簡體中文、English、日本語、Español** 提問與回覆，並附帶完整工具執行軌跡與 SOP 原文引用。`,
    activeOrderContext: "目前綁定訂單",
    synthesisProvider: "生成引擎",
    providerAuto: "自動（線上優先 → 離線兜底）",
    providerOnline: "強制線上 LLM",
    providerOffline: "強制離線確定性模式",
    onlineStatus: "線上 LLM 已連線",
    offlineStatus: "離線確定性模式",
    inputPlaceholder: "輸入訂單診斷、批次改派最佳化或物流 SOP 規則問題…",
    sendBtn: "傳送",
    sendingBtn: "分析中…",
    traceTitle: "確定性執行軌跡",
    citationsTitle: "SOP 原文引用（RRF 排序 + 原始分）",
    quickPrompts: [
      {
        tag: "繁中",
        label: "診斷目前訂單 + 60美元改派",
        build: (id) => `請診斷訂單 ${id} 的延誤風險，在 60 美元預算內提供改派建議，並引用適用的升級與賠付 SOP 條款。`,
      },
      {
        tag: "繁中",
        label: "執行 250 美元批次最佳化",
        build: () => "請在 250 美元總預算下執行多訂單共享運力批次最佳化，並比較 CP-SAT 與強基線結果。",
      },
      {
        tag: "繁中",
        label: "超綱拒答測試",
        build: () => "航空鋰電池 UN3480 包裝規範與公司年假天數為何？",
      },
    ],
  },
  ja: {
    brandSubtitle: "サプライチェーン意思決定インテリジェンス",
    navOverviewLabel: "エグゼクティブ概要",
    navOverviewDesc: "KPI・10工程フロー・デモケース",
    navOperationsLabel: "フォワーディング運用",
    navOperationsDesc: "船社スロットレーダー & 3D LCL 積付",
    navRiskLabel: "AI リスク分析",
    navRiskDesc: "遅延予測・CSV一括評価・SHAP",
    navOptimizerLabel: "意思決定最適化",
    navOptimizerDesc: "CP-SAT 複数注文配車 & 承認境界",
    navSimulationLabel: "シミュレーションラボ",
    navSimulationDesc: "隔離 CVaR95・SAA・ストレステスト",
    navTriageLabel: "リスク分析 & バッチCP-SAT",
    navTriageDesc: "トリアージ・介入可能SHAP・最適化",
    navCopilotLabel: "AI 異常対応コパイロット",
    navCopilotDesc: "Hybrid RAG SOP 検索 & 多言語対話",
    languageLabel: "表示言語",
    themeLabel: "外観",
    themeSystem: "自動",
    themeLight: "ライト",
    themeDark: "ダーク",
    backendApi: "バックエンド API",
    llmMode: "LLM モード",
    ragEmbed: "RAG ベクトル",
    dataset: "データセット",
    activeOrder: "選択中の注文",
    headerSubline: "確率校正 XGBoost · OR-Tools CP-SAT · 生スコア棄却 RAG",
    pageSubtitleOverview: "船腹不足・需要急増・抜港時の代替案を比較し、承認責任を確認します。",
    pageSubtitleOperations: "船社スロット開放を監視し、3D LCL 積付と重心バランスを検証します。",
    pageSubtitleRisk: "校正済み遅延確率で注文を並べ替え、介入可能・背景 SHAP を確認します。",
    pageSubtitleOptimizer: "共有キャパシティ・予算・締切制約のもとで複数注文の最適配車を計算します。",
    pageSubtitleSimulation: "147日間の隔離 CVaR95 マトリクス、2段階 SAA 前線、ドリフト収束を監査します。",
    pageSubtitleCopilot: "対象注文と SOP 引用に基づき、決定論的ゲート付きで異常対応を支援します。",
    loadingTelemetry: "確率校正指標・CP-SAT ベンチマーク・RAG 評価データを読み込み中…",
    kpiModelLabel: "本番モデル（校正済み XGB）",
    kpiHighRiskLabel: "高リスク評価対象注文",
    kpiCpsatGainLabel: "CP-SAT vs 強欲ベースライン利得",
    kpiRagModeLabel: "50問 RAG 実行モード",
    guideTitle: "初めての方へ：3ステップでわかる ChainCopilot",
    guideStep1Title: "1. 高リスク注文を確認",
    guideStep1Desc: "赤いバッジは遅延可能性が高い注文です。行をクリックして原因を見るか、独自の CSV をアップロードできます。",
    guideStep2Title: "2. 最適なアップグレードを計算",
    guideStep2Desc: "予算と締切時刻を設定すると、最も損失を抑える変更案を自動計算し、配送指示 CSV を出力できます。",
    guideStep3Title: "3. AI アシスタントに質問",
    guideStep3Desc: "左の ChainCopilot AI から日本語で質問すると、注文確認・試算・社内 SOP 引用まで自動で回答します。",
    guideHideBtn: "ガイドを閉じる",
    guideShowBtn: "3ステップガイド",
    uploadCsvBtn: "注文 CSV をアップロード",
    scoringCsvBtn: "スコア計算中…",
    csvTemplateBtn: "CSV テンプレート",
    resetDataCoBtn: (filename, count) => `DataCo に戻す (${filename}: ${count}件)`,
    exportDispatchBtn: "配送指示 CSV 出力",
    exportBriefBtn: "意思決定レポート (.md)",
    cutoffHourLabel: "当日便締切時刻 (0–23時, 制約 #3)",
    marketCapLabel: "地域ハブ別エクスプレス上限 (制約 #4)",
    activeConstraintsLine: (families, blocked) =>
      `適用制約: ${families} 系統（ティア容量・予算・締切時刻・ハブ上限）・締切により ${blocked} 件のアップグレード候補を除外`,
    triageTitle: "配送遅延リスクトリアージ & インライン SHAP",
    triageSubtitle: "注文行をクリックして校正済み遅延確率、介入可能/不可 SHAP、反事実再スコアを確認できます。",
    searchPlaceholder: "注文を検索…",
    allRiskTiers: "すべてのリスク帯",
    riskHighOpt: "高リスク (≥70%)",
    riskMedOpt: "中リスク (40–69%)",
    riskLowOpt: "低リスク (<40%)",
    colOrderId: "注文ID",
    colRegionMarket: "地域 / 市場",
    colShippingMode: "配送モード",
    colSchedDays: "予定日数",
    colSales: "売上金額",
    colCalRisk: "校正済み遅延確率",
    colTier: "リスク帯",
    colAction: "操作",
    askCopilotBtn: "Copilot",
    showingOrders: (shown, total) => `絞り込み ${total} 件中 ${shown} 件を表示`,
    targetLabel: "目的変数",
    computingShap: "介入可能/不可 SHAP と反事実再スコアを計算中…",
    actionableShapTitle: "介入可能 SHAP（運用レバー）",
    contextualShapTitle: "介入不可コンテキスト SHAP（上位6特徴）",
    counterfactualTitle: "関連的反事実再スコア（アップグレード限定・予定日数自動導出）",
    counterfactualWarn: "観測上の相関推定 — 厳密な因果効果ではありません",
    schedSuffix: "日予定",
    currentTag: "現行",
    batchTitle: "複数注文バッチ CP-SAT 最適化シミュレーター",
    batchSubtitle: "共有キャパシティと総予算制約の下で N 件の高リスク注文を同時最適化（セント単位整数化）。",
    runCpsatBtn: "CP-SAT を実行",
    solvingBtn: "計算中…",
    batchSizeLabel: "バッチ件数",
    budgetLabel: "総アップグレード予算 ($ USD)",
    penaltyLabel: "SLA 遅延ペナルティ係数 (× 売上)",
    penaltyOptLow: "低ペナルティ",
    penaltyOptBase: "基準ペナルティ",
    penaltyOptHigh: "高ペナルティ",
    regimeBoundaryLabel: "境界条件の比較（同コスト引き分け vs 異質制約の競合）：",
    presetTopRisk: "上位30件 同ティア高リスク ($250)",
    presetMixedTier: "複合ティア厳格制約 ($110)",
    sharedCapacitiesLabel: "日次共有キャパシティ上限（需要未満にすると INFEASIBLE 診断を確認可能）",
    cpsatCardTitle: "CP-SAT 厳密最適解",
    bfbCardTitle: "費用対効果貪欲法（強ベースライン）",
    rfCardTitle: "高リスク優先貪欲法（弱ベースライン）",
    upgradedSpendLine: (count, pct, spend) => `${count} 件変更 (${pct}%) · 費用 $${spend}`,
    cpsatGainLabel: "CP-SAT 強ベースライン比利得：",
    cpsatGainNaiveLabel: "CP-SAT 弱ベースライン比利得：",
    savingsChartTitle: "期待損失削減 vs 追加費用 ($ USD)",
    barSavingsName: "期待削減額 ($)",
    barSpendName: "アップグレード費用 ($)",
    sensitivityTitle: "ペナルティ係数感度分析 (0.05 / 0.15 / 0.30)",
    colPenaltyMult: "係数 ×",
    colGain: "利得",
    colReroute: "変更率",
    viewAllocations: (count) => `アップグレード対象注文の内訳を表示（${count} 件）`,
    colOrder: "注文ID",
    colTransition: "変更内容",
    colCost: "費用",
    colProbShift: "確率推移",
    colNetSaving: "純削減額",
    methodologySummary: "方法論エビデンス：確率校正曲線 & 50問セグメント別 RAG アブレーション",
    mlBenchTitle: "時系列テスト分割ベンチマーク（4モデル比較）",
    colModel: "モデル",
    ragAblationTitle: "50問自作 RAG アブレーション（言語別分離評価）",
    colMode: "モード",
    copilotWelcome:
      `**ChainCopilot ${APP_VERSION_TAG}** へようこそ。決定論的パイプラインに基づく多言語サプライチェーン異常対応アシスタントです。\n\n**日本語・English・中文・Español** で質問でき、すべての回答はモデル出力と SOP 条項に厳密に根拠付けられます。`,
    activeOrderContext: "対象注文コンテキスト",
    synthesisProvider: "生成プロバイダー",
    providerAuto: "自動（オンライン → オフライン）",
    providerOnline: "オンライン LLM 固定",
    providerOffline: "オフライン決定論固定",
    onlineStatus: "オンライン LLM 稼働中",
    offlineStatus: "オフライン決定論モード",
    inputPlaceholder: "注文診断、バッチ最適化、または物流 SOP について質問…",
    sendBtn: "送信",
    sendingBtn: "実行中…",
    traceTitle: "決定論的実行トレース",
    citationsTitle: "SOP 引用（RRF順位 + 生スコア）",
    quickPrompts: [
      {
        tag: "JA",
        label: "選択中注文の診断 + $60再配車",
        build: (id) => `注文 ${id} の遅延リスクを診断し、予算60ドル以内のアップグレード提案と該当するSOP条項を日本語で説明してください。`,
      },
      {
        tag: "JA",
        label: "バッチ最適化 ($250)",
        build: () => "総予算250ドルで複数注文の共有キャパシティ最適化を実行し、CP-SATと強欲法を比較してください。",
      },
      {
        tag: "JA",
        label: "対象外クエリ棄却テスト",
        build: () => "ローズマリーとにんにくを使った美味しいサワードウパンのレシピは？",
      },
    ],
  },
  es: {
    brandSubtitle: "Inteligencia de Decisiones Logísticas",
    navOverviewLabel: "Resumen Ejecutivo",
    navOverviewDesc: "KPIs, Flujo de 10 Pasos y Casos Demo",
    navOperationsLabel: "Operaciones de Carga",
    navOperationsDesc: "Radar de Cupos y Estudio LCL 3D",
    navRiskLabel: "Inteligencia de Riesgo",
    navRiskDesc: "Predicción, Carga CSV y SHAP",
    navOptimizerLabel: "Optimizador de Decisiones",
    navOptimizerDesc: "CP-SAT Multi-Pedido y Aprobación",
    navSimulationLabel: "Laboratorio de Simulación",
    navSimulationDesc: "CVaR95 Aislado, SAA y Estrés",
    navTriageLabel: "Riesgo y CP-SAT por Lote",
    navTriageDesc: "Triaje, SHAP Accionable y Optimizador",
    navCopilotLabel: "Copiloto AI",
    navCopilotDesc: "RAG Híbrido SOP y Asistente",
    languageLabel: "Idioma",
    themeLabel: "Apariencia",
    themeSystem: "Auto",
    themeLight: "Claro",
    themeDark: "Oscuro",
    backendApi: "API Backend",
    llmMode: "Modo LLM",
    ragEmbed: "Vectores RAG",
    dataset: "Dataset",
    activeOrder: "Pedido Activo",
    headerSubline: "XGBoost Calibrado · OR-Tools CP-SAT · RAG con Umbral Directo",
    pageSubtitleOverview: "Compara respuestas ante falta de cupo, picos de demanda y cancelaciones, y verifica quién aprueba.",
    pageSubtitleOperations: "Supervisa liberaciones de cupo marítimo y planifica consolidación LCL 3D con balance de peso.",
    pageSubtitleRisk: "Ordena pedidos por riesgo calibrado de retraso e inspecciona SHAP accionable y contextual.",
    pageSubtitleOptimizer: "Asigna cupos compartidos y presupuesto entre múltiples pedidos bajo restricciones operativas.",
    pageSubtitleSimulation: "Audita matrices CVaR95 aisladas de 147 días, fronteras Pareto SAA y convergencia ante deriva.",
    pageSubtitleCopilot: "Consulta riesgo del pedido activo y citas SOP con compuerta determinista de abstención.",
    loadingTelemetry: "Cargando telemetría calibrada, benchmarks CP-SAT y ablación RAG…",
    kpiModelLabel: "Modelo en Producción (XGB Calibrado)",
    kpiHighRiskLabel: "Pedidos de Alto Riesgo",
    kpiCpsatGainLabel: "Ganancia CP-SAT vs Greedy Fuerte",
    kpiRagModeLabel: "Modo RAG (50 Consultas)",
    guideTitle: "¿Primera vez? 3 pasos para usar ChainCopilot (sin jerga)",
    guideStep1Title: "1. Detecta Pedidos en Riesgo",
    guideStep1Desc: "Las etiquetas rojas marcan pedidos con alta probabilidad de retraso. Haz clic en una fila o sube tu propio CSV.",
    guideStep2Title: "2. Elige Mejoras Óptimas",
    guideStep2Desc: "Define tu presupuesto y hora límite; el sistema elige qué pedidos acelerar para ahorrar costos SLA y exporta el CSV de despacho.",
    guideStep3Title: "3. Pregunta al Asistente AI",
    guideStep3Desc: "Abre ChainCopilot AI y pregunta en lenguaje natural: revisa el pedido, calcula opciones y cita las políticas SOP.",
    guideHideBtn: "Ocultar guía",
    guideShowBtn: "Guía en 3 pasos",
    uploadCsvBtn: "Subir Pedidos CSV",
    scoringCsvBtn: "Evaluando CSV…",
    csvTemplateBtn: "Plantilla CSV",
    resetDataCoBtn: (filename, count) => `Volver a DataCo (${filename}: ${count})`,
    exportDispatchBtn: "Exportar CSV de Despacho",
    exportBriefBtn: "Exportar Resumen Ejecutivo (.md)",
    cutoffHourLabel: "Hora Límite Same-Day (0–23h, Restricción #3)",
    marketCapLabel: "Límite Express por Hub Regional (Restricción #4)",
    activeConstraintsLine: (families, blocked) =>
      `Restricciones activas: ${families} familias (Capacidad · Presupuesto · Hora límite · Hub) · ${blocked} candidatos bloqueados por hora límite`,
    triageTitle: "Triaje de Riesgo Operativo e Inspector SHAP",
    triageSubtitle: "Haz clic en cualquier pedido para ver probabilidad calibrada, SHAP Accionable vs Contextual y contrafactuales.",
    searchPlaceholder: "Buscar pedidos…",
    allRiskTiers: "Todos los Niveles",
    riskHighOpt: "Alto Riesgo (≥70%)",
    riskMedOpt: "Medio (40–69%)",
    riskLowOpt: "Bajo (<40%)",
    colOrderId: "Pedido",
    colRegionMarket: "Región / Mercado",
    colShippingMode: "Modo de Envío",
    colSchedDays: "Días Prog.",
    colSales: "Ventas",
    colCalRisk: "Riesgo Calibrado",
    colTier: "Nivel",
    colAction: "Acción",
    askCopilotBtn: "Copilot",
    showingOrders: (shown, total) => `Mostrando ${shown} de ${total} pedidos filtrados`,
    targetLabel: "Etiqueta",
    computingShap: "Calculando SHAP Accionable/Contextual y contrafactuales asociativos…",
    actionableShapTitle: "SHAP Accionable (Palanca Operativa)",
    contextualShapTitle: "SHAP Contextual (Top-6 No Intervenibles)",
    counterfactualTitle: "Recálculo Contrafactual Asociativo (Solo Mejoras, Días Derivados)",
    counterfactualWarn: "Correlación observacional — no es efecto causal estricto",
    schedSuffix: "d prog.",
    currentTag: "actual",
    batchTitle: "Optimizador Multi-Pedido CP-SAT",
    batchSubtitle: "Asigna conjuntamente capacidad diaria compartida y presupuesto global entre N pedidos de alto riesgo.",
    runCpsatBtn: "Ejecutar CP-SAT",
    solvingBtn: "Resolviendo…",
    batchSizeLabel: "Tamaño del Lote",
    budgetLabel: "Presupuesto Total de Mejora ($ USD)",
    penaltyLabel: "Multiplicador de Penalización SLA (× Ventas)",
    penaltyOptLow: "Costo SLA bajo",
    penaltyOptBase: "Costo SLA base",
    penaltyOptHigh: "Costo SLA alto",
    regimeBoundaryLabel: "Límite de Régimen (empate homogéneo vs contienda heterogénea):",
    presetTopRisk: "Top-30 Alto Riesgo Homogéneo ($250)",
    presetMixedTier: "Contienda Multi-Nivel ($110)",
    sharedCapacitiesLabel: "Capacidades Diarias Compartidas (reduce bajo demanda base para probar INFEASIBLE)",
    cpsatCardTitle: "CP-SAT Óptimo Exacto",
    bfbCardTitle: "Greedy Costo-Beneficio (Fuerte)",
    rfCardTitle: "Greedy por Riesgo (Ingenuo)",
    upgradedSpendLine: (count, pct, spend) => `${count} mejorados (${pct}%) · Gasto $${spend}`,
    cpsatGainLabel: "Ganancia combinatoria CP-SAT:",
    cpsatGainNaiveLabel: "Ganancia vs base ingenua:",
    savingsChartTitle: "Ahorro Esperado vs Gasto de Mejora ($ USD)",
    barSavingsName: "Ahorro Esperado ($)",
    barSpendName: "Gasto de Mejora ($)",
    sensitivityTitle: "Análisis de Sensibilidad SLA (0.05 / 0.15 / 0.30)",
    colPenaltyMult: "Penalización ×",
    colGain: "Ganancia",
    colReroute: "Mejora %",
    viewAllocations: (count) => `Ver Pedidos Mejorados (${count} pedidos)`,
    colOrder: "Pedido",
    colTransition: "Transición",
    colCost: "Costo",
    colProbShift: "Cambio Prob.",
    colNetSaving: "Ahorro Neto",
    methodologySummary: "Evidencia Metodológica: Curva de Calibración y Ablación RAG (50 Consultas)",
    mlBenchTitle: "Benchmark en Split Cronológico (4 Modelos)",
    colModel: "Modelo",
    ragAblationTitle: "Ablación RAG de 50 Consultas (Subconjuntos Separados)",
    colMode: "Modo",
    copilotWelcome:
      `Bienvenido a **ChainCopilot ${APP_VERSION_TAG}** — asistente multilingüe **determinista** para gestión de excepciones logísticas.\n\nPregunta en **Español, English, 中文 o 日本語**. Si el LLM no está disponible o supera los 20s, el sistema degrada limpiamente al sintetizador offline.`,
    activeOrderContext: "Pedido Seleccionado",
    synthesisProvider: "Proveedor de Síntesis",
    providerAuto: "Auto (Online → Offline)",
    providerOnline: "Forzar LLM Online",
    providerOffline: "Forzar Modo Offline",
    onlineStatus: "LLM ONLINE ACTIVO",
    offlineStatus: "MODO OFFLINE DETERMINISTA",
    inputPlaceholder: "Pregunta sobre un pedido, optimización por lote o políticas SOP…",
    sendBtn: "Enviar",
    sendingBtn: "Ejecutando…",
    traceTitle: "Traza de Ejecución Determinista",
    citationsTitle: "Citas SOP (Ranking RRF + Puntuación Bruta)",
    quickPrompts: [
      {
        tag: "ES",
        label: "Diagnosticar pedido + mejora $60",
        build: (id) =>
          `Diagnostica el riesgo de retraso del pedido ${id} con un presupuesto de $60 y cita las políticas SOP aplicables en español.`,
      },
      {
        tag: "ES",
        label: "Optimización por lote ($250)",
        build: () => "Ejecuta la optimización multi-pedido con capacidad compartida y presupuesto de $250.",
      },
      {
        tag: "ES",
        label: "Prueba fuera de alcance",
        build: () => "¿Cuál es la mejor receta de pan de masa madre con romero y ajo?",
      },
    ],
  },
};

const ZH_TW_PHRASES: ReadonlyArray<readonly [string, string]> = [
  ["优化", "最佳化"],
  ["信息", "資訊"],
  ["数据", "資料"],
  ["文件", "檔案"],
  ["加载", "載入"],
  ["连接", "連線"],
  ["刷新", "重新整理"],
  ["默认", "預設"],
  ["筛选", "篩選"],
  ["预览", "預覽"],
  ["交互", "互動"],
  ["支持", "支援"],
  ["仿真", "模擬"],
  ["复核", "複核"],
  ["复盘", "覆盤"],
  ["恢复", "恢復"],
  ["修复", "修復"],
  ["回复", "回覆"],
  ["重复", "重複"],
  ["反复", "反覆"],
  ["只读", "唯讀"],
  ["队列", "佇列"],
  ["实时", "即時"],
  ["在线", "線上"],
  ["离线", "離線"],
  ["分屏", "分割畫面"],
  ["查看", "檢視"],
  ["信用证", "信用狀"],
  ["合并", "合併"],
  ["泊松", "泊松"],
  ["控制", "控制"],
  ["限制", "限制"],
  ["机制", "機制"],
  ["强制", "強制"],
  ["抑制", "抑制"],
  ["批准", "批准"],
  ["系数", "係數"],
  ["校验", "校驗"],
  ["概率", "機率"],
];

const ZH_TW_CHARS: Record<string, string> = {
  与: "與",
  业: "業",
  两: "兩",
  严: "嚴",
  个: "個",
  为: "為",
  义: "義",
  书: "書",
  于: "於",
  亏: "虧",
  产: "產",
  仅: "僅",
  从: "從",
  价: "價",
  优: "優",
  体: "體",
  余: "餘",
  侧: "側",
  备: "備",
  关: "關",
  内: "內",
  冲: "衝",
  决: "決",
  冻: "凍",
  净: "淨",
  准: "準",
  减: "減",
  击: "擊",
  划: "劃",
  则: "則",
  刚: "剛",
  删: "刪",
  别: "別",
  务: "務",
  动: "動",
  区: "區",
  单: "單",
  历: "歷",
  压: "壓",
  厌: "厭",
  参: "參",
  发: "發",
  变: "變",
  号: "號",
  后: "後",
  吨: "噸",
  启: "啟",
  响: "響",
  团: "團",
  围: "圍",
  图: "圖",
  场: "場",
  块: "塊",
  处: "處",
  复: "複",
  夸: "誇",
  实: "實",
  审: "審",
  对: "對",
  将: "將",
  尽: "盡",
  层: "層",
  属: "屬",
  岗: "崗",
  并: "並",
  库: "庫",
  应: "應",
  开: "開",
  异: "異",
  强: "強",
  归: "歸",
  当: "當",
  径: "徑",
  态: "態",
  总: "總",
  恶: "惡",
  户: "戶",
  执: "執",
  报: "報",
  担: "擔",
  拟: "擬",
  拦: "攔",
  择: "擇",
  损: "損",
  换: "換",
  据: "據",
  撑: "撐",
  敛: "斂",
  数: "數",
  无: "無",
  时: "時",
  显: "顯",
  暂: "暫",
  机: "機",
  杂: "雜",
  权: "權",
  条: "條",
  来: "來",
  极: "極",
  构: "構",
  柜: "櫃",
  标: "標",
  样: "樣",
  档: "檔",
  检: "檢",
  欧: "歐",
  汉: "漢",
  汇: "匯",
  测: "測",
  济: "濟",
  涨: "漲",
  滚: "滾",
  点: "點",
  状: "狀",
  独: "獨",
  环: "環",
  现: "現",
  监: "監",
  盖: "蓋",
  盘: "盤",
  码: "碼",
  确: "確",
  离: "離",
  种: "種",
  积: "積",
  稳: "穩",
  笔: "筆",
  筛: "篩",
  签: "簽",
  类: "類",
  约: "約",
  级: "級",
  线: "線",
  练: "練",
  组: "組",
  细: "細",
  终: "終",
  经: "經",
  结: "結",
  绝: "絕",
  统: "統",
  续: "續",
  维: "維",
  综: "綜",
  缓: "緩",
  编: "編",
  缩: "縮",
  罚: "罰",
  联: "聯",
  舱: "艙",
  节: "節",
  范: "範",
  荐: "薦",
  营: "營",
  蓝: "藍",
  补: "補",
  装: "裝",
  见: "見",
  规: "規",
  视: "視",
  览: "覽",
  触: "觸",
  计: "計",
  订: "訂",
  认: "認",
  训: "訓",
  议: "議",
  记: "記",
  许: "許",
  设: "設",
  证: "證",
  评: "評",
  识: "識",
  诊: "診",
  试: "試",
  诚: "誠",
  询: "詢",
  误: "誤",
  说: "說",
  请: "請",
  诺: "諾",
  读: "讀",
  调: "調",
  负: "負",
  责: "責",
  货: "貨",
  质: "質",
  贪: "貪",
  购: "購",
  贸: "貿",
  费: "費",
  跃: "躍",
  转: "轉",
  轮: "輪",
  轴: "軸",
  轻: "輕",
  载: "載",
  较: "較",
  辅: "輔",
  辑: "輯",
  输: "輸",
  边: "邊",
  达: "達",
  迁: "遷",
  过: "過",
  运: "運",
  进: "進",
  违: "違",
  连: "連",
  迟: "遲",
  适: "適",
  选: "選",
  采: "採",
  释: "釋",
  针: "針",
  钟: "鐘",
  锁: "鎖",
  键: "鍵",
  长: "長",
  门: "門",
  间: "間",
  队: "隊",
  阵: "陣",
  阶: "階",
  险: "險",
  随: "隨",
  静: "靜",
  项: "項",
  顺: "順",
  须: "須",
  预: "預",
  频: "頻",
  额: "額",
  风: "風",
  飙: "飆",
  饱: "飽",
  验: "驗",
  骤: "驟",
  鲁: "魯",
  会: "會",
  况: "況",
  却: "卻",
  带: "帶",
  扑: "撲",
  挂: "掛",
  断: "斷",
  横: "橫",
  没: "沒",
  纬: "緯",
  绑: "綁",
  访: "訪",
  败: "敗",
  踪: "蹤",
  销: "銷",
  问: "問",
  阈: "閾",
  题: "題",
};

export function toTraditionalZh(input: string): string {
  let out = input;
  for (const [cn, tw] of ZH_TW_PHRASES) {
    if (out.includes(cn)) out = out.split(cn).join(tw);
  }
  let res = "";
  for (const ch of out) {
    res += ZH_TW_CHARS[ch] ?? ch;
  }
  return res;
}

interface I18nContextValue {
  lang: LangCode;
  setLang: (code: LangCode) => void;
  t: TranslationDict;
  tx: (en: string, cn: string, tw?: string, ja?: string, es?: string) => string;
}

const defaultTx = (en: string) => en;

const I18nContext = createContext<I18nContextValue>({
  lang: "en",
  setLang: () => {},
  t: TRANSLATIONS.en,
  tx: defaultTx,
});

const STORAGE_KEY = "chaincopilot_lang";

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<LangCode>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY) as LangCode | null;
      if (saved && saved in TRANSLATIONS) return saved;
    } catch {
      // Ignore storage access errors
    }
    return "en";
  });

  useEffect(() => {
    document.documentElement.lang = lang;
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch {
      // Ignore storage access errors
    }
  }, [lang]);

  const tx = (en: string, cn: string, tw?: string, ja?: string, es?: string): string => {
    if (lang === "ja") return ja ?? workbenchCopy[en]?.[0] ?? en;
    if (lang === "es") return es ?? workbenchCopy[en]?.[1] ?? en;
    if (lang === "zh-TW") return tw ?? toTraditionalZh(cn);
    if (lang === "zh-CN") return cn;
    return en;
  };

  return (
    <I18nContext.Provider value={{ lang, setLang: setLangState, t: TRANSLATIONS[lang], tx }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  return useContext(I18nContext);
}
