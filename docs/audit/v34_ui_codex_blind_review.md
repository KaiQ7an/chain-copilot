# Chain-Copilot v3.4 浅色 Control Tower 独立盲审

**APPROVED · 最终签收 · 2026-12-30**

对照基线 `fc6d29e`、同级 `v34-minimal-light-ui` 当前源码、八张刷新实拍以及该树的 `docs/audit/v34_ui_codex_closeout.md`，六项 P1 均通过复核，关联 P2 已处理。未发现剩余阻断项。下文源码路径相对目标树 `frontend/src/`。

## 六项复核

|项目|独立核验结果|
|---|---|
|预算与数据来源|views/ExecutiveOverviewPage.tsx:60–71、432–454 明示假设。01 实拍显示 174 × $12 = $2,088，减去 $250 上限为 $1,838，明确区分需求与实际支出。全局指标与队列分列，缺值不补造进度。views/RiskIntelligencePage.tsx:195–212 将原序第 31 条以后的目标订单置顶，队列指引已改为选单号或建议。|
|审批与长答|views/CopilotPage.tsx:86–98、269–276 定位最新卡片顶部，上翻可停止跟随。components/CopilotStructuredCard.tsx:100–106、299 使审批条可聚焦、吸顶并清理行动列表强调符。06 中 $60 升级的主管审批要求与依据位于 y≈323–393，问题、订单和 SOP 同屏可见。|
|字号、间距和状态|index.css:249–262 恢复 16px 根字号和 14px 正文，辅助文字恢复 12px，标题与主 KPI 20px。01、05b 主值基线一致，02b 标题和视图控件分行，04、05 普通状态已改点标。|
|对比度|按 index.css:52–59、86–91 独立复算，#4B5563 对 #F9FAFB 为 7.23∶1，对 #F3F4F6 为 6.87∶1。#6B7280 对白为 4.83∶1，对 #F9FAFB 为 4.63∶1。components/chartTheme.ts:10 将轴线与装饰网格分开，输入边框、滑轨与必要轴线达标。02b 货箱边缘及尺寸标签可辨。|
|策略完整显示|components/OnlineDecisionLab.tsx:296–366 保留原生 select、标签和焦点提示，显示层随同一值换行。05b 中 Shadow Price (Online Dual) 和 Greedy (Myopic Online) 均完整。|
|五语|i18n.tsx:1278–1283 接入日西语字典并保留繁中分支，workbenchCopy.ts:37、165、375–379 抽查区域、LCL、预算与假设文案均有对应译文。数据原文、引文与状态码按来源保留。|

## 刷新实拍复评

八张均为 1440×900 英文亮色图。沿用初审评分维度。哈希为 SHA-1 前十位。

|视图|哈希|评分|复核要点|
|---|---|---:|---|
|01 总览|194beb5e14|9/10|金额右对齐，估算说明清晰，原满格进度已移除。|
|02 放舱雷达|6693baedea|9/10|状态有点标和文字，长航线代码可换行，数字列对齐。|
|02b LCL|79d142bb3b|9/10|72/28 工作区、完整蓝图、重心与八步装载顺序均可读。|
|03 风险|a82d5e675e|9/10|灰底市场与原始风险值清楚，SHAP 标签完整。|
|04 优化器|94433143be|9/10|灰底耗时、控件边界及滑轨清楚，审批提示保留。|
|05 仿真|cd2bc2f869|9/10|方法限制和六行策略清晰，验证策略使用点标。|
|05b 在线决策|f32278e2bc|9/10|选择器改为两行，完整策略名与 KPI 对齐。|
|06 Copilot|73c54d3fcd|9/10|审批条位于首屏，标题无遮挡，回答卡片已利用可用宽度。|

## 签收范围

独立执行 `git diff --check fc6d29e` 通过。重新对比 TSX 固定标识 50 个、动态模板 6 类，集合与基线完全一致。components/CarrierSlotRadarPanel.tsx:1415 仍传递 sailing_cancellation，components/PolicyComparison.tsx:260 保留同目标恢复率两位小数。已追踪差异均在前端，未发现后端、冻结 JSON 或依赖清单变动。新增的 **frontend/src/workbenchCopy.ts 尚未跟踪**，交付时须随引用它的源码一起纳入。

64 次页面测量、50 次策略核对、19 路接口成功、4/4 测试及 Vite 构建结果来自实施方复验记录。该记录另列一次超限参数探测的预期 422。本次只读复核未重跑浏览器、服务、构建或测试，未穷举动态后端回答及外部模型。签收限于本次审查快照。

---

## 初审归档（以下评分、问题及行号仅对应修复前版本）

**初审要求修订，现已关闭** · 2026-12-30 · 基线 `fc6d29e` · 目标为同级 `v34-minimal-light-ui` 工作树。以下路径默认相对该树的 `frontend/src/`，行号按审查时快照。P0 为阻断或越权，P1 为交付前应修正，P2 为细节与一致性。未发现 P0。建议先解决决策数据来源和审批可见性。

只读目检 `docs/audit/v34-light-*.png` 全部八张 1440×900 英文亮色实拍，并逐项比对源码和基线。首批图导航只剩 “AI C…”，06 和 05b 完全相同。复查新图已解决这两项，以下以新图为准。未启动服务或构建，未复跑另一工作区的 E2E。暗色、系统切换、键盘、五语和 Tooltip 依据源码检查，不能据此宣称全部运行态通过。评分为独立审阅判断，每视图按视觉规范 4 分、信息可读性 3 分、交互与契约 3 分。

## 逐图结果

|实拍编号及 SHA-1 前十位|分数|画面与结论|
|---|---:|---|
|01 总览 fce07d23bf|7/10|标题、四 KPI 和双栏沿 x≈141–1299 对齐，六个导航完整，建议徽章浅蓝、风险圆点清楚。四条资源条均满格，预算与引擎状态缺少可验证量纲。|
|02 放舱雷达 1196fb2e7d|8/10|费率、可靠性、TEU 靠右，转移前后有文字和小圆点。多组次要信息明显小于 12px，警报流彩边仍重。|
|02b LCL 5ee5964f50|8/10|蓝图约 823px、检查器约 320px，符合 72/28。尺寸、CoG 标签有底板。图题两行、说明三行，控件挤占标题。首屏底部仅见部分箱体，不能验证所有面。|
|03 风险 e068fc8e21|8/10|正负 SHAP 条分明，六项标签完整。展开行浅灰底上的市场和 raw 风险太淡，说明区小字密集。|
|04 优化器 81788bf5f7|8/10|三栏布局与求解表对齐，滑轨清楚。OPTIMAL 彩色方签、淡灰输入边界及选中行耗时需调整。|
|05 仿真 a900faaa77|8/10|四个子页、五种情景和六行策略完整。警告底色有语义，保留方法限制，正文和表内数字偏小。|
|05b 在线决策 859c4422b5|7/10|左右图趋势、图例与轴标签可辨。约 x=393–604、y=414–445 的策略框在 “Shadow Price (Online Du…” 处硬切。四张 KPI 中有进度条的数值偏高约 9px。|
|06 Copilot 6664950b57|7/10|最新拒答图显示审批、拒答、问题、订单及 SOP，外层已滚动，标题被吸顶栏遮挡，内层右侧约 290px 空白。上一版长答图 65a571d7f0 从第 4 项开始，审批在视野上方。|

全图未见旧黑色侧栏、旧暗块、青色发光或装饰渐变。LCL 青绿为货物编码。顶部与主体使用 1200px 上限，见 App.tsx:224–260、358。index.css:36–80、274–301 实现指定底色、1px 线、8px 卡片、极轻阴影、蓝色徽章和 8px 点。表格数值总体靠右，cc-num 在 index.css:268–271 设置等宽数字。

## P1 必修

1. **总览把假设呈现为已用额度。** views/ExecutiveOverviewPage.tsx:59–70、422–491 以高风险单数乘固定 12 美元并封顶，图中 174 单直接显示 $250 / $250。缺数据仍可显示 45 个槽位、250 美元、85% 召回率以及恒为 100% 的优化器条。移除虚构进度，使用同批已求解结果或只列预算上限。若保留估算须显示单价假设、需求及超额，缺值用破折号。App.tsx:161、405–414 传入上传订单，队列说明仍称留出集且 KPI 使用全局数据。给队列标明当前 CSV 和范围，独立标记全局指标及来源，App.tsx:204–212 页脚随 fixture 状态变化。
2. **长回复可能跳过审批警示。** views/CopilotPage.tsx:88–92、358–367 每次 messages 或 sending 变化强制到底。components/CopilotStructuredCard.tsx:85–141 的审批和拒答条实际存在，但长回复会跳过。新回复定位到最新卡片顶部，审批状态在该卡片滚动期间保持可见，用户上翻时停止抢滚动。用长回复、拒答和需主管审批各验一次，检查键盘能读到警示。
3. **全局字号和间距偏离。** index.css:249–260 将 html 设为 14px，Tailwind 的 text-xs、gap-4、rounded-lg 实际为 10.5、14、7px，cc-control:333–341 仅 31.5px 高且字号 13px。见 components/CarrierSlotRadarPanel.tsx:2236–2290、RemediationStressPanel.tsx:364、534、CopilotStructuredCard.tsx:288–299 及 views/ExecutiveOverviewPage.tsx:340–375。恢复根字号 16px，body 和 #root 明确 14px，统一 20/14/12，清除显式 10/11/13/18px，主网格按 8/16/24px，复查表头和窄屏。
4. **选中行小字不达标，必要图形边界太浅。** 见下表。views/RiskIntelligencePage.tsx:461、482、495 和 components/Review.tsx:107、134 的灰底次文改用 secondary。表面分割线保持原色，单独为控件边界、有效坐标轴、必要参考线及 CAD 边缘设高对比变量，勿全局加深卡片边框。
5. **在线策略名被截断。** components/OnlineDecisionLab.tsx:295–335 在桌面五等分，index.css:354–356 还预留 2rem。给策略与比较器更宽的列，放不下改两行，在选择框下提供完整可换行的选中值。五语及 1024/1440px 均检查最长策略名。
6. **日语与西语切换后仍有成片英文。** views/ExecutiveOverviewPage.tsx:32–36、202–208、275–278、316–328、415–426 仅给部分标题做 ja/es 分支，表头、说明和预算直接回退英文。i18n.tsx:1277–1281 的通用 tx 同样只处理中文，影响 components/LclConsolidationStudio.tsx:1156–1171 等。移入五语字典，补齐可见文案与 aria-label，保留专有名词。繁中抽查见下文。

## P2 一致性和可操作性

- views/ExecutiveOverviewPage.tsx:275–278、337–391 宣称点击任意行，实际仅单号与建议按钮触发。改指引并为重复建议按钮加订单号可访问名称。队列先排序取六条（53–57），views/RiskIntelligencePage.tsx:129–131、183–197、454 按原序仅渲染前 30 条。若入选订单落在原序第 31 条以后，跳转可能看不到展开项。进入时置顶目标或定位对应分页，以乱序 CSV 验证。
- components/CopilotStructuredCard.tsx:293–299 直接渲染 opt，上一版长答实拍可见 “Order of Execution**”。在展示层安全清理孤立 Markdown 符号，保留原始引用和原文折叠区。views/CopilotPage.tsx:225–240、components/Review.tsx:34–42、RemediationStressPanel.tsx:546 将普通状态改为 cc-dot 加文字，保留必要的审批、拒答及审计警示。
- components/ui.tsx:184–196 统一 KPI 主值基线并预留进度槽。components/LclConsolidationStudio.tsx:1367–1422 让视图和楼层按钮在标题下独占一行。views/RiskIntelligencePage.tsx:621–630 给轴显式主题色，避免 Recharts 默认轴色在暗色失配。

## 对比度复算

按 sRGB 线性化后用 (L亮+0.05)/(L暗+0.05) 计算，不以抗锯齿边缘采样。普通文本目标 4.5，必要图形与控件目标 3。装饰网格和卡片分隔线不单独判作 WCAG 失败。

|对象和源码|前景 / 背景|比值与结论|
|---|---|---|
|components/chartTheme.ts:7–48，components/ResourceTimeline.tsx:59–83、121–159|#6B7280 / 白，#374151 / 白，#111827 / 白|4.83、10.31、17.74。刻度与 Tooltip 配色通过，未拍悬浮态。|
|index.css:52–58，选中行|#6B7280 / #F3F4F6|4.39，失败。普通 #F9FAFB 底为 4.63。|
|index.css:54–74、557–630|灰轨、蓝轨 / #F9FAFB，蓝字 / #EFF6FF|4.63、6.41、6.16，通过。滑轨是硬切双色。|
|index.css:53–66、87–100、333–337|#E5E7EB / 白，#273244 / #0D131F，#D1D5DB / 白|1.24、1.44、1.47。网格仅宜装饰，图表轴和依靠边框辨认的输入框需单独增强。|
|components/LclConsolidationStudio.tsx:465–488、561–585、616–618、667–703、792–794、1109，components/chartTheme.ts:52–60|灰轮廓 / 白，#4F46E5 / 暗色 #0D131F|4.83、2.96。亮色尺寸和标签清晰，暗色靛蓝箱体对 plot 不足 3，阴影面还会变暗。按主题调整描边，选中时加双层轮廓。|
|状态点及警示|绿、红 / 白，棕 / #FFFBEB|5.02、6.47、4.84，通过。|

## 契约与范围

- 比对基线和当前全部 TSX 的 data-testid、testId 属性与配置，去掉注释、查询选择器及重复值，固定值 50 个，模板 6 类，两侧集合完全相同。涵盖要求的 18+3，未见删除。动态前缀 nav、day、plan、theme-option、online-regime、v33-quick-prompt。components/ui.tsx:108、269、318 仍透传。静态完整性不代表所有条件分支已运行。
- App.tsx:151–158、216–259、295–326 保留跳转主内容、页标题聚焦、原生按钮、aria-current 和主题方向键。components/ui.tsx:235–269 支持左右、Home、End。LCL 图形本身以鼠标操作，components/LclConsolidationStudio.tsx:1541–1569 提供等价原生选箱器，index.css:686–696 为 72fr/28fr、右侧最小 260px。
- 三案例在 components/CarrierSlotRadarPanel.tsx:1359–1380。停航传 cvar 和 sailing_cancellation，经 App.tsx:172–190、462–468 到 views/SimulationLabPage.tsx:133，components/RemediationStressPanel.tsx:175–189 使用传入场景。图 05 展示需求激增，不能当作停航实拍。
- 冻结 docs/audit/v32_online_allocation_study.json:6333、6405、6477、6549、6621 的五个同目标会计恢复率为 77.21、76.53、74.33、75.78、75.26%，范围 **74.33%–77.21%**。components/PolicyComparison.tsx:92–93、159–162、258–263 保留两位小数，跨目标风险参考另列。05b 首屏未展示该表。
- components/CopilotStructuredCard.tsx:101、114、173、185、237、285、307、324 保留审批及徽章、问题、订单、SOP、行动、条件、风险七要素，140、343 另有拒答和原文。审批可见性另列 P1。
- frontend/index.html:2–23、theme.tsx:16–42、57–101、index.css:153–247 首次无存储时亮色，显式 dark 和 system 分开，监听系统与跨页存储变化。没有暗色实拍，不能签署零残留。
- i18n.tsx:4–10、466 起、1227–1237 及 components/onlineDecisionI18n.ts:440 起、copilotStructuredI18n.ts:135–180 有繁中分支。用实际转换函数抽查雷达、LCL、仿真两参数文案及繁中快捷提问，未确认简体泄漏。上一版 06 为英文混合语料，不能据此认定 zh-TW 失败。切换已有会话后，既有 SOP 原文和动态返回值仍需独立验收，特别是 CopilotStructuredCard.tsx:121、271、293–299。
- 相对 fc6d29e，审查时 18 个已追踪变动均在 frontend/index.html 或 frontend/src。后端、冻结 JSON、依赖清单及锁文件零差异，git diff --check 通过。另见未跟踪的八张图及指向 v33-integrated 的 node_modules、data/{raw,processed,db}、artifacts/chroma_db 符号链接，提交时应排除这些链接。最终构建及隔离 E2E 由实施方核验。
