# ChainCopilot V3.0.0 | 硕士面试追问与答辩 · Interview field guide

先说加粗结论，再给证据和失效条件。Lead with the claim, give the comparison, then state what could invalidate it. Dollar amounts are simulated USD. Daily deltas use the named policy minus its comparator. 费用为模拟美元，差额按所述策略减对照计算。

**Evidence key · 证据索引** — [V3 · V3.0.0 研究报告](../Technical-Report-V3.md) · [P · Prediction and identification](../Technical-Report.md#prediction-and-identification) · [I · 隔离](../audit/cvar_isolation_95a77d0.md) · [A · 消融](../audit/policy_ablation_95a77d0.md) · [W · 权重](../audit/cvar_weight_diagnostic_95a77d0.md) · [S · 敏感性](../audit/sensitivity_95a77d0.md) · [T · 尾部先验](../audit/tail_cvar_05782e8.md) · [F · 预测与到达](../audit/forecast_ablation_05782e8.md) · [E · V2.8/V3.0 工程集成](../audit/v27_v28_fullstack_integration.md) · [R · 审批源码](../../src/reasoning/remediation.py)

## Applied AI · 模型与识别

### 01 · Why XGBoost over a Transformer or RL? 为什么不用 Transformer 或强化学习？

**I needed calibrated tabular risk and explicit feasibility checks.** P reports calibrated AUC 0.7729. A uses CP-SAT for shared constraints. A sequence model needs reliable event histories and RL needs credible action feedback. I ran no head-to-head test against either.

**目标是估准表格数据风险并显式检查可行性。** P 的校准后 AUC 为 0.7729，A 用 CP-SAT 处理共享约束。事件序列与动作反馈不足，未实测两者优劣。

### 02 · Did calibration make ranking worse? 校准是否损害排序？

**I accepted a small observed ranking change for better probability agreement.** On P’s 9,863 test orders, validation-fitted isotonic calibration moved AUC from 0.7732 to 0.7729, Brier from 0.1830 to 0.1827 and ten-bin ECE from 0.0228 to 0.0161. Bin choice matters and I have no significance claim.

**排序略降，概率一致性改善。** P 的 9,863 单上，保序校准使 AUC 从 0.7732 降至 0.7729，Brier 从 0.1830 降至 0.1827，十箱 ECE 从 0.0228 降至 0.0161。分箱会影响结果，未证明统计显著。

### 03 · Why two test sizes? 为什么测试集有两个版本？

**The prediction and booking experiments answer different questions.** P tests the late flag on 9,863 orders. I removes boundary dates and uses 45,467 / 9,817 / 9,766 orders, with a seven-day training label gap. Its decision inputs use training frequencies. Neither split verifies actual label posting times.

**预测与预订实验分开。** P 用 9,863 单评估迟到标签。隔离审计 I 去掉边界日，按 45,467 / 9,817 / 9,766 单划分，训练标签留七天成熟期，调度使用训练频率。真实标签入库时点未知。

### 04 · Can you trust the label? 迟到标签可信吗？

**It measures a recorded flag with known omissions.** In P, 1,650 of 2,855 cancellations exceeded scheduled days but carried a zero flag. I would track cancellations separately and request receipt timestamps before claiming delivery reliability.

**标签存在漏记。** P 中 2,855 笔取消订单有 1,650 笔超过承诺天数却标零。应单列取消并补收货时间，现有数据无法证明实际签收表现。

### 05 · Does Actionable SHAP tell me to expedite? SHAP 能直接建议加急吗？

**It identifies a feature worth reviewing.** P attributes raw model scores. Changing mode also changes the promise, so a lower score may reflect a different deadline. I would compare outcomes against the original promise before making an intervention claim.

**它只提示复核方向。** P 说明 SHAP 分解原始分数，运输方式与承诺时限联动。分数下降可能来自期限改变，必须固定原承诺才能进一步研究干预效果。

### 06 · Doesn’t AIPW solve selection bias? 双重稳健还不够吗？

**Unmeasured urgency can bias both models.** P gives Same Day minus First contrasts of −42.68 percentage points with normalized IPW and −48.00 with AIPW. Maximum residual absolute standardized difference was 0.224. Double robustness still requires identification assumptions including overlap and conditional exchangeability.

**未观测紧急程度仍可造成偏差。** P 中当日达减 First 的归一化 IPW 与 AIPW 分别为 −42.68 和 −48.00 个百分点，加权后最大绝对标准化差异仍为 0.224。双重稳健仍需重叠性和条件可交换性。

## Data science · 复现与审计

### 07 · Where exactly did test information enter? 样本复用发生在哪里？

**I traced booking inputs back to the evaluation panel.** I maps legacy `cvar_stress.py` lines 279–410 at `95a77d0` to test-derived heavy days, costs and penalties. Lines 839–840 and 889–903 reuse the panel for evaluation. Different shocks still share the underlying orders.

**沿预订输入反查到了测试面板。** I 记录旧版 279–410 行用测试重货日、成本和罚金生成场景，839–840 与 889–903 行再用同批订单评估。更换冲击不能切断复用。

### 08 · How did you prove the fix? 如何验证隔离？

**I tested whether locking depended on access to test data.** In I and A, training supplies 64 scenarios. Nominal validation ranks by daily CVaR95, then mean cost, then smaller weight. Removing test input left locking unchanged. Repeated historical analysis still limits external validity.

**用破坏性回归验证锁定过程。** I、A 只用训练集构造 64 个场景，验证集依次按常态尾部成本、均值和较小权重选择。移除测试输入不改变结果。反复研究过的历史样本仍不能替代外部验证。

### 09 · Why seven policies? 七组消融各隔离什么？

**Each step tests a different decision capability.** A compares no recovery, fixed rules, greedy allocation, CP-SAT alone, mean booking, stochastic booking and validation-selected risk weighting. D → E adds both booking access and a forecast. B and C differ from the older heuristic.

**逐层检验决策能力。** A–G 依次为不补救、固定规则、贪心、纯 CP-SAT、均值预订、随机预订和验证选权。D→E 同时加入预订权和预测，B/C 也不能替代旧启发式。

### 10 · Why are there two surge margins? 激增毛利为何不同？

**I keep each estimate with its own run.** A reports E at −0.2836% and I reports the locked policy at −0.23%. A documents different CP-SAT deterministic time limits and comparator definitions. Both lose money. I cannot attribute the numerical gap to one change.

**每个结果跟随原实验。** A 中 E 为 −0.2836%，I 的锁定策略为 −0.23%。两轮 CP-SAT 确定性时限和对照定义有别，均亏损，差额不能单因归因。

## Operations research · 风险与资源

### 11 · Is alpha the confidence level? α 是置信水平吗？

**Alpha sets the weight on tail loss.** W holds CVaR at 95% and mixes expected recovery loss and worst-5% average loss with weights 1−α and α, plus booking fees. I selected zero by tie-break. Tail estimates depend on scenario support.

**α 调节尾损权重。** W 固定 95% 水平，以 1−α 和 α 加权期望补救损失与最差 5% 平均损失，另加预订费。I 平局选零，尾部结果受场景覆盖限制。

### 12 · Why did all weights choose 24? 三档权重为何同解？

**The upper bound binds even at zero risk weight.** In W, moving from 23 to 24 costs $8/day and cuts expected recovery loss by $63.38 and CVaR95 by $523.97. Weights 0, 0.50 and 0.85 all hit the cap. Different fees or limits could move the optimum.

**风险中性也会订满。** W 中第 24 槽每天花 $8，期望补救损失减少 $63.38，尾损减少 $523.97。权重 0、0.50、0.85 均触顶，费率或上限变化可能打破平台。

### 13 · Was the plateau a solver artifact? 是求解误差吗？

**The original cap binds, but near ties elsewhere exposed tolerance errors.** T found 8 suboptimal defaults in 45 solves. Setting HiGHS relative gap to zero resolved all eight and matched 1e-9. With cap 100 and no cancellation prior, weight 0.50 corrected from 43 to 42. This check covers the tested grid.

**原平台成立，放宽约束后需防误停。** T 的 45 次求解中默认容差出现 8 次次优，零间隙消除全部 8 次，与 1e-9 一致。上限 100、无取消先验时，权重 0.50 从 43 修正到 42。结论限于该网格。

### 14 · Why didn’t cancellation priors beat the heuristic? 为什么加入取消先验仍输？

**A canceled sailing destroys the standby slots while fees remain due.** T found different decisions in 12 of 15 configurations, yet none beat the heuristic on cancellation mean or CVaR95. Existing alternative pools and approval caps limited extra capacity value. A transferable reservation would change this mechanism.

**取消时备用舱作废，费用照付。** T 的 15 组中 12 组出现权重分化，取消场景均值与尾损仍未胜启发式。替代池和审批限制压低增购价值，若可跨船转移则需重测。

### 15 · Why not raise the cap permanently? 为何不永久扩容？

**Surge protection carries a quiet-day cost.** In T at a $1,200 recovery budget, raising the cap from 24 to 100 allowed 42 slots. Surge margin rose from −0.23% to +0.62%, while nominal cost rose $133.81/day. Choosing a contract requires credible disruption frequencies.

**扩容有平峰代价。** T 在 $1,200 补救预算下把上限从 24 放到 100，订 42 槽时激增毛利率从 −0.23% 到 +0.62%，平峰每天增加 $133.81。签约前需估计真实冲击频率。

### 16 · Where does the cost advantage reverse? 成本优势在哪反转？

**The tested budgets bracket a reversal.** In S under surge, locked policy minus matching heuristic moves from −$717.84/day at $1,200 to +$299.01 at $600. Booking fees sit outside this budget. Two grid points cannot locate an exact break-even value.

**网格只能夹出反转区间。** S 的激增场景下，锁定策略相对同条件启发式的日差从预算 $1,200 时的 −$717.84 变为 $600 时的 +$299.01。预订费另计，不能插值宣称精确阈值。

## Business analytics · 价值归因与落地

### 17 · How can you defend 100% attribution? 凭什么说全部来自容量？

**A forecast-free control reproduced E.** F inserted `D+_cap` with 24 slots at $192/day. Nominal E − D was −$686.37/day and E − control was $0.00. Daily costs matched across all five scenarios. This identifies the incremental value in this replay only.

**无预测对照复现了 E。** F 的固定满订规则每天 $192 买 24 槽。常态 E−D 为 −$686.37/日，E 减固定满订为 $0.00，五场景逐日成本一致。100% 只针对本回放的增量。

### 18 · Why did a better forecast cost more? 预测更准为何更贵？

**Average error treats overbooking and shortage symmetrically.** F’s seasonal EWMA reduced daily exception MAE from 6.48 to 5.55 orders and average bookings to about 20.8. Relative to static E it saved $10.52/day normally but added $90.91/day in surges. Modeling residuals reduced the surge penalty to $15.53/day. Shortage prices drive the trade-off.

**绝对误差等权，缺舱与多订却不同价。** F 中 EWMA 把日异常单 MAE 从 6.48 降至 5.55，日均预订降至约 20.8。对比静态 E，常态日省 $10.52，激增日增 $90.91，纳入残差分布后仍增 $15.53。结果依赖缺舱代价。

### 19 · Is five-fold validation independent? 五折是否独立？

**It tests temporal stability within one historical panel.** F used five expanding-window folds across 147 days with a seven-day maturity gap. Mean and selected CVaR policies booked 24 in every fold. Overlapping histories and one data source limit generalization.

**它检验同一面板内的时间稳定性。** F 在 147 天上做五折扩展窗口，标签留七天，均值与选权策略每折都订 24。训练历史重叠且来源单一，无法证明跨企业泛化。

### 20 · Why lose $2,366 a day online? 逐单处理为何退化，下一步怎么做？

**Early decisions depleted the budget before later orders arrived.** In F, nominal sequential E cost $2,365.73/day more than full-day batch and lost 12.30 fulfillment points. Eight-hour waves still added $2,075.81/day. I would test hourly spending limits and a reserve for late arrivals on identical streams, tracking cost, tail loss and priority failures. Benefits remain untested.

**早单耗尽预算，晚单有舱也用不上。** F 中常态 E 逐单比全日批处理日增 $2,365.73，履约降 12.30 个百分点，八小时一批仍增 $2,075.81。下一版在相同到达流比较分时限额和晚单留存，同时看成本、尾损与优先单失约，尚无收益证据。

### 21 · Would you let this system book freight? 可以自动订舱吗？

**I would keep execution with an authorized operator.** R’s `classify_approval_authority` routes non-F extras above $35 through $150 to a supervisor, and anything above $150 or action F to a regional manager. Simulated auto-approval grants no real authority. Expired quotes, lost space or unsafe loading invalidate the plan. Recheck cutoff, cargo compatibility, SLA and customer consent before rerouting or splitting.

**执行权保留给获授权人员。** R 的示例规则中，非 F 加价超过 $35 至 $150 交主管，超过 $150 或 F 海转空交区域经理。模拟自动通过不构成真实授权。报价过期、舱位失效或装载不安全时停用方案，改道拆单前复核截单、货物相容性、原承诺及客户授权。

### 22 · How does V3.0.0 bring this together in engineering and UI, and what is still pending? V3.0.0 的六页界面与工程加固落地了什么，还有哪些待补项？

**V3.0.0 unifies all solvers and domain tools into a six-page Maritime Precision workbench with verified latency and regression gates, while explicitly keeping uncollected field items open.** The SPA routes across `Executive Overview` (3 one-click disruption scenarios + 10-step workflow), `Shipment Operations` (read-only **Carrier Slot Radar** + **LCL 3D Consolidation Studio** with 72/28 desktop split and 320px–1920px responsive sign-off), `Risk Intelligence`, `Decision Optimizer`, `Simulation Lab`, and `AI Copilot`. In E, mounting all routers exposes **26 OpenAPI 3.1 paths** across 7 tags; fingerprint-keyed `lock_policy` caching cut isolated stress-simulation p50 from **1,160.40 ms to 108.54 ms** (−90.6%, excluding `test.csv` from cache keys); full pytest reaches **200 passed, 0 skipped**; and Vite production builds clear all chunk warnings (`305.05 kB` max chunk). Open items remain disclosed: **0 anonymous practitioner interviews collected to date** (bilingual questionnaire finalized), offline English ONNX Chinese RAG Recall@3 at **13.33%**, and retrospective public DataCo + synthetic tariff scope.

**V3.0.0 将求解器与业务模块整合进六页 Maritime Precision 工作台并通过延迟与回归验收，同时如实保留未完成项。** 六页覆盖总览（3 个一键异常演示场景与 10 步流程）、货运运营（只读放舱雷达与 72/28 分栏 LCL 3D 排箱工作室，320–1920px 响应式复验通过）、风险智能、决策优化、仿真实验室与 AI Copilot。E 中后端扩展至 **26 条 OpenAPI 路径**（7 组标签），指纹缓存将隔离仿真 p50 由 **1,160.40 ms 降至 108.54 ms**（降幅 90.6%，且缓存键排除 `test.csv`），全量 pytest **200 通过、0 跳过**，前端最大分块 **305.05 kB**、零告警。仍诚实注明待线下补充项：**匿名从业者访谈当前采集数为 0**（问卷已备）、离线英文向量中文检索 Recall@3 为 **13.33%**，以及公开数据与示例运价边界。
