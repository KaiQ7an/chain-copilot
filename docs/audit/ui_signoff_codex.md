# V3.0 Round 7 · 2026-12-29 最终签收

**APPROVED，已切换本机站点。** [打开六页版](http://127.0.0.1:5173/) · [API 健康检查](http://127.0.0.1:8000/api/health)。本节取代下方历史轮次裁决。V3.0 为界面版本名，前端包和 API 保持 2.4.0。以实际加载的 index-BE-mDoFP.js 与 index-CjaCLRq6.css 识别本轮版本。旧站入口为 index-FvVa3A8m.js。

## 复验结果

- 核对 docs/audit/v3-lcl-responsive/README.md 后独立使用 Chrome 无头浏览器，在隔离 15173/18030 和正式 5173/8000 各跑一次英文 320×768 冷启动及 1440×900 → 320×768。真实点击、真实本机接口，外部字体请求隔离，使用系统字体。此前已通过的 A、B 及其他未变页面沿用下方证据。未重跑开发者全部 30 组合与 201 次尺寸扫描。
- 两种窄屏路径的 Floor 均在 x=136–208，Apply Changes 在 x=33–287。普通点击成功，无强制触发。Floor 的 aria-pressed 变为 true，SVG 从 59 箱筛到 10 箱，与计划中 z < 5 的数量相同。重算与比价均返回 200，两个请求体各与初次加载一致，重算仍为 59 件，按钮恢复可用。
- 320px 主内容可见宽及滚动宽均 320，图内为 254 / 722，主内容无其他横向滚动区。正式站聚焦蓝图后右方向键使 scrollLeft 从 233 到 273。箱号 SYN-MCH-04#001、CoG 和三维标注按字号乘 SVG 屏幕变换系数实测 12.80px。1440px 下为 13.96px，分栏 829.44 / 322.56px，约 72:28，画布 787 / 787px。
- 核对本轮修改时间集中在 index.css、ui.tsx、LclConsolidationStudio.tsx、ShipmentOperationsPage.tsx。与 V2.7 总装对照，后端业务源码、两份锁文件、原有 23 份审计 JSON 无差异。隔离复制构建，复用已有依赖，npm run build 成功，零体积警告，最大 JS 分块 305.05 kB。dist 与送审区逐文件一致。正式首页与入口 JS 和签收产物逐字节一致。
- 两次浏览器验收均遍历总览、运营、风险、优化、仿真、Copilot，三个案例分别到达雷达、Demand Surge、Sailing Cancellation。健康、订单、指标、工作流、案例、雷达、排箱预设、计划、比价、补救、隔离审计、订单解释、批量求解共 13 类真实接口均 200。未见控制台错误、警告、未捕获异常和请求失败。Copilot 只检查页面和订单上下文，未向外部模型发送提问。
- 新旧服务对比 health、kpis、model_metrics、隔离 matrix、selected 一致。正式站复核真实数据 174/500、敞口 $28,397.04，模型损失 $971.10 → $945.99，30 单 OPTIMAL。离线样本截图口径见历史记录。

## 本机服务与恢复

- 切换前通过监听 PID、命令行和工作目录确认 56382、56380 属于 v26-integrated。旧 API 的 /api/v1/lcl/presets 和 /api/v1/freight/workflow 均 404，因此前后端一起切换。使用已验收快照、原虚拟环境和原模型、数据库、检索与环境配置引用。没有覆盖产品源码、安装依赖或对外发布。
- 运行目录为 `~/Library/Application Support/ChainCopilot/v30-20261229-004437`。old 保存旧前端 dist、代理脚本、旧 PID 与基线响应。paths、start 记录运行配置与旧源码引用，凭据继续读取原有本机配置。build.log 和 live-test.log 留存验证记录。
- launchd 当前用户会话任务 local.chaincopilot.v30.004437.fe 与 local.chaincopilot.v30.004437.api，实测 PID 84101 与 84087，PPID 均为 1，独立于 worker。仅绑定 127.0.0.1。隔离实例已停。未配置注销或重启后自动启动。
- 如需恢复旧版，在同一登录会话执行下列命令。脚本针对上述两个任务恢复旧前端备份及 v26-integrated 后端，依赖原工作区和虚拟环境仍在。本轮未实际执行回退。

```sh
python3 "$HOME/Library/Application Support/ChainCopilot/v30-20261229-004437/switch.py" restore
```

---

# V3.0 Round 6 · 隔离复验，2026-12-29

**REVISE，保留旧站。** 本结论仅针对已测快照 index-DfU6ltDj.js。A、B 通过，C 字号通过，但 320px 下部分 LCL 控件被根节点裁掉。分层按钮实测无法点击，属于功能阻断。没有切换 5173 或 8000。以下各轮旧裁决仅作历史记录。

## C · 复现和返修

1. 用 Chrome、英文、100% 缩放，320×768 直接进入 Shipment Operations → LCL 3D Consolidation Studio，保留默认 20GP、Safety & CoG，等候 plan 和 compare-fcl 返回 200。另一路从 1440×900 选 SYN-MCH-04#001 后缩至 320×900，结果相同。
2. 滚至 Container Stowage Blueprint。视图条的 Split View 被切断，All、Floor、Upper 位于视口外。实测三者横坐标分别约 409–440、444–489、493–545px。调用 getByRole('button', {name:'Floor', exact:true}).click()，浏览器反复尝试滚入视口后仍报 element is outside of the viewport。根节点 scrollWidth 和 clientWidth 都是 320，单看这两个值会漏报。
3. 下滚至 Editable Cargo Manifest。Apply Changes 位于 x≈187–335，右端越界约 15px，按钮边缘裁切。其左侧仍可见，未证明整个按钮无法点击。两处均与 SVG 自身的横向滚动无关。
4. 实测快照的 components/ui.tsx:121 将 Panel 右槽设为 shrink-0，components/LclConsolidationStudio.tsx:1354–1390 内部页签和分层组无法在可用的 254px 内换行，1957–1969 的两个操作按钮也不换行。index.css:41 的 overflow-x:clip 隐藏越界。建议窄屏右槽 min-width:0、max-width:100%、width:100%，页签独立一行可横滚，分层另起一行，货单按钮允许换行或竖排。不要通过缩小图中文字解决。返验 320、390 和桌面，逐个实际点击视图、层级与货单操作，检查控件边界。
5. 通过 getComputedStyle 字号乘 SVG getScreenCTM 缩放量测得，箱号、CoG 和长宽高在 1440 下均 13.96px，320 下均 12.80px，五项边界都在 SVG 内。桌面画布可见宽与内容宽均 787px，窄屏为 254 / 722px，图内需平移，符合保留二维图局部滚动的约定。

## A、B 与交付证据

- **A 通过**。从快照 api.ts 内存转译实际过滤函数，覆盖 /Volumes、/data、带空格 Unix、Windows 盘符及 UNC，三种语言、五个状态码、纯文本与两类 JSON 共 225 组。直接错误、ApiClientError、未知 Error 均未回显路径。另向隔离页面注入含 /Volumes 和 /data 的模拟审计 500，页面只显示 HTTP 500、服务暂不可用和未回退说明。
- **B 通过所查范围**。在 zh-TW 实测最佳化器、核验表、雷达和 CVaR。上轮问题位置已显示“人工審批邊界 · 嚴禁自動訂艙”“規模、預算與違約係數”“承運人 / 航線環”“審計來源”，未复现原有简体混排。
- **截图**。复看四张 v3-preview 与七张 v3-final。新 02b 的箱号引线、CoG 及尺寸独立清楚，04 四策略表与滑轨清楚，05 停航负面发现和六行矩阵同屏。01 案例前置，02 雷达五行同屏，03 来源与 SHAP 清楚，06 拒答证据可读。缺 Risk、Optimizer、Copilot 独立改前整页图，沿用之前源码基线。桌面图不能替代移动端实测。
- **构建**。隔离临时目录复用现有 node_modules，npm run build 成功，Vite 6.4.6，2,223 模块，最大 vendor-recharts 305.05 kB，零体积警告。产物逐文件与送审 dist 一致。包与 API 标注仍为 2.4.0，V3.0 是本轮界面代号。
- **业务与路径**。本地隔离 15173/18030 使用送审前后端副本及项目现有数据副本，外部字体请求隔离。六页均打开，案例 01 进入放舱雷达、02 定位需求激增、03 定位停航。健康、订单与解释、工作流、雷达、排箱及经济比较、批量求解、补救和隔离审计请求均 200，未见正常路径控制台错误。未发送 Copilot 外部提问。与旧 API 比对 kpis、model_metrics、隔离 matrix、selected 全字段相等。真实数据为 174/500、敞口 $28,397.04，默认批次 $971.10 → $945.99，不能与离线样本截图的 106/500 混用。总装与送审 src 业务源码及审计 JSON 未发现差异。
- **服务状态**。已确认原两进程均属于 v26-integrated，原 5173 首页与 8000 健康检查最后均为 HTTP 200。旧 API 缺少 /api/v1/lcl 和 /api/v1/freight，后续切换需匹配版后端。仅停止本轮临时验证服务。未替换旧站、未改产品或提交，尚待窄屏返修复验。

---

# V3.0 Round 5 · Codex 返修复审

**最终裁决 REVISE，六页均分 8.95/10。** 上轮两个 P0 均已修复。七张英文桌面图可以清楚展示主流程，未看到上轮的截断、整页横向溢出或个人绝对路径。仍有三处可复现的验收缺口，分别是异常消息路径、繁体界面混排和图内字号。请保留当前布局，仅修以下余项后签收。下方 Round 4 为历史记录。

## 复审范围与实拍评分

只读检查 v30-ui-polish。重新目检 23:22 的七张 v3-final-*.png。另以本机现有 Chrome 和 Playwright 在独立无头页面读取 23:24 的 dist 文件，通过内存路由加载，未替换 5173 服务。仅向本机 API 发出 GET，外部字体请求与真实 POST 均阻断。模拟离线来源和 CSV 成功响应只用于检查界面分支，不代表后端上传或推理测试。截图与现构建时间不同，分开列证。

| 页面及截图编号 | Round 4 → 本轮 | 目检 |
|---|---:|---|
| Executive Overview · 01 | 8.5 → 9.2 | 离线提示紧凑，Eval 与当前检索明确区分。三案例、审批及主按钮完整入屏，按钮底端约 y=622。 |
| Shipment Operations · 02、02b | 8.4 → 8.9 | 雷达表头 y≈335，五行和首条告警可见。LCL 箱号完整、四色分离、重心与超限清楚，尺寸线不穿字。选箱与 CoG 图内字仍小。 |
| Risk Intelligence · 03 | 7.5 → 9.1 | 来源条、KPI、侧栏均为离线样本，搜索框和两个 SHAP 时间标签完整。表区下缘是内部滚动区。 |
| Decision Optimizer · 04 | 8.6 → 8.8 | 滑轨亮度明显改善，四策略表及差额清晰。繁体模式另测发现混排。 |
| Simulation Lab · 05 | 9.1 → 8.8 | 来源标签、负面发现和停航六行对照完整。正常截图无私有路径，失败分支仍有风险。 |
| AI Copilot · 06 | 8.2 → 8.9 | 订单、越界问题、拒答依据及输入区可同读。第 45 单另测通过，图内 offline_deterministic 可后续换为自然名称。 |

## 八项核验

1. **通过**。RiskIntelligencePage:139–151 根据来源和上传状态区分真实、离线、未知及 CSV。ExecutiveOverviewPage:39–48 区分评测与运行模式。
2. **通过**。从 60 单列表搜索第 45 单 ORD-76749，进入 Copilot 后实取选择器值为 ORD-76749。CopilotPage:69–81,118,169–186 用同一 activeOrder 补入首 40 之外的订单并构造请求，未实际发送提问。另用模拟 CSV-TEST 进入上传态再重置，标题恢复原首单 ORD-76826。App:138–148,399–403 和 Risk:309–311 同步清理缓存、展开项与选中 ID。
3. **布局通过**。LclConsolidationStudio:1036–1047 以排序去重的 SKU 分配色盘，当前四类不撞色。index.css:383–397 按容器 ≥960px 切换 72/28，检查器下限 260px。02b 为滚动中段，顶部前一区的局部显示不算控件裁切。
4. **通过所查范围**。实测运营页 ArrowRight 选中 LCL，仿真页 End 聚焦验证标签。ui.tsx:204–237 提供左右、Home、End、单焦点和 aria-controls，运营、仿真与 LCL 均引用存在的共享面板。LCL 内部三视图复用同一组件，因阻断计划 POST，内部按键仅静态核验。App:134–135 恢复切页滚动与标题焦点。
5. **滑轨通过，字号未全过**。index.css:265,301,319 两端均用 #68869D，对 #111927 按 sRGB 计算约 4.60:1。原小号 HTML 微标已提升。图形例外见 C。未做全状态 WCAG 认证。
6. **通过**。1366×768 模拟离线来源下实测 Open Slot Radar 按钮 y=591、高 36.375，底端约 627，距折线约 141px。03 图可见 Search orders…、Order Weekday、Order Month。02 图表头也达到约 340px 目标。
7. **部分通过**。场景摘要、来源、订单选择等已分简繁。切换 zh-TW 仍能复现段落混排，见 B。
8. **部分通过**。直接调用现有 sanitizeAuditPath 测试 Unix 和 Windows 输入，已知目录只返回 docs/audit/fixture.json 或 artifacts/ok.json，未知目录返回 null。异常文本走另一函数，见 A。

## 签收前仅需收尾的三项

**A · 错误路径脱敏。** 在内存转译并调用 RemediationStressPanel.tsx:142–165 的实际 sanitizeApiError，合成 HTTP 500 的 JSON detail 为 Missing /Volumes/Private/demo.json，结果仍为 HTTP 500: Missing /Volumes/Private/demo.json。/data/private/demo.json 同样原样显示。七图没有发生实际泄露。请用 HTTP 状态码与已知业务错误码映射本地化短句，未知错误显示通用原因，不直接输出短正文。第 263、301 行 catch 也需处理未知 Error.message。api.ts:16–17 仍拼接原始响应，App.tsx:353 直接呈现；同步保护共用错误出口，保留可信的业务校验信息。复验已知及非常规绝对目录、含空格路径、Windows、非 JSON 响应。

**B · 简繁混排。** 实测 zh-TW 的“智慧決策最佳化”标题下紧跟“人工审批边界 · 严禁自动订舱”“1. 批次范围与情景预设”。DecisionOptimizerPage.tsx:51,236–302,388–488 仍以 startsWith("zh") 共用简体。相同分支可见于 CarrierSlotRadarPanel:2377–2398 的表头及 RemediationStressPanel:352–380 的审计控件。请沿用已存在的 tx 或 i18n 字典分开繁体用户文案，保留原始证据。复验两种中文切换后的同屏标题、控件、列名和警示。

**C · 图内 12px 下限。** LclConsolidationStudio.tsx:541,608 的选箱号和 CoG 分别为 10、10.5 个 SVG 单位。02b 中约 786px 宽画布对应 900 宽 viewBox，实际约 8.7、9.2px，连 13 单位尺寸标注也仅约 11.4px。用固定 CSS 像素的叠加标签或按实际缩放反算字号，窄屏可移至图例。同步检查 729–816 的 2D 注记、RemediationStressPanel:721、StochasticPanel:276/334/695、ValidationPanel:459、DecisionOptimizerPage:622/637 的 11px 标签与 index.css:435 的 0.8em 行内代码。此项是设计规范差距，不能由字号单独推定 WCAG 不合格。

---

# V3.0 Round 4 · Codex 终审

**裁决 REVISE。** 保留当前视觉方案，局部返修后再签收。最影响招生评审信任的是同一份离线样本在风险页被称作 DataCo 留出集。另有订单上下文错位风险、实拍文字截断和控件对比不足。无需再重做六页。

只读检查对象为 `v30-ui-polish`。逐张目检全部七张 1440×900 英文图，四张 v3-preview 与 Round 1 已审原件逐字节相同。以下文件名相对该区 docs/audit，源码相对 frontend/src。对照分为搭档 Round 1 基线与本轮视觉、信息可信度和交互完成度综合判断。Risk、Optimizer、Copilot 改前仅有源码依据。未重新构建、运行浏览器或改动对方文件。

## 七张实拍与六页评分

| 页面与终稿（前缀 v3-final-，后缀 .png） | 改前 → 现稿 | 对照与观察 |
|---|---:|---|
| Executive Overview · 01-overview | 6.2 → 8.5 | 相比 preview-overview 的五卡和十步占满首屏，三案例现位于 y≈530–622，推荐、主管与主入口都在 900px 内。离线提示真实可见。主按钮 y≈755–792，768 高度同布局会跨折线，需压缩。 |
| Shipment Operations · 02-operations-radar、02b-operations-lcl | 7.3 → 8.4 | 雷达表头由 preview-slot-radar 的 y≈526 前移到 397，五行与两列告警已可同看，仍晚于约 340 的目标。相较 preview-lcl-studio，蓝图、重心准星和右栏检查器明显更专业。选箱文字截断、货色冲突和尺寸线穿字仍可见。LCL 为中段滚动图，顶部裁到前一区不算页面损坏。 |
| Risk Intelligence · 03-risk | 6.4 → 7.5 | 校准值与 raw 分层、双栏 SHAP、因果限制清楚。来源自相矛盾，搜索提示截在逗号，两个时间字段仍为原始键。 |
| Decision Optimizer · 04-optimizer | 5.8 → 8.6 | 三栏参数、人工签核、四策略核对和差额一屏贯通。未填充滑轨过暗。离线样本下无日期与 Dispatch 符合现有条件分支，该图不能验收回放。 |
| Simulation Lab · 05-simulation | 5.3 → 9.1 | preview-simulation-cvar 底部刚露出矩阵标题，现图 y≈510–765 可完整看六行。停航、验证 α=0、负结论和日均成本 $20,901.41 对 $20,834.57 一致，消除了未履约绿色与策略底色暗示。来源仍露出机器枚举。 |
| AI Copilot · 06-copilot | 6.7 → 8.2 | 订单摘要、离线状态、引用先于轨迹，输入区清晰。截图停在长答复末尾，顶部是内部滚动边界。跨页订单范围与重置需修，建议补一张含提问的完整短答。 |
| **六页均分** | **6.3 → 8.4** | 两张运营图共计一页。终稿使用离线 fixture，改前与改后 KPI 绝对值不能用于推断模型回退或提升。 |

## 必修项与复验条件

### P0 · 数据来源与订单可信度

1. **Risk 来源错误，实拍可证。** 03-risk 左下 Dataset 为 Fixture，右上 KPI 却写 held-out DataCo，工具栏写 DataCo Held-Out。01-overview 确认当前为 11,999 单离线样本。改 `views/RiskIntelligencePage.tsx:207–231,265`，沿用 Overview 的 data_prep_report.data_source，区分上传 CSV、真实 DataCo、离线样本和未知，KPI、来源条及还原按钮一致。只改展示，不改数据。01-overview 的 Online 与侧栏 Local ONNX 读起来也冲突，`views/ExecutiveOverviewPage.tsx:39,129–139` 明示“评测时嵌入模式”与侧栏“当前检索”，缺失评测值显示破折号，别用 0.00 填补。
2. **Copilot 可能显示与发送不同的订单。** `App.tsx:107–118,354–370,393–401` 拉 60 单，`views/CopilotPage.tsx:72,105,158–166` 查找及请求用选中 ID，选择框却仅列前 40。Risk 先过滤再取 30 行，搜索可选中原序第 41–60 单。CSV 还原也未清掉自定义选中 ID。让选择框始终包含当前有效订单，重置时同步恢复默认有效 ID、清除旧展开行，无有效单时明确无选择。检查从第 41 单进入、上传后还原两条路径，选择框、市场、金额、风险与既有请求 ID 必须一致。

### P1 · 实拍裁切、图形与可访问性

3. **LCL**。`components/LclConsolidationStudio.tsx:1489–1529` 的选框在 1440px 已显示成“SYN-MCH-04#001 · Ste”。选项仅留箱号，步骤在下方已经显示，窄屏把清除按钮另排。第 1033–1036 行将数组序号加入 SKU 哈希，实拍 04 与 01 同色；按稳定 SKU 排序分配可用色，冲突时顺延，超过色数保留编号和纹理。第 605–628 行长度斜线经过 Front → Door，将字移到线外或加实色底。SVG 字号须按缩放后尺寸验收。第 1270–1295 行 Review 重复两次，保留一次并直接标明 ΔX 25.4% 超过 ±22%（取现有值与阈值）。第 1305 行按视口 960px 分栏，改按内容宽 960px，避免 1024px 侧栏出现后画布骤窄。
4. **键盘与焦点**。`LclConsolidationStudio.tsx:1321–1397` 自建 tab 只有 onClick，缺方向键、roving tabIndex 和 aria-controls。复用 ui.tsx 的键盘处理。ShipmentOperationsPage:48–66、SimulationLabPage:60–92 为每项指定不同 panelId，却只挂载当前 panel，改为常驻轻量 panel 外壳或共用一个存在的面板 ID，内容仍懒加载。App.tsx:122–138 切页只改状态，补跨页回到主标题并聚焦，验证滚动至案例后跳停航仍能看到新标题，页内切场景保持原焦点。
5. **对比度与小字**。按 sRGB 计算，raised 上 ink、secondary、muted 分别 14.14、8.51、6.49 比 1，control-line 4.17 比 1，主按钮深字 9.20 比 1，基础色通过。例外为 `index.css:265,296–319` 将未填充滑轨设为 divider，#293B4D 对 #111927 仅 **1.53:1**，不足以辨明剩余行程。改用 control-line（4.60:1）或增加达标轮廓，保留滑块与读数，WebKit、Firefox 都测。App:245–286、Risk:422、StochasticPanel:302/402、Review:173、Dispatch:231/260 等 10–11px 微标升至 12px。小字号属于规范偏差，不能据此单独断言 WCAG 失败。未做全状态 AA 认证。
6. **搜索与首屏**。`views/RiskIntelligencePage.tsx:66–77,280–284` 配合 i18n.tsx:212，改短提示“Search orders…”或“搜索订单…”，完整可搜字段放关联说明，映射 order_dayofweek、order_month 并保留原字段可查。首页在包含离线提示时合并来源条与重复场景说明，压缩纵向空白约 55–70px，保留披露。雷达把重复题头和说明压为单行工具区，保留合成与只读边界。1366×768 实拍验证三个入口、推荐、审批和主按钮完整可见，不靠缩小字体或裁字。

### P1 · 双语与隐私边界

7. **双语未完**。`CarrierSlotRadarPanel.tsx:1539,1587,1622–1635,1771–1817` 的触发、风险与理由仍直接呈现英文载荷，01 图还显示字面反引号。给已知案例配本地化摘要，原始证据可展开。LCL:1500–1555 的 Step、Rot、Fragile，Risk:231/321，App:142–165 的运行状态及跳转文本也需要本地化。zh-CN 与 zh-TW 不应共同硬编码简体。RemediationStressPanel:359 附近的 frozen_docs_audit、P1 参数键改可读来源，原键放明细。保留真实状态码和引文。
8. **路径防护有缺口，未见实际泄露。** 七图与所查前端未出现个人绝对路径。相对 docs/audit 可保留。`RemediationStressPanel.tsx:179–188,255–256,371` 的 replace 仅匹配指定 Unix 路径，不匹配时原串直出，错误又透传响应正文。统一规范分隔符，仅允许已知相对目录和安全文件名，否则只显示来源类别；异常显示简明原因和状态码。用非标准目录、Windows 路径及含路径的失败响应复验，无需改 API。

## 工程核对与回传

- **通过静态核对**。index.css 四阶实色、单青蓝 CTA、cc-num 等宽数字、减弱动画，ui.tsx 通用控件，chartTheme.ts 无运行时导入。App.tsx 为 216px 常驻侧栏。首页删除五卡，保留业务与研究 3:3:2:2、三案例与十步。LCL 72:28、260px 检查器、键盘箱号选择、重心靶已落地。无 V2.2 或“硬核工程版”回退。
- **停航路径成立**。CarrierSlotRadarPanel:1173–1188 → App:134–135 → SimulationLabPage:116–117 → RemediationStressPanel:144–161、228–233。02 与 03 分别传 demand_surge、sailing_cancellation，独立 37 天 simShock 未绑定矩阵。05 实拍验证终态，未亲自点击。
- **18 固定＋3 动态标记保留**。ops-tab-radar/lcl、sim-tab-cvar/saa/validation、remediation-cvar、audit-provenance、run-cvar-sim、cvar-sim-result、stochastic、pareto-tooltip、run-stochastic、stochastic-result、validation、validation-provenance、review、dispatch、waves，以及 nav-*、day-*、plan-*。已追到 Panel 和 SegmentedTabs 的实际透传。Review 仍有 summary、details b，Dispatch 首按钮和 waves 内 SLA 保留。存在不等于离线态全部可见。
- **构建旁证**。package.json 及锁文件与总装相同，现有 dist/assets 最大 JS 为 vendor-recharts 305,048 字节，低于 500 kB。未查到本轮构建日志，不能由产物推断零警告。未跑 E2E。旧 demo-check 需先进入 optimizer，实际日期回放和 Dispatch 需相应数据态。
- **再审最小证据**。回传修后七图、中英文关键首屏、1366×768 离线首页、390px 与 320px 回流检查、选箱与键盘切换、风险来源与跨页订单、02 → 03 及独立探索、不可行与回放、引用及拒答。附本次生产构建和交互核验记录。未提供的状态记为待验，不当成实拍已失败。
