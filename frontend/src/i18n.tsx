import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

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
  navTriageLabel: string;
  navTriageDesc: string;
  navCopilotLabel: string;
  navCopilotDesc: string;
  languageLabel: string;
  backendApi: string;
  llmMode: string;
  ragEmbed: string;
  dataset: string;
  activeOrder: string;
  headerSubline: string;
  loadingTelemetry: string;
  // Page 1 KPI & sections
  kpiModelLabel: string;
  kpiHighRiskLabel: string;
  kpiCpsatGainLabel: string;
  kpiRagModeLabel: string;
  triageTitle: string;
  triageSubtitle: string;
  searchPlaceholder: string;
  allRiskTiers: string;
  askCopilotBtn: string;
  batchTitle: string;
  batchSubtitle: string;
  runCpsatBtn: string;
  solvingBtn: string;
  batchSizeLabel: string;
  budgetLabel: string;
  penaltyLabel: string;
  regimeBoundaryLabel: string;
  presetTopRisk: string;
  presetMixedTier: string;
  sharedCapacitiesLabel: string;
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
    brandSubtitle: "Hardened Engineering Edition",
    navTriageLabel: "Risk & Batch CP-SAT",
    navTriageDesc: "Triage, Actionable SHAP & Optimizer",
    navCopilotLabel: "ChainCopilot AI",
    navCopilotDesc: "Deterministic Multilingual Assistant",
    languageLabel: "Language",
    backendApi: "Backend API",
    llmMode: "LLM Mode",
    ragEmbed: "RAG Embed",
    dataset: "Dataset",
    activeOrder: "Active Order",
    headerSubline: "Calibrated XGBoost · OR-Tools CP-SAT · Raw-Score RAG Gate",
    loadingTelemetry: "Loading calibrated risk telemetry, CP-SAT benchmarks & RAG ablation metrics…",
    kpiModelLabel: "Production Model (Calibrated XGB)",
    kpiHighRiskLabel: "High-Risk Operational Orders",
    kpiCpsatGainLabel: "CP-SAT vs Bang-for-Buck Gain",
    kpiRagModeLabel: "50-Query RAG Mode",
    triageTitle: "Operational Risk Triage & Inline SHAP Inspector",
    triageSubtitle: "Click any order row to inspect calibrated probability, separated Actionable vs Contextual SHAP, and associational counterfactuals.",
    searchPlaceholder: "Search order ID, region, market, category, or shipping mode…",
    allRiskTiers: "All Risk Tiers",
    askCopilotBtn: "Ask Copilot",
    batchTitle: "Multi-Order Batch CP-SAT Optimizer",
    batchSubtitle: "Jointly allocates shared daily tier slots & global budget across N concurrent high-risk orders (integerized ×100 cents).",
    runCpsatBtn: "Run CP-SAT Solver",
    solvingBtn: "Solving…",
    batchSizeLabel: "Batch Size (Orders)",
    budgetLabel: "Total Upgrade Budget ($ USD)",
    penaltyLabel: "SLA Penalty Multiplier (× Order Sales)",
    regimeBoundaryLabel: "Cohort Regime Boundary (compare tie vs combinatorial contention):",
    presetTopRisk: "Top-30 Homogeneous High-Risk ($250)",
    presetMixedTier: "Mixed-Tier Tight Contention ($110)",
    sharedCapacitiesLabel: "Shared Daily Tier Capacities (reduce below baseline demand to test INFEASIBLE diagnostics)",
    copilotWelcome:
      "Welcome to **ChainCopilot V2.2** — a **deterministic-first** multilingual fulfillment assistant (`Order Lookup → Calibrated ML & Actionable/Contextual SHAP → Batch CP-SAT → Hybrid RAG Raw-Score Gate → LLM Synthesis`).\n\nAsk in **English, 中文, 日本語, or Español**. If the LLM is unavailable or times out (20s), the pipeline degrades cleanly to the **Deterministic Offline Synthesizer**.",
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
    brandSubtitle: "硬核工程版",
    navTriageLabel: "风险看板与批量优化",
    navTriageDesc: "订单分诊、可干预 SHAP 与 CP-SAT",
    navCopilotLabel: "ChainCopilot 助手",
    navCopilotDesc: "确定性多语言异常处置助手",
    languageLabel: "界面语言",
    backendApi: "后端接口",
    llmMode: "大模型模式",
    ragEmbed: "RAG 向量库",
    dataset: "数据集",
    activeOrder: "当前订单",
    headerSubline: "概率校准 XGBoost · OR-Tools 批量优化 · 原始分拒答 RAG",
    loadingTelemetry: "正在加载概率校准指标、CP-SAT 基准与 50 题 RAG 消融数据…",
    kpiModelLabel: "生产模型（Isotonic 校准 XGB）",
    kpiHighRiskLabel: "高风险留出订单数",
    kpiCpsatGainLabel: "CP-SAT 相对强基线增益",
    kpiRagModeLabel: "50 题 RAG 运行模式",
    triageTitle: "履约风险分诊与内嵌 SHAP 归因面板",
    triageSubtitle: "点击任意订单展开校准延误概率、可干预 vs 不可干预 SHAP 归因，以及关联性反事实重算。",
    searchPlaceholder: "搜索订单号、区域、市场、品类或运输方式…",
    allRiskTiers: "全部风险等级",
    askCopilotBtn: "交给 Copilot",
    batchTitle: "多订单共享运力 CP-SAT 批量优化器",
    batchSubtitle: "在共享每日运力槽位与全局预算约束下，联合优化 N 笔并发高风险订单（目标函数整数化×100美分）。",
    runCpsatBtn: "运行 CP-SAT 求解",
    solvingBtn: "求解中…",
    batchSizeLabel: "批量订单数",
    budgetLabel: "总升级预算 ($ USD)",
    penaltyLabel: "SLA 违约惩罚系数 (× 订单金额)",
    regimeBoundaryLabel: "批次情景边界对比（观察同成本打平 vs 异质紧约束争抢）：",
    presetTopRisk: "Top-30 同档位高风险 ($250)",
    presetMixedTier: "多档位紧约束争抢 ($110)",
    sharedCapacitiesLabel: "共享每日档位运力上限（调低至基线需求以下可触发 INFEASIBLE 诊断）",
    copilotWelcome:
      "欢迎使用 **ChainCopilot V2.2** —— **确定性优先**的多语言供应链异常处置助手（`订单查询 → 校准 ML 与可干预 SHAP → 批量 CP-SAT → 混合 RAG 原始分拒答门 → 大模型综合`）。\n\n支持 **简体中文、繁體中文、English、日本語、Español** 提问与回答；若外部 LLM 超时（20s）或无 Key，将自动无损降级至确定性离线模板。",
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
    brandSubtitle: "強化工程版",
    navTriageLabel: "風險看板與批次最佳化",
    navTriageDesc: "訂單分診、可干預 SHAP 與 CP-SAT",
    navCopilotLabel: "ChainCopilot 助理",
    navCopilotDesc: "確定性多語言異常處置助理",
    languageLabel: "介面語言",
    backendApi: "後端介面",
    llmMode: "LLM 模式",
    ragEmbed: "RAG 向量庫",
    dataset: "資料集",
    activeOrder: "目前訂單",
    headerSubline: "機率校準 XGBoost · OR-Tools 批次最佳化 · 原始分拒答 RAG",
    loadingTelemetry: "正在載入機率校準指標、CP-SAT 基準與 50 題 RAG 消融資料…",
    kpiModelLabel: "正式模型（Isotonic 校準 XGB）",
    kpiHighRiskLabel: "高風險留出訂單數",
    kpiCpsatGainLabel: "CP-SAT 相對強基線增益",
    kpiRagModeLabel: "50 題 RAG 運行模式",
    triageTitle: "履約風險分診與內嵌 SHAP 歸因面板",
    triageSubtitle: "點擊任一訂單展開校準延誤機率、可干預 vs 不可干預 SHAP 歸因與關聯性反事實重算。",
    searchPlaceholder: "搜尋訂單編號、區域、市場、品類或運輸方式…",
    allRiskTiers: "全部風險等級",
    askCopilotBtn: "交給 Copilot",
    batchTitle: "多訂單共享運力 CP-SAT 批次最佳化器",
    batchSubtitle: "在共享每日運力名額與全域預算約束下，聯合最佳化 N 筆並發高風險訂單（整數化×100美分）。",
    runCpsatBtn: "執行 CP-SAT 求解",
    solvingBtn: "求解中…",
    batchSizeLabel: "批次訂單數",
    budgetLabel: "總升級預算 ($ USD)",
    penaltyLabel: "SLA 違約懲罰係數 (× 訂單金額)",
    regimeBoundaryLabel: "批次情境邊界對比（觀察同成本打平 vs 異質緊約束爭搶）：",
    presetTopRisk: "Top-30 同檔位高風險 ($250)",
    presetMixedTier: "多檔位緊約束爭搶 ($110)",
    sharedCapacitiesLabel: "共享每日檔位運力上限（調低於基線需求可測試 INFEASIBLE 診斷）",
    copilotWelcome:
      "歡迎使用 **ChainCopilot V2.2** —— **確定性優先**的多語言供應鏈異常處置助理。\n\n支援 **繁體中文、简体中文、English、日本語、Español** 提問與回覆，並附帶完整工具執行軌跡與 SOP 原文引用。",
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
    brandSubtitle: "高信頼エンジニアリング版",
    navTriageLabel: "リスク分析 & バッチCP-SAT",
    navTriageDesc: "トリアージ・介入可能SHAP・最適化",
    navCopilotLabel: "ChainCopilot AI",
    navCopilotDesc: "決定論的多言語アシスタント",
    languageLabel: "表示言語",
    backendApi: "バックエンド API",
    llmMode: "LLM モード",
    ragEmbed: "RAG ベクトル",
    dataset: "データセット",
    activeOrder: "選択中の注文",
    headerSubline: "確率校正 XGBoost · OR-Tools CP-SAT · 生スコア棄却 RAG",
    loadingTelemetry: "確率校正指標・CP-SAT ベンチマーク・RAG 評価データを読み込み中…",
    kpiModelLabel: "本番モデル（校正済み XGB）",
    kpiHighRiskLabel: "高リスク評価対象注文",
    kpiCpsatGainLabel: "CP-SAT vs 強欲ベースライン利得",
    kpiRagModeLabel: "50問 RAG 実行モード",
    triageTitle: "配送遅延リスクトリアージ & インライン SHAP",
    triageSubtitle: "注文行をクリックして校正済み遅延確率、介入可能/不可 SHAP、反事実再スコアを確認できます。",
    searchPlaceholder: "注文ID・地域・市場・カテゴリ・配送モードを検索…",
    allRiskTiers: "すべてのリスク帯",
    askCopilotBtn: "Copilotに相談",
    batchTitle: "複数注文バッチ CP-SAT 最適化シミュレーター",
    batchSubtitle: "共有キャパシティと総予算制約の下で N 件の高リスク注文を同時最適化（セント単位整数化）。",
    runCpsatBtn: "CP-SAT を実行",
    solvingBtn: "計算中…",
    batchSizeLabel: "バッチ件数",
    budgetLabel: "総アップグレード予算 ($ USD)",
    penaltyLabel: "SLA 遅延ペナルティ係数 (× 売上)",
    regimeBoundaryLabel: "境界条件の比較（同コスト引き分け vs 異質制約の競合）：",
    presetTopRisk: "上位30件 同ティア高リスク ($250)",
    presetMixedTier: "複合ティア厳格制約 ($110)",
    sharedCapacitiesLabel: "日次共有キャパシティ上限（需要未満にすると INFEASIBLE 診断を確認可能）",
    copilotWelcome:
      "**ChainCopilot V2.2** へようこそ。決定論的パイプラインに基づく多言語サプライチェーン異常対応アシスタントです。\n\n**日本語・English・中文・Español** で質問でき、すべての回答はモデル出力と SOP 条項に厳密に根拠付けられます。",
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
    brandSubtitle: "Edición de Ingeniería Robusta",
    navTriageLabel: "Riesgo y CP-SAT por Lote",
    navTriageDesc: "Triaje, SHAP Accionable y Optimizador",
    navCopilotLabel: "ChainCopilot AI",
    navCopilotDesc: "Asistente Multilingüe Determinista",
    languageLabel: "Idioma",
    backendApi: "API Backend",
    llmMode: "Modo LLM",
    ragEmbed: "Vectores RAG",
    dataset: "Dataset",
    activeOrder: "Pedido Activo",
    headerSubline: "XGBoost Calibrado · OR-Tools CP-SAT · RAG con Umbral Directo",
    loadingTelemetry: "Cargando telemetría calibrada, benchmarks CP-SAT y ablación RAG…",
    kpiModelLabel: "Modelo en Producción (XGB Calibrado)",
    kpiHighRiskLabel: "Pedidos de Alto Riesgo",
    kpiCpsatGainLabel: "Ganancia CP-SAT vs Greedy Fuerte",
    kpiRagModeLabel: "Modo RAG (50 Consultas)",
    triageTitle: "Triaje de Riesgo Operativo e Inspector SHAP",
    triageSubtitle: "Haz clic en cualquier pedido para ver probabilidad calibrada, SHAP Accionable vs Contextual y contrafactuales.",
    searchPlaceholder: "Buscar ID de pedido, región, mercado, categoría o modo de envío…",
    allRiskTiers: "Todos los Niveles",
    askCopilotBtn: "Consultar Copilot",
    batchTitle: "Optimizador Multi-Pedido CP-SAT",
    batchSubtitle: "Asigna conjuntamente capacidad diaria compartida y presupuesto global entre N pedidos de alto riesgo.",
    runCpsatBtn: "Ejecutar CP-SAT",
    solvingBtn: "Resolviendo…",
    batchSizeLabel: "Tamaño del Lote",
    budgetLabel: "Presupuesto Total de Mejora ($ USD)",
    penaltyLabel: "Multiplicador de Penalización SLA (× Ventas)",
    regimeBoundaryLabel: "Límite de Régimen (empate homogéneo vs contienda heterogénea):",
    presetTopRisk: "Top-30 Alto Riesgo Homogéneo ($250)",
    presetMixedTier: "Contienda Multi-Nivel ($110)",
    sharedCapacitiesLabel: "Capacidades Diarias Compartidas (reduce bajo demanda base para probar INFEASIBLE)",
    copilotWelcome:
      "Bienvenido a **ChainCopilot V2.2** — asistente multilingüe **determinista** para gestión de excepciones logísticas.\n\nPregunta en **Español, English, 中文 o 日本語**. Si el LLM no está disponible o supera los 20s, el sistema degrada limpiamente al sintetizador offline.",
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

interface I18nContextValue {
  lang: LangCode;
  setLang: (code: LangCode) => void;
  t: TranslationDict;
}

const I18nContext = createContext<I18nContextValue>({
  lang: "en",
  setLang: () => {},
  t: TRANSLATIONS.en,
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

  return (
    <I18nContext.Provider value={{ lang, setLang: setLangState, t: TRANSLATIONS[lang] }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  return useContext(I18nContext);
}
