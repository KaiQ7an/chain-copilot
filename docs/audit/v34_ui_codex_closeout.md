# Control Tower 浅色 UI 复验记录

2026-12-30 · 基线 `fc6d29e` · 对应 [独立盲审](v34_ui_codex_blind_review.md)。以下代码路径相对 `frontend/src/`。复验使用生产静态包、Orca 内置浏览器和本地离线模型。未发布。

## 逐项修复

| 项目 | 落点 | 复验依据 |
| --- | --- | --- |
| 1. 预算和数据口径 | `views/ExecutiveOverviewPage.tsx:61–70,178,291,404,432–454`，`App.tsx:201,406`，`views/RiskIntelligencePage.tsx:195–212` | 全局 /api/metrics 与当前上传队列分开。174 单 × 假设 $12 = $2,088，预算上限 $250，估算超额 $1,838。删除虚构进度，缺值用破折号。上传乱序 CSV 后，原第 40 条 ORD-76801 排至首页第一，点击进入风险页后展开同一订单。 |
| 2. 审批可见性 | `views/CopilotPage.tsx:86–98,112,270–295`，`components/CopilotStructuredCard.tsx:101–106,299` | 以最新卡片顶部定位，等待期间上翻可停止跟随。审批条可聚焦并吸顶。1440×900 下，$60 主管审批长答卡片高 1,058px，消息区高 438px，审批条纵坐标 323–393px。向下滚动 350px 后仍在 290–360px。另测危险品合规拒答、超范围拒答。清理动作列表中的 Markdown 强调符，保留原文折叠区。 |
| 3. 字阶和间距 | `index.css:249–262,334–401,454–469`，`components/ui.tsx:115–131,183–198` | 根字号 16px，正文 14px，标题与 KPI 20px，辅助文字 12px，主网格间距 8/16/24px。KPI 预留进度槽。LCL 视图控件独占一行。普通状态点见 `components/Review.tsx:37`、`components/RemediationStressPanel.tsx:547`。 |
| 4. 对比度 | `index.css:55–58,88`，`components/chartTheme.ts:10`，`views/RiskIntelligencePage.tsx:640–646`，`components/LclConsolidationStudio.tsx:533–585` | 浏览器读取实际 CSS 变量，按 sRGB 线性相对亮度计算。#4B5563 在 #F9FAFB 上为 7.23:1，在原失败的 #F3F4F6 上为 6.87:1。输入边框和轴线独立于卡片分隔线。 |
| 5. 策略全名 | `components/OnlineDecisionLab.tsx:296–366,748–776` | 采用原生选择器和可换行显示值，保留键盘、关联标签和 test ID。选择每种语言字符数最长的选项，逐项比较原生选中值和可见文字，并测量宽度。 |
| 6. 五语 | `i18n.tsx:588,1244,1278–1283`，`workbenchCopy.ts:1–484`，`components/CarrierSlotRadarPanel.tsx:1155,1430`，`components/LclConsolidationStudio.tsx:904–947,1417,2131`，`components/PolicyComparison.tsx:153,324–339` | en、zh-CN、zh-TW、ja、es 逐一切换检查 8 个视图。检查新增标签、预算、表头、场景、审批、LCL 控件和在线策略。繁中应用根节点文本按转换表扫描，并以系统简繁转换交叉检查，人工确认“干預”“核算”为正确字形。 |

## 验收范围

- 生产构建使用 127.0.0.1 的 38462 端口代理到 38461。Light、Dark、System 都可切换，本机 System 解析为 Dark。页面横向溢出按文档滚动宽度减视口宽度计算，表格和导航保留内部滚动。
- `npx tsc --noEmit` 无错误，`node --test` 4/4 通过，`npm run build` 无分块警告。入口 JS 113.68 kB，gzip 45.04 kB。最大包 vendor-recharts 315.88 kB，gzip 75.84 kB。`git diff --check` 通过。与基线比对，固定和模板测试标记集合未变化。
- 六个主页面加 LCL、在线决策页。五语的新增界面文案未见英文回退。数据集原始地名、运输档名、求解器状态码、审计引文及 SOP 原文保留来源语言。未穷举所有可能的后台返回文本，也未调用外部大模型。
- 成功响应覆盖 19 个接口路径，包括健康、指标、订单、单笔订单检查、上传及自定义订单检查、模板、批量优化、问答、货代流程、案例、雷达、LCL 预设/排箱/比价、压力及补救摘要、在线研究和回放。准备乱序 CSV 时另一次命令行请求将 limit 设为 500，超出接口上限 200，收到预期的参数校验 422，改为分页后成功。浏览器业务操作与该探测分开统计。

- 最终生产包共 64 次视图测量，均为 0px 横向溢出。1440×900 下五语各检查 8 个视图，1366×768、390×844、320×768 下各检查英文 8 个视图。四种尺寸均操作 LCL Floor 和 Apply Changes。策略另加 1024×768，五语 × 五种尺寸 × 两个选择器共 50 次可见值核对，均完整。浏览器控制台 0 error、0 warning。
- 320×768 长答的审批条纵坐标为 278–468px，吸顶页头底部为 134px。聚焦审批条后读得角色 alert。首页三主题抽测字号集合均为 20/14/12px。以下 8 张英文亮色实拍均为 1440×900，已逐张目检。

## 实拍

[总览](v34-light-01-overview.png) · [放舱雷达](v34-light-02-operations-radar.png) · [LCL 蓝图](v34-light-02b-operations-lcl.png) · [风险](v34-light-03-risk.png) · [优化器](v34-light-04-optimizer.png) · [仿真](v34-light-05-simulation.png) · [在线决策](v34-light-05b-online-decision-lab.png) · [长答审批](v34-light-06-copilot.png)
