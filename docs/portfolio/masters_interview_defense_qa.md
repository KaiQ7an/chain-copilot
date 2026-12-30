# ChainCopilot V3.1–V3.6 | Master's & NUS MTech AIS Interview Defense Q&A

**Playbook · 策略**：Lead with the bold conclusion, cite the exact verified comparison, then state the boundary or failure condition. 先说加粗结论，再给精确核验对照，最后交代失效边界。All freight costs are simulated USD from retrospective `historical_reanalysis` on public DataCo + illustrative tariffs.

**Evidence Key · 证据索引** — [R12 · 12-Section Technical Report](../Technical-Report-V3.md) · [ES · Executive Summary](../EXECUTIVE_SUMMARY.md) · [V31 · V3.1 Causal Surge](../audit/v31_causal_surge_fix.md) · [V32 · V3.2 Online Study](../audit/v32_online_allocation_study.md) · [V32J · V3.2 Joint Ablation](../audit/v32_codex_blind_review_and_joint_ablation.md) · [V33 · V3.3 Multilingual RAG](../audit/v33_multilingual_rag_report.md) · [V33B · V3.3 Blind Review](../audit/v33_codex_blind_review.md) · [V34 · V3.4 Light UI](../audit/v34_ui_codex_closeout.md) · `docs/audit/v35_bin_packing_study.md` · `docs/audit/v35_codex_blind_review.md` · `docs/audit/v36_engineering_reliability_audit.md` · `docs/audit/v36_codex_blind_review.md` · [I · Isolation](../audit/cvar_isolation_95a77d0.md) · [F · Forecast](../audit/forecast_ablation_05782e8.md) · [T · Tail CVaR](../audit/tail_cvar_05782e8.md)

---

## Part 1 · High-Priority NUS MTech AIS & Professor Deep Probes (V3.1–V3.6 Core)

### 01 · Why is your primary accounting recovery `74.33%–77.21%` instead of `92.10%–95.67%`? 为什么主指标报同目标会计恢复率 `74.33%–77.21%`，而不是 `92.10%–95.67%`？

**Because `92.10%–95.67%` used a cross-objective denominator that is not a valid lower bound on realized cash cost.** In V32 and V32J, the CP-SAT risk reference (`$19,276.92/day`) minimizes the risk-adjusted objective $J$ (which pays cash to buy down residual delay exposure $r_{i,a}E_i$), not pure accounting cost $C$. In fact, `dynamic_budget_pacing` beat CP-SAT's realized cash cost on **`88/147`** test days—proving CP-SAT is not an accounting lower bound. Solving the exact **same-objective Offline Accounting Oracle** via HiGHS (`mip_rel_gap = 0.0`, `147/147` OPTIMAL, zero days undercut) yields `$18,711.46/day` (recoverable gap `$2,931.20/day` vs. Myopic `$21,642.66/day`). Dividing the five challengers' savings (`$2,178.80–$2,263.28/day`) by `$2,931.20/day` gives **`74.33%–77.21%`**. We keep `92.10%–95.67%` strictly labeled as a cross-objective reference and never call it accounting recovery or a theoretical worst-case competitive ratio.

**因为 `92.10%–95.67%` 混用了跨目标分母，CP-SAT 并不是会计成本的真实下界。** CP-SAT 参考解（`$19,276.92/日`）最小化含残余违约风险的 $J$ 而非纯会计成本 $C$，导致 `dynamic_budget_pacing` 在 **`88/147`** 天现金成本反超 CP-SAT。改用 HiGHS 零间隙直接最小化会计成本后，精确同目标下界为 `$18,711.46/日`（147 天无一策略击穿），对应真实会计恢复率为 **`74.33%–77.21%`**。我们将两套口径严格分列，杜绝夸大。

### 02 · How did you discover and fix the V3.1 demand-surge prefix leakage (`8,307 → 0`)? 如何发现并修复 V3.1 需求激增前缀泄露？

**By testing intraday prefix truncation *before* surge duplication rather than truncating after generating a full-day surge stream.** In V31, legacy code computed extra copies $r$ from full-day length $n$ and duplicated indices $\lfloor jn/r \rfloor$. Under a `1.56×` surge, morning arrivals `(08, 09, 10)` duplicated `08` and `09`, but appending a `15:00` order retroactively changed the morning duplicate from `09` to `10`—violating causality on **`8,307 / 9,619` (`86.36%`)** non-empty prefixes across the 147 DataCo test days. Replacing both legacy entrypoints with a deterministic streaming cumulative quota $Q(i) = \max(1, \text{round}(i \cdot m))$ depends strictly on current index $i$ and multiplier $m$, cutting mismatches from **`8,307 → 0`** while keeping total surge volume identical (`16,528` orders) and passing `17,600` prefix replays across 5 shocks × 7 temporal checks.

**通过对原始订单先截断再施加激增冲击，抓出了旧版偷看全天长度 $n$ 的漏洞。** 旧算法按 $\lfloor jn/r \rfloor$ 选副本，追加 15 点订单会回溯改变上午副本归属，在 `9,619` 个前缀中出现 **`8,307` 次（86.36%）** 不一致。改用流式累计配额 $Q(i) = \max(1, \text{round}(i\cdot m))$ 后，只依赖已到序号与倍率，不一致降至 **`0`**，并通过 5 类冲击 × 7 项时间检查（17,600 次前缀重放）。

### 03 · In V3.2's three-way attribution (`$2,169.91 / $338.55 / $93.37`), why does rolling intraday forecasting turn negative under surges and combined shocks? 三元归因中，为什么滚动日内 CDF 预测在激增和组合冲击下反而转负？

**Because threshold pacing already captures ~95.9% of nominal savings, while historical intraday arrival shapes mislead pacing when shock arrival timing shifts.** In V32J on the V3.1 causal generator, adding uniform pacing to Myopic saves **`+$2,169.91/day`** nominally (`+$3,242.59` in surge, `+$1,056.12` in combined); adding causal LP shadow pricing (`priced_pacing`) adds **`+$338.55/day`** nominally and remains positive across all six scenarios (`+$23.91` to `+$338.55/day`, lifting nominal recovery to `88.8%`). Rolling 30-day intraday CDF forecasting adds **`+$93.37/day`** nominally (`[+$11.20, +$196.45]`) and `+$103.24/day` under rate spikes, but turns flat in causal surges (**`-$0.27/day`**) and negative in combined shocks (**`-$64.93/day`**, 95% block CI `[-$174.13, +$2.31]`), where `rolling_horizon_mpc` (`$41,155.72/day`, `47.1%` recovery) outperforms pacing by `$599.01/day`. Operationally, this motivates pairing fast `priced_pacing` (`<0.05 ms`) with velocity-triggered fallback to `MPC`.

**因为均匀节流已拿走常态约 95.9% 的节省，而历史日内到达曲线在剧烈冲击下会出现形态失配。** V3.1 因果三元归因显示：常态下阈值节流贡献 **`+$2,169.91/日`**、LP 影子价追加 **`+$338.55/日`**（六场景全为正），滚动日内 CDF 预测贡献 **`+$93.37/日`**，但在因果激增（`-$0.27/日`）与组合冲击（`-$64.93/日`）下转负，此时多场景 `MPC`（`$41,155.72/日`）比 pacing 少花 `$599.01/日`。工程上因此建议常态用 `priced_pacing`，高波动时切入 `MPC`。

### 04 · Why did V3.3 remove test-set exemptions and report `F1 = 93.8% (FP=5, FN=0)` instead of keeping `97.4%`? 为什么 V3.3 要删掉 `$38` 特判，宁可把审批 F1 从 `97.4%` 降到 `93.8%`？

**Because an exemption tailored to a single test query (`$38` / `CAR-REG-04` in `EN-023`) violated SOP-02 and created a real safety miss on unseen prompts.** In V33B, SOP-02 requires supervisor sign-off for extra rerouting spend in `($35, $150]`; hardcoding `amt == 38.0` artificially boosted test F1 to `97.4%` while silently failing to escalate *"Approve a $38 CAR-REG-04 rerouting upgrade."* Removing all exemptions restored pure policy fidelity: on the 156-query held-out regression suite, Variant D reports **`TP = 38, FP = 5, TN = 113, FN = 0`** (`Precision = 88.4%`, `Recall = 100.0%`, **`F1 = 93.8%`**), alongside lifting offline Chinese Recall@3 from **`13.33%` → `96.9%`** (`100.0%` on the V3.0 50-query benchmark) and closing five structural adversarial gaps (formatted `$1,250`/`$44.50` parsing, split-verb/DG/quote intent gates, post-LLM contradiction blocking, full signed/unit 3D dimension parsing `180/180`, and `zh-TW` `内` leaks). We also candidly label the 156-query suite a **known-set regression benchmark** rather than a freshly sealed blind test.

**因为针对单道测试题（`EN-023` 中的 `$38` / `CAR-REG-04`）的特判违背 SOP-02，且在题外真实授权请求上导致漏批。** 清除全部特判后，规则严格按通用 SOP 阈值执行，156 题回归集诚实报告 **`F1 = 93.8%`（`TP=38, FP=5, TN=113, FN=0`）**，同时离线中文 R@3 从 **`13.33%` 升至 `96.9%`**，并从根因闭环千位金额解析、越权意图门控、后验 LLM 防篡改、三维负号解析（180/180）与繁中字形五类问题；且如实将 156 题标注为已知集回归而非新封存盲测。

### 05 · How did V3.5 blind review catch the offset 3-layer stacking bug, and why does CP-SAT time out on 25-item cases? V3.5 错位三层传载漏洞是怎么被盲审抓出的？CP-SAT 为何在 25 件时超时？

**Pairwise XY projection overlap missed weight transmitted through an offset middle box; fixing it required contact-DAG reachability with per-source deduplication.** In `v35_codex_blind_review.md`, container `(8,4,8)` held bottom `C` `(6,4,4)` (max top load `10 kg`) at `(0,0,0)`, middle `B` `(8,4,2)` (`10 kg`) at `(0,0,4)`, and top `A` `(2,4,2)` (`2 kg`) at `(6,0,6)`. Because `A` and `C` touched only at boundary `x = 6`, old pairwise XY overlap ignored `A`'s `2 kg` on `C` and falsely certified `176 mm³` as `OPTIMAL` with `0` violations despite `12 kg` (`+20%` overload). Rewriting both the validator and CP-SAT to propagate reachable upper-item sets along the direct contact DAG—counting each source once to prevent diamond-path double counting (`15 kg → 192 mm³` feasible, `14 kg` rejected)—lowered the counterexample to the true **`160 mm³` `OPTIMAL`** (`48/48` benchmark plans witness-verified, `56/56` tests passing). At 25 items under a 1-second budget, CP-SAT's combinatorial encoding of 9 physical constraints (including contact-DAG boolean reachability and acyclic LIFO ranks) explodes: it certifies `weak-8/10/12` `OPTIMAL` (`3/9`), finds a `FEASIBLE` solution on `strict` (`33.59%`, `56.59%` bound gap), and hits `TIME_LIMIT` on `5/6` 25-item probes—explaining why GA averages `51.17%` vs. CP-SAT `48.78%` on the 4 common cases and why warm-starting CP-SAT from EP/GA is future work.

**旧版按上下两件 XY 投影交集计重，中间件把顶件载荷传到投影之外时会漏算。** 反例中 `C`（限重 10 kg）托着 `B`（10 kg），`B` 右端托着 `A`（2 kg），`A` 与 `C` 仅边界相接，旧版误将超载 20% 的 `176 mm³` 判为最优零违约。改为基于直接接触图的来源去重可达传播（兼防分叉汇合重复计重）后，该例正确降至 **`160 mm³` 最优**，48 份归档方案全获 CP-SAT 可行见证（56 项测试通过）。25 件 1 秒限时下，接触图布尔可达与防死锁秩变量使搜索空间陡增，CP-SAT 在 5/6 组 25 件探测中触达 `TIME_LIMIT`，且超时不计为零利用率。

### 06 · Why are practitioner interviews currently `0`, and how would you execute Section 10's industry validation? 为什么目前行业访谈收集数为 `0`？线下打算怎么收集？

**Academic honesty: zero field interviews have been conducted yet, so I refuse to fabricate scores or quotes.** Instead, I built the complete, compliance-safe instrument in `docs/industry/`—an anonymous bilingual 5–10 minute questionnaire recording only role (`OP/CS/Pricing/Supervisor/Manager`) and trade-lane category (zero employer/customer/B/L data)—paired with **four structured hands-on simulation walkthrough tasks** (Rollover Slot Radar triage, Online Decision Lab surge pacing, LCL 3D stowage & FCL breakeven, and Copilot `$60` / red-line approval gating). Once administered offline, practitioner median approval bands and recurring field constraints (such as L/C latest shipment dates and D&D free time) will replace the illustrative synthetic bands while staying explicitly labeled as practitioner-calibrated ranges.

**坚持学术诚实：线下尚未完成真实访谈，绝不编造评分或原话。** 目前已完备合规的匿名双语问卷（`docs/industry/`，仅记岗位与航线大类，零公司/客户信息）以及 4 项标准化模拟任务（放舱改配、在线节流、3D 排箱比价、Copilot 审批与红线拒答），待线下收集后用于实证校准审批门槛与新增 CP-SAT 业务约束。

### 07 · How does ChainCopilot connect to GridPulse in your NUS MTech AIS research narrative? ChainCopilot 和 GridPulse 在你的申请主线里是如何串联的？

**Both projects study the same core Applied AI + OR problem: real-time sequential allocation of scarce, non-replenishable resources under tail uncertainty.** In ChainCopilot, I allocate daily budgets, carrier slots, and approval quotas order by order against demand surges and blank sailings; in GridPulse, I explore allocating tyre compounds and pit windows lap by lap against tyre degradation and safety-car shocks. Both require calibrated probability models, causal rolling replay with zero lookahead, tail-risk awareness, and human-in-the-loop sign-off—while I strictly keep all empirical numbers in this repository attributable solely to ChainCopilot.

**两个项目共享同一核心主线：不确定性下的稀缺资源序贯决策。** ChainCopilot 逐单分配补救预算、舱位与审批配额以应对激增和停航；GridPulse 逐圈权衡轮胎与进站窗口以应对衰变与安全车冲击。两者都需要概率校准、严格因果回放、尾险度量与人类在环把关；同时本仓库所有实测数据严格归属 ChainCopilot，绝不混用。

### 08 · How does V3.6 guarantee model integrity and reliability, and what are its honest Docker/offline limits? V3.6 的工程可靠性与防篡改怎么做的？Docker 和离线验证有哪些诚实边界？

**Every `.joblib` artifact is verified against SHA-256 sidecars or higher-priority environment pins (`RISK_MODEL_SHA256`, `TFIDF_MODEL_SHA256`) before `joblib.load` ever runs.** In `v36_engineering_reliability_audit.md` and `v36_codex_blind_review.md`, missing/corrupted models (including mtime-preserving tampering) or corrupt SQLite return safe HTTP `503` on data/scoring routes while `/api/health` stays `200` with `model_ready = false` (distinguishing `verified`, `loaded`, `unavailable`). All `37` offline endpoint variants pass at HTTP `200` with `0` calls across four intercepted Python socket APIs, `31` OpenAPI schema digests are pinned, raw Uvicorn/Nginx access logs are disabled, PSI drift self-checks `0.0` ok vs. `10.3616` critical, and no-CSV CI passes `346 passed / 34 skipped / 0 failed` (`43/43` V3.6 tests). **Honest limits:** local sidecars alone cannot stop an attacker who replaces both model and sidecar (requiring read-only distribution or independent env pins); network checks intercepted Python sockets in `TestClient` only (not OS sandboxing); CP-SAT timeout was mocked; and **Colima's Docker socket was missing locally**, so `docker compose config -q` and entrypoint `bash -n` passed, while `image_build` and `container_probe` were **`not run`**.

**所有 `.joblib` 在反序列化前先核验 `.joblib.sha256` 或更高优先级的环境变量固定摘要（`RISK_MODEL_SHA256`/`TFIDF_MODEL_SHA256`），校验不通过绝不调用 `joblib.load`。** 损坏模型或 SQLite 统一安全降级为 `503`，`37` 组离线接口全 `200`、Python 底层网络拦截 `0` 次调用、`31` 项 OpenAPI 契约钉死、原始访问日志关闭、PSI 漂移自检正常 `0.0` / 偏移 `10.3616`，无 CSV CI 复现 `346 passed / 0 failed`。同时如实交代边界：本机 Colima 未启导致 Docker 仅完成静态配置与入口脚本检查（未构建镜像或实测容器），且超时为模拟注入、禁网仅限 Python `TestClient` 层。

---

## Part 2 · Applied AI, Calibration & Causal Identification

### 09 · Why XGBoost + CP-SAT instead of an end-to-end Transformer or Reinforcement Learning? 为什么不用 Transformer 或强化学习？

**I needed calibrated tabular risk probabilities and hard feasibility guarantees across 10 coupled resource constraints.** Isotonic XGBoost achieves `AUC 0.7729` and `ECE 0.0161` (`N = 9,863`), while CP-SAT / HiGHS / online dual controllers enforce exact budget, slot, air-weight, and approval caps with `0` violations. Deep sequence models require rich event logs absent from DataCo, and RL lacks a live interactive environment with unbiased counterfactual feedback. I ran no head-to-head benchmark against Transformers or RL.

**需要校准的表格风险概率与 10 维硬约束零违约保障。** 保序 XGBoost 达 `AUC 0.7729`、`ECE 0.0161`，优化层确保预算、舱位与审批硬约束零违约。DataCo 缺乏细粒度事件序列与真实动作反馈，未实测 Transformer/RL 对比。

### 10 · Did isotonic calibration hurt ranking, and can you trust DataCo's late-delivery label? 保序校准是否伤排序？DataCo 迟到标签可信吗？

**Calibration cut 10-bin ECE by 29.4% (`0.0228 → 0.0161`) with negligible AUC change (`0.7732 → 0.7729`), but the recorded label has major structural caveats.** Brier improved `0.1830 → 0.1827`. However, in R12 (`docs/audit/risk.json`), **`1,650 / 2,855`** cancelled orders exceeded scheduled shipping days yet carried label `0`, **`8,479`** test orders had unseen product categories, `Standard Class` intra-tier AUC was only `0.5339`, and holding `order_hour` constant collapsed `Same Day` AUC from **`0.9918 → 0.4885`** due to a deterministic noon clock rule (`0/252` pre-noon vs. `271/287` from-noon late). Any production deployment requires verified receipt timestamps and separate cancellation modeling.

**校准使 ECE 降 29.4%（`0.0228 → 0.0161`）且排序几乎不变（AUC `0.7732 → 0.7729`），但标签本身存在结构性缺陷。** `1,650/2,855` 笔超时取消单标零、`8,479` 测试单属未见品类、`Same Day` 固定下单小时后 AUC 从 `0.9918` 跌至 `0.4885`（正午截单规则主导）。生产环境必须补全签收时间戳并单列取消事件。

### 11 · Can Actionable SHAP or doubly robust AIPW prove that upgrading shipping mode causally prevents delays? Actionable SHAP 或 AIPW 能证明升级运输方式因果降延误吗？

**No—both remain strictly associational in DataCo.** TreeSHAP attributes raw model log-odds; AIPW yields `-48.00 pp` (`95% CI [-49.88, -46.24] pp`, normalized IPW `-42.68 pp`) for `First Class → Same Day`, yet post-IPW max absolute SMD remains **`0.224`**, unmeasured customer urgency cannot be ruled out, and switching shipping mode in DataCo simultaneously changes the promised delivery deadline. Causal intervention claims require fixing the original customer deadline and controlling for unobserved selection.

**不能，两者在 DataCo 上均仅具相关性含义。** AIPW 估计为 `-48.00 pp`（IPW `-42.68 pp`），但加权后最大绝对标准化差异仍达 `0.224`、存在未观测紧急度混杂，且改运输方式会同步改变承诺时限，不能当作固定原承诺下的因果干预效应。

### 12 · Why do predictive evaluation and optimization evaluation have two test sizes (`9,863` vs. `9,766`)? 为什么预测集和优化测试集样本量不同？

**They test distinct leakage boundaries.** Classification (`docs/audit/risk.json`) uses the chronological 70/15/15 split (`46,026 / 9,863 / 9,863`, plus a 7-day-gap refit diagnostic `0.7707` AUC). Operational booking and online allocation (I, V31, V32) trim boundary dates and enforce a 7-day label maturity gap exceeding DataCo's `6`-day max shipping lag, leaving zero-overlap **Train `796d / 45,467`**, **Validation `172d / 9,817`**, and **Test `147d / 9,766`** orders (`0` day/ID overlap).

**二者对应不同隔离口径。** 分类基线沿用 70/15/15（测试 `9,863` 单），并附 7 日成熟期重训核查；运力预订与在线分配剥离边界日并留 7 天标签成熟期（大于 DataCo 最大 6 天运输期），形成零重叠的 `45,467 / 9,817 / 9,766`（147 天）切分。

---

## Part 3 · Operations Research, $\text{CVaR}_{0.95}$ & Online Stochastic Control

### 13 · Where did legacy $\text{CVaR}_{0.95}$ leakage occur, and how did you prove complete isolation? 旧版 $\text{CVaR}_{0.95}$ 泄露发生 在哪里？如何证明已完全隔离？

**Legacy `cvar_stress.py` sampled 64 optimization scenarios covering `4,272` test orders (and ranked all `147` test days / `9,766` orders) from `test.csv` before evaluation.** Rebuilding Stage-1 booking strictly on Train (`796d`) and locking $\alpha$ on Validation (`172d`) shifted `demand_surge` net margin from an illusory `+0.25%` to **`-0.23%`**. Isolation is verified by destructive test-mutation unit tests: corrupting `test.csv` during training/validation leaves fitted delay rates, the 64-scenario ensemble SHA-256, bookings, and selected $\alpha$ bit-for-bit identical.

**旧版在 Stage-1 直接从 `test.csv` 抽样 64 个优化场景（涉及 `4,272` 笔测试单并排序全部 147 天）。** 改用纯训练集建场景、纯验证集锁参后，`demand_surge` 毛利率从虚高 `+0.25%` 转为真实 `-0.23%`，并通过破坏性篡改 `test.csv` 单元测试证明锁参结果逐比特不变。

### 14 · Why did `E = F = G` all book `standby = 24`, and how did you prove `100.00%` came from paid capacity rather than forecasting? 为什么 `E=F=G` 全订 24 槽，且凭什么说 100% 节省来自付费容量而非预测？

**Because at `ub_standby = 24`, the 24th slot costs `$8/day` while saving `$63.38/day` in expected loss (`7.92×`) and `$523.97/day` in $\text{CVaR}_{0.95}$ (`65.5×`)—so even risk-neutral $\alpha = 0$ hits the cap.** Inserting a forecast-free fixed-capacity control `D+_cap` (`standby = 24`, `$192/day`) reproduced `E = F = G` with **`$0.00`** difference across all five scenarios (`-$100,896.23` nominal, `-$231,650.58` surge, `-$242,983.35` slot reduction), proving `100.00%` of `E - D` savings came from paid capacity and `0.00%` from V2.5's 63-day mean forecast.

**因为第 24 个备用位日费仅 `$8`，却能省 `$63.38` 期望损失与 `$523.97` 尾损，连风险中性 $\alpha=0$ 都必然触顶。** 插入无预测对照 `D+_cap` 后，五场景逐日成本与 `E=F=G` 差值为 **`$0.00`**，直接证明全部增量节省来自付费容量而非均值预测。

### 15 · Why did more accurate causal rolling demand forecasters (`seasonal_ewma`, `lag_ridge`, `lag_poisson`) increase surge costs? 为什么更准确的滚动需求预测反而让激增成本更高？

**Asymmetric newsvendor shortage costs.** In F, rolling forecasters cut `n_exc` MAE from `6.479 → 5.548–6.145` across the Oct 2017 shift and shaved daily bookings from `24 → 20.6–20.8` slots—saving only `-$10.52` to `-$16.20/day` nominally while adding **`+$64.56` to `+$90.91/day`** in `demand_surge` and `+$31.36` to `+$109.53/day` in `slot_reduction`. Propagating empirical forecast residuals (`E_ewma_dist`) cut surge loss by `83%` (`+$90.91 → +$15.53/day`) but still trailed full-cap booking. Symmetric MAE minimization is misaligned when under-booking costs an order of magnitude more than over-booking.

**非对称报童缺货代价所致。** 滚动预测把日异常单 MAE 从 `6.479` 降至 `5.548–6.145`，却将日预订削至 `20.6–20.8` 槽，常态仅省 `$10.52–$16.20/日`，激增与减舱却反增 `$31.36–$109.53/日`。残差分布传播把激增损失压降 83% 仍未超越满订，说明缺舱远贵于多订时不能只优化 MAE。

### 16 · Was the `standby = 24` plateau a solver tolerance bug, and why did training blank-sailing priors fail (`0/15` wins)? 平台现象是求解容差问题吗？加停航先验为何仍 `0/15` 胜出？

**Default `ub = 24` was structural, but relaxing to `ub = 100` exposed `8/45` HiGHS default-gap (`1e-4`) suboptimalities—all fixed by `mip_rel_gap = 0.0` at `+1.45 ms` overhead.** In T, raising `ub = 100` turned `demand_surge` margin positive (`+0.51%` to `+1.00%` at `standby = 32–46`, costing `+$133.81/day` nominally at `42`), and adding a training Bernoulli cancellation prior ($p_{\text{cancel}} \in [0, 0.15]$) separated `12/15` Stage-1 regimes. Yet **`0/15`** beat the static heuristic on `sailing_cancellation` because a blank sailing voids primary standby slots while reservation fees remain due and unreserved alternate pools already saturate the `$1,200` budget. Transferable multi-carrier buffers are needed to break this structural limit.

**24 槽触顶源于结构边界，但放宽到 100 槽后暴露了 HiGHS 默认 `1e-4` 容差导致的 `8/45` 次次优，改为 `mip_rel_gap=0.0` 仅增 `1.45 ms` 即全数消除。** 加入停航先验虽分化出 `12/15` 组差异化预订，但停航使主船司备用舱直接作废、预订费照付，故 `0/15` 能胜静态启发式，必须靠跨船司可转移舱位解决。

### 17 · How do the five V3.2 online controllers behave across scarcity regimes, and how did you handle time-series autocorrelation? V3.2 五种在线策略在不同稀缺度下如何切换？时间序列自相关怎么处理？

**A clear three-zone phase transition appears across the 10-regime sweep, evaluated via 7-day circular block bootstrap 95% CIs (`21` blocks × `7` days, `B = 10,000`, CRN) rather than iid tests alone.**
- **Budget starvation (`0.50×`, `0.70×`, `tight_0.7B_0.75S`):** `nested_protection_emsrb` leads accounting recovery (`80.1%–86.4%`) while `online_dual_bid_price` leads risk $J$.
- **Moderate scarcity & single shocks (`0.85×`, `1.00×`, `slot_reduction_0.50x`, V3.1 `demand_surge_1.65x`):** `dynamic_budget_pacing` leads cash (`65.9%–83.4%`, `94.61%` VIP nominally) while `rolling_horizon_mpc` leads $J$ (`85.95%` nominal; `$41,155.72/day` in combined shocks).
- **Abundant budget / no standby (`1.20×`, `2.00×`, `no_standby`):** Rigid pacing/EMSR-b over-throttle (EMSR-b falls to `31.0%` at `2.00×`), whereas LP-informed Dual/Hybrid detect non-binding budgets ($\lambda_B^{(0)} \to 0$) and lead both cost (`52.7%–73.6%`) and $J$.

All five challengers' 7-day block 95% CIs vs. Myopic lie strictly below `-$881.44/day` (vs. 8h batching strictly below `-$737.07/day`); Wilcoxon $p$-values (`<= 1.820e-21` vs. Myopic, `<= 1.192e-20` vs. 8h) are labeled descriptive only, and CP-SAT (`135 OPTIMAL / 12 FEASIBLE`) plus HiGHS (`11` non-zero gap days, strict zero-gap diff `<= 1.128e-09 USD`) are disclosed in full.

**十组稀缺度扫描呈现清晰的三区相变，统计推断以 7 日循环时间块 Block Bootstrap 95% CI 为主，Wilcoxon 仅作描述补充。** 极端缺预算时 EMSR-b 占优（`80.1%–86.4%`）；中等稀缺与单维冲击下 Pacing 现金最优、MPC 风险目标最优；预算充裕（`2.00×`）时静态启发式过度节流（EMSR-b 跌至 `31.0%`），LP 驱动的 Dual/Hybrid 凭影子价趋零胜出。同时完整披露 CP-SAT `12` 天 FEASIBLE 与 HiGHS `11` 天微小非零 gap（严格零间隙最大差 `1.128e-09` 美元）。

### 18 · What did Exact-PMF vs. MC-SAA prove in multi-wave dispatch, and why keep the `+$1,954.78` negative transfer? Exact-PMF 相比 MC-SAA 证明了什么？为何保留 `+$1,954.78` 负面迁移结果？

**Exact-PMF eliminates Monte Carlo sampling variance in `1.39 ms/wave` (`<= 0.50¢` rounding gap across `1,084` instances), while strict validation locking reveals real hyperparameter transfer risk.** Validation selected conservative $\lambda = \$2,500$, completing `133/147` test days at **`+$1,954.78`** (`95% CI [+$878.25, +$2,857.24]`) over Static P90 (`132/147`), whereas exploratory $\lambda = \$600$ (`-$199.76`, CI spanning zero `[-$1,155.99, +$342.33]`) was not validation-selected. Keeping both proves zero cherry-picking.

**Exact-PMF 在 `1.39 ms/波` 彻底消除蒙特卡洛方差（1,084 例误差上限 `0.50¢`），而严格验证锁参如实暴露了参数跨期迁移风险。** 验证集选出的保守 $\lambda=\$2,500$ 多完成 1 天但成本多 `$1,954.78`，探索性 $\lambda=\$600$（`-$199.76`，区间跨零）未获验证选中，两者并列呈现杜绝事后挑参。

---

## Part 4 · Multilingual RAG, 3D Packing, Light-First UI & Governance

### 19 · How did V3.3 lift offline Chinese RAG Recall@3 from `13.33%` to `96.9%` without `BGE-M3` or paid APIs? 没有 `BGE-M3` 和付费 API，V3.3 如何把中文 RAG Recall@3 从 `13.33%` 提到 `96.9%`？

**By replacing ASCII-tokenized BM25 + English-only embeddings with CJK character n-gram + EN stemmed BM25, a 26-concept bilingual logistics glossary (`256` EN / `257` ZH terms), multi-channel hybrid RRF, lightweight reranking, and deterministic safety guardrails.** On the 156-query held-out test split (`top_k = 5`), Variant D reaches **`96.9%` ZH R@3** (`100.0%` on the V3.0 50-query benchmark), `96.9%` EN R@3, `100.0%` Mixed R@3, `96.2%` Multi-Doc R@5 (`92.3%` Full@5), `100.0%` correct abstention, `0.0%` ZH false abstention, and `100.0%` `(sop_id, chunk_id)` pair validity (`655/655`) in `39.49 ms` p50 retrieval latency. Honest limits: `multilingual-e5` and `BGE-M3` were unavailable locally and omitted; per-citation SOP/chunk precision is `50.8% / 24.6%` at `top_k = 5`; and novel slang/circumlocutions remain a boundary for deterministic rules.

**通过 CJK 字符 n-gram + 英文词干 BM25、26 概念双语物流词表、多通道混合 RRF、轻量重排与确定性安全门控，在 100% 离线环境下解决英文向量中文失效问题。** 156 题测试集中文 R@3 达 **`96.9%`**（旧 50 题基准达 `100.0%`），正确拒答 `100.0%`，中文误拒 `0.0%`，引文配对有效率 `100.0%`（`655/655`）。同时诚实说明本机缺 `BGE-M3`/`multilingual-e5` 权重且规则体系对未知隐晦改写仍有泛化边界。

### 20 · What prevents an online LLM in AI Copilot from contradicting the Supervisor Approval gate? 如何防止在线大模型在 AI Copilot 中篡改或绕过主管审批门控？

**Pre-LLM authorization short-circuiting plus post-LLM deterministic consistency verification.** In V33B, red-line requests (release without original B/L, DG misdeclaration, binding rate commitments) and missing-parameter calculations (incomplete 3D chargeable weight) execute deterministically *before* any LLM call (`0` external calls). On permissible queries where an LLM is invoked, a post-verifier checks every cited `(sop_id, chunk_id)` against retrieved chunks and blocks any text contradicting the trusted `supervisor_approval_required` flag or claiming unauthorized execution—falling back to trusted templates on any conflict.

**前置门控拦截 + 后置一致性硬校验。** 越权与缺参请求在调用大模型前即确定性拒答升级（`0` 次模型调用）；允许调用模型时，后置校验器核验引文配对并拦截任何否定审批或声称已放货的文本，冲突即回退可信模板。

### 21 · Why redesign to a Minimal Light-First Control Tower in V3.4, and what real UX bugs did blind review catch? V3.4 为什么要重构为极简浅色 Control Tower？盲审抓出了哪些真实 UX 问题？

**Operators scan dense tables, numbers, and compliance warnings faster on high-contrast neutral light surfaces, and blind review caught six real usability defects before sign-off.** In V34 (`APPROVED`), switching to a `16px` root light-first system (`Light / Dark / System`, 5 locales `en/zh-CN/zh-TW/ja/es`) resolved all six P1 defects: (1) separated global metrics from uploaded CSV queues and labeled `$2,088` estimated demand vs. `$250` cap instead of fake full bars; (2) pinned latest Copilot cards to top with a sticky, focusable `role="alert"` approval banner staying at `y = 290–360px` during scroll; (3) fixed type scale (`20/14/12px`) and grid (`8/16/24px`); (4) raised `#4B5563` contrast to `7.23:1` (`#F9FAFB`) and `6.87:1` (`#F3F4F6`); (5) eliminated truncated Online Decision Lab strategy names (`50/50` checks unclipped); and (6) removed Japanese/Spanish English-fallback copy. All `64` viewport measurements showed `0px` horizontal overflow and `8/8` desktop screenshots scored `9/10`.

**浅色高对比界面更契合高频运营排班，盲审签收前实际关闭了 6 项 P1 交互缺陷。** 包括剥离估算需求与已用预算、Copilot 长答吸顶可聚焦审批条、恢复 16px 字阶与 7.23:1 对比度、消除在线策略名截断及补全五语字典，最终 `64` 次多视口测量 `0px` 横向溢出、`8/8` 桌面实拍获 `9/10`。

### 22 · Would you let ChainCopilot auto-book ocean slots or execute air conversions autonomously? 你会允许 ChainCopilot 自动订舱或自动海转空吗？

**Never—execution authority remains strictly with authorized human operators.** Carrier Slot Radar enforces `read_only_monitoring = True` and `auto_booking_enabled = False` over synthetic carrier codes (`OCEAN-ALPHA`–`OCEAN-DELTA`). Remediation policies route `($35, $150]` surcharges to a Shift Supervisor and `>$150` or any Action F (sea-to-air) to a Regional Ops Manager (`cannot_auto_execute = True`). Simulated approvals confer zero legal or commercial authority; expired quotes, changed cut-offs, cargo compatibility, LCL customs manifest re-linking, and written shipper surcharge consent must always be verified by humans.

**绝不允许，执行权必须留在获授权的业务人员手中。** 放舱雷达强制只读零自动下单，改配与海转空按分级审批门槛强提示人工复核（`cannot_auto_execute = True`）。实时运价有效性、截港窗口、主分舱单衔接与客户书面加价确认均须人工把关。

### 23 · What are the top three weaknesses of ChainCopilot today if a reviewer asks you to critique your own work? 如果评委让你自我批判，ChainCopilot 当前最大的三个短板是什么？

**First, retrospective single-dataset external validity:** all 147 test days come from public 2015–2018 DataCo paired with illustrative synthetic tariffs, not prospective multi-carrier production logs. **Second, offline algorithmic ceilings:** local multilingual neural encoders (`BGE-M3` / `multilingual-e5`) are absent, V3.5 CP-SAT times out on 25-item 3D packing probes without heuristic warm-starting, and primary standby structurally fails under blank sailings (`0/15` wins). **Third, uncollected runtime & field evidence:** Colima was unavailable locally so Docker image build/container probe were not run, and anonymous practitioner interviews stand at `0` pending offline administration. Owning these exact boundaries up front is core to my engineering standard.

**第一，单一历史数据集外推边界**：147 天均来自 2015–2018 公开 DataCo 与示例运价，缺乏跨船司前瞻实测；**第二，离线算法上限**：缺本地多语神经向量模型、V3.5 CP-SAT 在 25 件超时且主船司备用舱在停航下结构性失效；**第三，待补运行与实地证据**：本机 Colima 未启导致 Docker 仅静态检查，且匿名从业者访谈当前为 `0`。直面边界正是系统可信度的前提。
