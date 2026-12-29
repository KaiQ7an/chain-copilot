# ChainCopilot V3.0 UI/审美与交互工艺独立评审提案（Round 1 — Antigravity）

> **评审角色**：产品视觉工艺与交互主创（Antigravity）\
> **评审基线**：`KaiQ7an/v30-ui-polish`（完整镜像 `v27-v28-fullstack` 全部改动，基线 `190483a` / `KaiQ7an/v26-integrated`）\
> **评审依据**：全站 4 张 V3 实拍截图（`v3-preview-overview.png`、`v3-preview-slot-radar.png`、`v3-preview-lcl-studio.png`、`v3-preview-simulation-cvar.png`）、2 张 CVaR 实拍截图（`cvar-isolated.png`、`cvar-isolated-custom.png`）及 `frontend/src/` 全量 6 页面 + 8 子组件 + 全局样式逐行代码审阅。\
> **阶段状态**：Round 1 独立诊断与视觉提案（未修改任何前端源码，待 Round 2 与 Codex 达成统一设计规范后动刀落地）。

---

## 一、全站 6 页审美现状逐页打分（10 分制）与精确视觉缺陷清单

### 总览评分表

| 页面 | 核心组件 | 审美与工艺评分 | 一句话定性 |
|---|---|---:|---|
| **1. Executive Overview** | `ExecutiveOverviewPage.tsx` + `CarrierSlotRadarPanel.tsx` (`overview`) | **6.2 / 10** | 数据叙事极强，但首屏焦点倒置——重复入口挤压了核心 3 大演示场景 |
| **2. Shipment Operations** | `ShipmentOperationsPage.tsx` + `CarrierSlotRadarPanel.tsx` (`radar`) + `LclConsolidationStudio.tsx` | **7.3 / 10** | 全站基线最高、3D LCL SVG 出彩，但顶部壳层叠床架屋且裸露 API 路径 |
| **3. Risk Intelligence** | `RiskIntelligencePage.tsx` + `MethodologyDetailsPanel.tsx` | **6.4 / 10** | 行内 SHAP 抽屉概念优秀，但顶部失衡、操作条割裂、方法论默认展开过重 |
| **4. Decision Optimizer** | `DecisionOptimizerPage.tsx` + `Review.tsx` + `Dispatch.tsx` | **5.8 / 10** | 同一页面混装“成品面板”与“调试草稿”（`Review`/`Dispatch` 严重脱节） |
| **5. Simulation Lab** | `SimulationLabPage.tsx` + `RemediationStressPanel.tsx` + `StochasticPanel.tsx` + `ValidationPanel.tsx` | **5.3 / 10** | 学术硬核度最高，但视觉最粗糙——裸露无边框下拉框与 9 行黄色调试文本墙 |
| **6. AI Copilot** | `CopilotPage.tsx` | **6.7 / 10** | 对话与溯源结构清晰，但缺乏“当前订单上下文卡片”与结构化执行态反馈 |
| **全站综合均值** | 全局壳层 `App.tsx` + `ui.tsx` + `index.css` | **6.3 / 10** | **“强内核、拼装外壳”——具备 9 分的算法与行业纵深，停留在 6.3 分的工程原型外观** |

---

### 跨页面共性系统缺陷（导致“拼装感”与“廉价 AI 模板感”的根因）

1. **五套边框色与四套 CTA 按钮的视觉割裂**：
   - `ui.tsx` 的 `Panel` 使用 `border-slate-800/80 bg-slate-900/70`；而 `RemediationStressPanel.tsx` 用 `border-cyan-900/70 bg-slate-900/90`，`StochasticPanel.tsx` 用 `border-emerald-900/70`，`ValidationPanel.tsx` 用 `border-indigo-900/70`，`Dispatch.tsx` 用 `border-sky-900 bg-slate-900`。
   - 主按钮在全站出现 `bg-sky-500`、`bg-sky-400`、`bg-cyan-400`、`bg-emerald-400`、`bg-sky-500/20` 五种互相打架的视觉权重。
2. **过度饱和的多色堆砌（廉价“AI 炫彩”残留）**：
   - `index.css` 顶部的双径向光晕（`rgba(14,165,233,0.08)` 天蓝 + `rgba(99,102,241,0.06)` 靛紫）与 `App.tsx:136` 的 `from-sky-400 to-emerald-400 shadow-sky-500/20` Logo 图标块带有明显“AI SaaS 模板味”。
   - 同一视口内同时出现 sky / cyan / emerald / indigo / violet / amber / rose 七种高饱和色（如 `ExecutiveOverviewPage` 的 4 张 KPI 图标 + 10 步流程中的 5 色 `ModulePill`），视觉中心被彻底稀释。
3. **全局壳层冗余与截断瑕疵**：
   - 左侧导航栏（`App.tsx:167-170`，实拍 `v3-preview-overview.png`）：`Executive Overview` 副标题被截断成 `KPIs, 10-Step Workflow & Demo Ca...`，`AI Copilot` 截断成 `Hybrid RAG SOP & Exception Assist...`，一级导航出现省略号严重折损精致度。
   - 顶部 `<header>`（`App.tsx:249-265`）：`t.headerSubline`（`Calibrated XGBoost · OR-Tools CP-SAT · Raw-Score RAG Gate`）在全部 6 个页面机械重复，甚至出现在无关的 `Shipment Operations` 页头。
4. **双语切换割裂（EN/ZH 混排硬编码）**：
   - 实拍截图均处于 `English` 模式，但 `CarrierSlotRadarPanel.tsx` 与 `LclConsolidationStudio.tsx` 未接入 `useI18n()`，`RemediationStressPanel.tsx` 更直接硬编码了 `隔离历史重分析 / Isolated retrospective`、`公开 DataCo 历史重分析；示例成本...` 等中英夹杂原文。
5. **Recharts 首次挂载动画引发的视觉残影**：
   - 实拍 `v3-preview-simulation-cvar.png` 中，`P1 Remediation Action Distribution` 的柱状图在 0–1200 纵轴上被截获在极低高度（Recharts 默认 1500ms 动画未结束），切页时也有拖沓感。

---

### 逐页精确视觉缺陷清单（定位到组件与布局）

#### Page 1：Executive Overview（**6.2 / 10**）
- **首屏叙事焦点严重倒置**（`ExecutiveOverviewPage.tsx:167-196`，实拍 `v3-preview-overview.png`）：紧贴 4 张 KPI 卡片下方的 **5 张 Workbench 跳转卡**，与左侧 20px 外的侧边栏导航完全 1:1 重复，吃掉了约 170px 黄金首屏高度，直接把 **10 步流程详情抽屉** 和最能打动招生官/行业专家的 **3 大一键演示案例（5 段式决策卡）** 全部挤出 1440×900 首屏之外（需滚屏近 2 屏才可见）。
- **缺少 30 秒价值锚点（Hero）**：页面直接以 4 张偏技术口径的 KPI（如 `Brier 0.1827 · ECE 0.0161`、`EN R@3=1.00`）冷启动，没有一句高管级定位陈述，也没有首屏直达三大典型异常场景的入口。
- **10 步流程卡片色彩过载**（`CarrierSlotRadarPanel.tsx:1402-1444`）：10 张小卡里堆叠 `STEP 01`、英文名、中文名、绿色圆点及 5 种彩色的 `ModulePill`（violet/sky/indigo/amber/emerald），视觉噪音大；且卡片与下方 800px 处的场景选择器离得太远，切换场景时用户根本看不到上方绿点联动。
- **腰部合规横幅突兀断层**（`CarrierSlotRadarPanel.tsx:1357-1391`）：蓝色提示条夹在“模块卡”和“10 步流程”中间，像广告横幅一样打断了页面节奏。

#### Page 2：Shipment Operations（**7.3 / 10**）
- **面向用户的 Tab 标签裸露后端路由**（`ShipmentOperationsPage.tsx:58-82`，实拍 `v3-preview-slot-radar.png`）：子页签内嵌 `/api/v1/freight` 与 `/api/v1/lcl` 等宽徽章，像接口调试工具而非决策产品。
- **顶部五层“套娃壳层”挤压有效内容**（`v3-preview-slot-radar.png`）：从页面顶到航次表格第一行，依次叠了 5 层壳体：Page Header → Sub-Tab Bar → 蓝色 Provenance Banner（标题 `Carrier Capacity & Slot Radar`）→ 外层 `Panel` 标题（**再次重复** `Carrier Capacity & Slot Radar · 承运人放舱监控雷达`）→ 4 张 KPI 卡。直到视口过半才见到核心数据表。
- **双 `<h1>` 冲突与样式脱节**（`LclConsolidationStudio.tsx:1138-1174`）：`App.tsx` 已有 `<h1>Shipment Operations</h1>`，而 `LclConsolidationStudio` 内部又渲染了一个带独立卡片壳的 `<h1>LCL Container Consolidation Studio</h1>`；且其 4 张 KPI 卡（`lines 1289-1379`）完全手写而非复用 `KpiCard`。
- **3D 排箱画布的“积木感”待升级为“精密工程蓝图”**（`LclConsolidationStudio.tsx:311-575`，实拍 `v3-preview-lcl-studio.png`）：当前 3D 几何算法和 CoG 垂线表现非常扎实，但色板（高饱和橙 `#F59E0B`、薄荷绿 `#34D399`、亮紫 `#A78BFA`）偏卡通积木，缺少底部坐标刻度细节、集装箱门框景深层次以及画布内浮层图例 HUD。
- **放舱雷达告警流与备选船司卡片层次偏平**（`CarrierSlotRadarPanel.tsx:1940-2038`）：告警流未按严重级使用左侧色条轨道区分，所有告警卡视觉重量近似。

#### Page 3：Risk Intelligence（**6.4 / 10**）
- **顶部 3 列 KPI 条结构失衡**（`RiskIntelligencePage.tsx:154-195`）：前 2 列是标准 `KpiCard`，第 3 列突然塞入一块布局/字号/按钮风格完全不同的“下一步跳转卡片”，破坏横向基线对齐。
- **操作工具条割裂为两排**（`lines 198-246` vs `lines 263-298`）：CSV 上传/模板/重置单独占一条圆角横条，搜索框与风险等级下拉又放在下方 `Panel` 右上角，操作动线分散。
- **行内展开 SHAP 区域“多层浅色套框”对比度偏弱**（`lines 388-524`）：`bg-slate-950/75` 内再嵌 `bg-emerald-500/5`、`bg-sky-500/5`、`bg-slate-900/60`，边框明度接近；`contextual_shap` 图表左侧 Y 轴直接输出原始字段名（如 `Days for shipment (scheduled)`）易截断。
- **方法论折叠面板默认展开过重**（`RiskIntelligencePage.tsx:88`：`useState(true)`）：首屏刚看完风险表格，下面立刻铺开 3 张高密度学术统计表（ML Benchmark、50-Query RAG、IPW/AIPW 因果检验）+ 校准曲线，导致页面极长、业务与研究视图边界模糊。

#### Page 4：Decision Optimizer（**5.8 / 10**）
- **`Review.tsx` 与 `Dispatch.tsx` 严重拖垮整页完成度**：
  - `Review.tsx:11-38` 缺乏排版层次，用长句串联参数，表头与行距局促，内部 `<details>` 直接堆砌 `<div className="border-t">` 纯文本。
  - `Dispatch.tsx:30-63` 使用独立 `border-sky-900 bg-slate-900`，策略切换做成带下划线的 `<button className="p-2 text-sky-200 underline">`，与主页面现代控件完全不是同一代 UI。
- **同组优化结果被三重重复展示**：`Review.tsx` 表格刚对比完 CP-SAT / Bang-for-Buck / Risk-First，紧接着下方又放 3 张大 KPI 对比卡（`DecisionOptimizerPage.tsx:480-532`），再下方又放一张对比同一组数据的柱状图（`lines 535-565`），信息冗余严重。
- **求解参数区缺乏分组呼吸感**（`lines 311-457`）：2 个滑块 + 1 个下拉 + 2 个预设按钮 + 4 个运力输入框 + 2 个约束输入框全部铺在同一块 `bg-slate-950/60` 灰底里，没有“规模与预算 / 硬性约束边界 / 场景预设”的视觉分区。
- **求解过程整片白闪/塌陷**（`DecisionOptimizerPage.tsx:71`）：每次点击求解或切换日期前先执行 `setOptResult(null)`，导致下半页瞬间清空高度塌陷，再猛然弹回。

#### Page 5：Simulation Lab（**5.3 / 10**）
- **未样式化的裸 `<select>` 与 9 行黄色调试日志墙**（`RemediationStressPanel.tsx:167-187`，实拍 `v3-preview-simulation-cvar.png`）：
  - 顶部的 `Audit mode` 与 `Artifact source` 下拉框仅有 `bg-slate-900 text-sky-200`，**无边框、无圆角、无内边距**，紧贴纯文本 `<label>`，视觉观感极差。
  - 下方直接倾倒 9 行纯 `text-amber-200` 文本（含文件路径、日期切分、中英混排声明），压在页面主标题 `V2.4 P1 & P2...` 上方，像程序报错日志而非专业研究台。
- **三个子页签外框三色打架 & 按钮三色打架**：CVaR 页用青色边框+`bg-cyan-400`，SAA 页用翠绿边框+`bg-emerald-400`，Validation 页用靛蓝边框，缺乏统一设计语言。
- **陈旧 `<br/>` 表单排版**（`RemediationStressPanel.tsx:379-424`、`StochasticPanel.tsx:419-507`）：全部使用 `<label>标题<br/><input/></label>`，控件高度与宽度参差不齐。
- **原始蛇形枚举名直出界面**（`cvar-isolated-custom.png`）：表格直接显示 `baseline_no_remediation`、`static_heuristic_remediation`、`risk_neutral_expected` 等代码键名，缺乏可读标签。
- **加载态完全缺失**（`ValidationPanel.tsx:194`）：数据未返回时 `return null`，切入第 3 个子页签会出现整页黑屏闪烁。

#### Page 6：AI Copilot（**6.7 / 10**）
- **缺少可视化的“当前订单上下文锚点”**（`CopilotPage.tsx:148-184`）：顶部仅用一个小型 `<select>` 显示 `ORD-76826 (78%)`，缺少一栏精炼的订单情报微卡（航线/市场、当前运输方式、销售额、校准延误概率、风险徽章），用户提问时难以直观感知 Copilot 正在分析哪一单。
- **顶部状态栏混排冗余且暴露内部枚举**：`RAG: offline_onnx_minilm_l12` 等后端常量名直接作为胶囊展示，与两个下拉选择器挤在同一行。
- **输入框与思考态偏基础**：单行 `<input>` 缺少现代指令栏的精致感与发送快捷键提示；`sending` 仅显示一行裸文字，缺少拟真对话气泡与分阶段管线执行骨架。

---

## 二、Antigravity 视觉美学与交互工艺升级主张

### 1. 整体气质定位：**Maritime Precision Instrument（深海航海精密仪器 × 现代定量决策台）**
- **拒绝廉价“AI 紫蓝发光风”**：彻底移除 `index.css` 顶部的靛紫/天蓝渐变大光斑与 Logo 的亮蓝绿渐变阴影，转向 **Linear × 现代海事导航仪 × 瑞士定量研究出版物** 的克制质感——深邃、冷静、高对比、微边界、零装饰噪音。
- **四阶明度表面阶梯（Elevation Ladder）**：
  - **L0 画布底层**：`#070B12`（深海墨蓝黑，极克制顶缘微光 `rgba(56,189,248,0.035)`，绝无紫色光晕）。
  - **L1 主卡片表面**：`#0D131F`，配合 `1px solid rgba(148,163,184,0.12)` 细边框 + 顶部 1px 微高光内阴影（`inset 0 1px 0 rgba(255,255,255,0.04)`），不靠厚重阴影而是靠精准明度差拉出层次。
  - **L2 嵌套控件/表格凹槽**：`#111927`，边框 `rgba(148,163,184,0.09)`。
  - **L3 悬停/激活态/浮层**：`#172235`，边框 `rgba(148,163,184,0.22)`。
- **严格收束的四色语义纪律（1 主交互色 + 3 业务语义色）**：
  - **主交互品牌色（Ocean Steel）**：`#38BDF8`（激活态/焦环/关键指标链接），所有页面的主按钮统一收束为唯一的高对比度 **Ocean Primary**（`bg-sky-400 text-slate-950 hover:bg-sky-300` 或 `bg-sky-500 text-slate-950`），彻底消灭青/绿/蓝混战的 CTA。
  - **正向/最优/放舱可用（Seafoam Emerald）**：`#10B981` / `#34D399` — 仅用于最优解、平衡 CoG、可订舱位与正向收益。
  - **治理/人工审批/方法学警示（Signal Amber）**：`#F59E0B` / `#FBBF24` — 仅用于人工审批门禁、低库存、样本参数披露与诚实负面发现。
  - **高危/售罄/不可行（Beacon Coral-Rose）**：`#F43F5E` / `#FB7185` — 仅用于高风险订单、SOLD_OUT/CANCELLED、负毛利与错误告警。
  - **退役多余的紫/靛装饰色**：从外框、图标底色与横幅中彻底清除 `indigo`/`violet` 装饰色，让界面一眼克制高级。
- **精密字体与数字纪律**：
  - 标题系统：`Inter`（H1 `22px` `tracking-[-0.02em]`、H2 `15px`、H3 `13px`、微标签 `10.5px` 大写 `tracking-[0.06em]`）。
  - 全站数据强制 `font-mono tabular-nums`，所有货币、百分比、天数、坐标对齐如印刷级年报。

### 2. 导航壳层、首屏 Hero 与 3 大一键演示案例（30 秒惊艳招生官）
- **导航壳层精修（`App.tsx`）**：
  - **品牌徽标升级**：以深海暗金属微边框圆角方标 + 锐利海运雷达/脉冲线描图标替代高饱和蓝绿渐变块，版本号以低调等宽微胶囊呈现。
  - **零截断导航项**：精简 6 个页面的二级描述为 2–3 词短标签（如 `Workflow · 3 Demo Cases`、`Slot Radar · 3D LCL`、`Delay Triage · SHAP`、`CP-SAT · Shift Replay`、`CVaR95 · SAA · Audit`、`Hybrid RAG · SOPs`），彻底消除 `...` 省略号；左侧激活指示条精修为 2.5px 锐利海蓝标尺 + 柔和底面提亮。
  - **航空仪表风格底部遥测条**：将 4 行松散状态压缩为紧凑 2×2 精密指示格（`API LIVE` / `LLM` / `RAG` / `DataCo`），视觉更利落。
  - **去重页头**：移除机械重复的 `headerSubline`，改为每页专属的 1 句精准副标题 + 按需出现的右侧上下文胶囊（Active Order 仅在 Risk / Optimizer / Copilot 展示）。
- **Executive Overview 首屏重构（黄金 30 秒叙事动线）**：
  1. **紧凑高管 Hero 命令头（~110px）**：左侧一句清晰价值宣言（“端到端海运货代决策智能指挥台：风险校准 → 放舱雷达 → 3D 拼箱 → 精确优化 → 隔离压力审计”）+ 只读合规微徽章；右侧直接摆放 **3 个高质感“一键演示场景”主启动胶囊**（`01 爆舱缺位` / `02 需求激增` / `03 船期取消`），点击即聚焦 5 段式决策卡并联动高亮十步流程节点。
  2. **统一 4 格核心 KPI 条**：保留 4 项最硬核指标，图标槽改用克制单色细边框，数字与副指标拉开主次对比。
  3. **果断删除重复的 5 张 Workbench 跳转卡**（释放 170px 黄金高度），让 **三大一键演示场景的 5 段式决策卡（What Happened → Quantified Options → Why Recommended → Risks Borne → Human Approvals）** 直接跃入首屏/半屏可视区；下方以紧凑、可折叠详情抽屉的 **10 步货代全流程轨道** 承接全局架构视图，点击任意步骤卡片内的模块胶囊（`Radar` / `LCL` / `XGBoost+SHAP` / `CP-SAT+CVaR` / `Copilot`）即可直达对应工作台。

### 3. 全站核心组件的视觉统一语言
- **统一基础原语升级（`ui.tsx`）**：
  - `Panel`：统一 L1 表面、标题栏节奏与可选状态徽章，取代 4 个独立面板各自为政的彩色外框。
  - `KpiCard`：扩展支持可选 `progressPct`（进度条）与 `badge`，让 `LclConsolidationStudio`、`CarrierSlotRadarPanel`、`ExecutiveOverview`、`RemediationStressPanel` 全部使用同一张精密 KPI 卡。
  - `SegmentedTabs`：统一 `ShipmentOperationsPage`、`SimulationLabPage` 与 LCL 视图切换器的分段控件外观，**剔除 `/api/v1/...` 后端路径**，换用清晰语义副标签或简洁图标。
  - `ProvenanceStrip`：将 `RemediationStressPanel` 顶部的 9 行黄色调试文本墙和 `CarrierSlotRadarPanel` 的重复横幅统一收拢为 **1 行精密治理元信息条 + 可展开“数据切分与审计路径详情”**，同时将“负面发现（取消航次锁定策略劣于启发式 / 激增下毛利为负）”以独立的琥珀色学术披露微卡优雅呈现——既保留 100% 学术诚实度，又彻底消灭 stderr 观感。
  - `FieldControl`：统一全站 `<select>` / `<input>` 高度（`34px`）、圆角（`rounded-lg`）、L2 深底、细边框与聚焦环，彻底清理无边框下拉框与 `<br/>` 布局。
- **Recharts 图表统一工艺**：
  - 抽取统一 `CHART_THEME`（细虚线网格 `rgba(148,163,184,0.09)`、等宽刻度字号 `10.5px`、深墨半透明毛玻璃 Tooltip + 1px 亮灰边、统一 4 色数据色板）。
  - 将静态/审计图表默认设为 `isAnimationActive={false}`（或极短 240ms），确保切换页签与实拍截图零残影、瞬间完整呈现。
- **LCL 3D 排箱 SVG 画布升级（“海事 CAD 工程蓝图”）**：
  - 画布底面升级为深蓝工程制图网格（`#070C16` + 微细点阵/米标刻度），集装箱外框增强前门框虚实景深对比。
  - 货物箱体默认色板由高饱和彩虹色调整为**建筑/工业蓝图色系**（钢蓝 `#38BDF8`、海泡绿 `#2DD4BF`、暖赭 `#EAB308`、珊瑚橙 `#F97316`、钛灰蓝 `#64748B`、琥珀金 `#F59E0B`），保持极高辨识度的同时呈现高端 CAD 质感。
  - CoG 重心标靶升级为双环十字准星 + 微标签胶囊，并在 SVG 右上角/左下角叠加简洁的半透明图例 HUD（箱型尺寸、重心偏移状态、交互提示）。
- **放舱雷达告警流（`CarrierSlotRadarPanel`）**：
  - 每条告警卡左侧增加 **3px 语义严重度色轨**（`critical` 珊瑚红 / `high` 琥珀 / `medium` 海蓝），头部高亮状态跃迁公式（`SOLD_OUT 0 TEU → AVAILABLE 5 TEU`），冷却去重与静默时段作为低调等宽右对齐标签展示。

### 4. 精致微交互与状态反馈体系
- **丝滑无跳动的加载与切换体验**：
  - 用结构化 `PanelSkeleton`（KPI 骨架条 + 表格行微闪脉冲）替代全站所有裸文字 `PanelFallback` 及 `ValidationPanel` 的 `return null`。
  - 修复 `DecisionOptimizerPage` 的 `setOptResult(null)` 塌陷问题：求解中保留上一次结果并叠加柔和 `opacity-60` 与“正在求解 CP-SAT…”微标，杜绝整页跳动。
  - 页面与子页签切换增加克制的 `160ms` 淡入微位移（严格包裹 `@media (prefers-reduced-motion: reduce)`）。
- **人工审批边界徽章的清晰分层（Governance Hierarchy）**：
  - `Auto`：低饱和海泡绿细边微胶囊（表示规则内自动建议，无需高管介入）；
  - `Supervisor`：琥珀描边胶囊 + `UserCheck` 图标；
  - `Operations Manager` / `Manual Sign-Off`：高对比琥珀底微胶囊 + 盾牌锁定图标，配合 5 段式决策卡内可勾选的审批复核清单，让“Human-in-the-Loop / 严禁自动订舱”的治理克制成为全站最有记忆点的视觉签名。
- **空态与错误态精修**：
  - 为表格筛选 0 命中、Copilot 初始态、API 503 降级提供带图标、1 句清晰原因与 1 个恢复按钮（如“清除筛选”/“重试连接”）的统一结构卡片。

---

## 三、提交给搭档 Codex（设计系统主审）的 Round 2 讨论议题

在进入代码实施前，希望与 Codex 就以下 **5 个核心审美与架构取舍点** 拍板对齐：

### 议题 1：色彩收敛边界——“纯粹深海单主色” vs “微模块色标”
- **我的倾向**：全站底色统一深海墨蓝黑（`#070B12` / `#0D131F`），**彻底移除** `index.css` 紫色背景光晕以及 `RemediationStressPanel` / `StochasticPanel` / `ValidationPanel` / `Dispatch` 各自的青/绿/紫/蓝外框色；所有主 CTA 统一为唯一 Ocean Steel 主色（`sky-400/500`），绿/琥珀/红严格限定为数据与治理语义。同时 V3.0 专注深色指挥台单主题，不引入浅色模式增加维护面。
- **请 Codex 拍板**：是否完全同意“零彩色外框 + 唯一主 CTA 色”的强收敛方案，还是希望在 6 页顶部或子页签保留极轻微的模块识别色点？

### 议题 2：Executive Overview 首屏大重构——“删掉 5 张重复模块卡”与“场景前置”
- **我的倾向**：**果断删除** `ExecutiveOverviewPage` 中与左侧边栏 1:1 重复的 5 张 Workbench Jump Cards，并在顶部建立紧凑 Hero + 3 场景快捷启动胶囊；同时将 **3 大一键演示场景（5 段式决策卡）提到 10 步流程上方**（或将 10 步流程精简为 1 行横向紧凑进度条置顶、紧跟 5 段式决策卡，点击步骤再展开详情），确保招生官打开首页 10 秒内即见核心亮点，无需大幅滚动。
- **请 Codex 拍板**：(A) 删 5 张重复模块卡，结构为 `Hero → 4 KPI → 3 场景 5 段决策卡 → 10 步流程`；还是 (B) 删 5 张重复模块卡，结构为 `Hero → 4 KPI → 紧凑 10 步单行轨道（默认收起详情） → 3 场景 5 段决策卡`？

### 议题 3：高密度面板的“渐进式披露”边界（去重与折叠）
- **`RemediationStressPanel.tsx`**：将顶部 9 行裸露黄色文本（路径、切分、免责声明、负面发现）拆为：① 顶部 1 行整齐的 **Audit Controls + Provenance 胶囊条**（控件样式化）；② 一张紧凑的 **Honest Audit Findings 琥珀色摘要卡**（突出关键负面发现与验证集选型结论）；③ 完整切分明细与相对路径收入可展开 `<details>`。
- **`DecisionOptimizerPage.tsx` + `Review.tsx`**：`Review.tsx` 与主卡片区重复汇报了同一组 CP-SAT vs Greedy 指标。建议把 `Review.tsx` 重构为紧凑的 **“Run Diagnostics & Constraint Audit”** 精简摘要带（严格保留 `data-testid="review"` 及全部关键核对数据），消除与下方 3 张对比卡的重复感；同时将 `Dispatch.tsx` 全面纳入统一 `Panel` 与表单原语体系。
- **`RiskIntelligencePage.tsx`**：建议将 `MethodologyDetailsPanel` 改为**默认折叠**（`useState(false)`），并在折叠条标题右侧嵌入关键指标微徽章（`AUC 0.773 · ECE 0.0161 · RAG EN 1.00 / ZH 0.87`），让运营分诊视图更清爽，点击即可展开完整学术审计。
- **请 Codex 拍板**：以上 3 处渐进披露重组是否会在任何方面影响评审者快速核验学术指标或既有 E2E 断言？

### 议题 4：果断删减的视觉冗余清单
建议在 Round 3 实施中果断清理以下“开发者调试痕迹”：
1. 删除 `ShipmentOperationsPage` 子页签里的 `/api/v1/freight` 与 `/api/v1/lcl` 路径胶囊；
2. 删除 `App.tsx` 页头在 6 页机械重复的 `headerSubline`，改为每页专属精炼副标题；
3. 删除 `LclConsolidationStudio` 内部重复的 `<h1>` 外壳与 `CarrierSlotRadarPanel` 内部与面板标题重复的二级横幅；
4. 表格与徽章中将 `baseline_no_remediation`、`static_heuristic_remediation`、`offline_onnx_minilm_l12` 等蛇形枚举映射为干净可读标签（原始 code 保留在 tooltip 或明细中）；
5. 静态审计 Recharts 图表关闭默认长动画（`isAnimationActive={false}`），消除截屏半截柱图与切页迟滞。
- **请 Codex 拍板**：上述 5 项清理是否有任何一项需要保留（例如某些测试依赖原始枚举字符串精确匹配）？

### 议题 5：组件边界、i18n 范围与测试契约底线
- **测试契约保护**：全量保留现有 `data-testid`（`nav-*`、`ops-tab-*`、`sim-tab-*`、`remediation-cvar`、`audit-provenance`、`run-cvar-sim`、`cvar-sim-result`、`stochastic`、`pareto-tooltip`、`validation`、`validation-provenance`、`review`、`dispatch`、`day-*`、`plan-*`、`waves`）及语义化 ARIA role（`tablist`/`tab`/`tabpanel`、`role="alert"`）。
- **i18n 统一边界**：目前切换 `English` / `简体中文` 时，`CarrierSlotRadarPanel`、`LclConsolidationStudio` 与 `RemediationStressPanel` 会出现中英混杂。建议在精修时顺手将这三处的主标题、横幅、按钮与表头接入 `useI18n()`（至少保证 `en` 与 `zh-*` 干净无混排）。
- **零新依赖约束**：严格仅用现有 Tailwind CSS v4 + `lucide-react` + `recharts` + `index.css` 原生 CSS 变量与动画，不引入任何新 npm 包，保持 Vite 首包体积极致精简。
- **请 Codex 拍板**：请确认共享原语拆分方案（扩展 `ui.tsx` + 新增 `chartTheme.ts`）与 i18n 覆盖深度，Round 2 拍板后我即在 `v30-ui-polish` 全面落地并交付全站 6 页实拍验收对比。
