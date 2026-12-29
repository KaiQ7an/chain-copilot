# Chain-Copilot V3.2 — 在线货运运力与预算分配研究审计报告（V3.1+V3.2 联合修订版）

> **口径与数据声明（`historical_reanalysis`）**：本研究基于公开 DataCo 历史订单面板（Train 796 日 / Validation 172 日 / Test 147 日，共 9,766 票测试订单）与既有天津至欧洲（CNTSN → NLRTM/DEHAM）示例业务参数开展严格因果样本外历史再分析（`historical_reanalysis`）。全部激增与六场景实验运行在零前缀泄露的 **V3.1 确定性流式因果生成器**之上；全部超参数严格在验证集锁定，未接触测试集；13 份 V3.0 冻结历史审计 JSON 未被改动。

## 1. 核心发现摘要（修复分母混用、披露求解器 Gap 与时间块统计推断）

- **基线精确复现（V2.6 零偏差对齐）**：Offline Risk-Adjusted Reference (CP-SAT) = `$19,276.92/日`（履约 `98.23%`）、8h 批处理 = `$21,352.73/日`（`87.81%`）、Myopic Online = `$21,642.66/日`（`85.93%`），`v26_parity.all_exact_match = True`。
- **同目标会计最优下界（Same-Objective Accounting Oracle, `offline_accounting_oracle`）**：直接最小化已实现会计成本的 exact MILP（HiGHS `mip_rel_gap=0.0`，最大 gap `< 1e-12`，147/147 日无任何策略低于该下界）日均成本为 **`$18,711.46`**（相对 Myopic 最大可回收会计空间 `$2,931.20/日`）。
- **主指标 — 5 个在线挑战者的同目标会计恢复率（Same-Objective Accounting Recovery）**：**`74.33%–77.21%`**（最优为 `dynamic_budget_pacing`，日均成本 **`$19,379.38`**，相对 Myopic 降本 **`$2,263.28/日`（`-10.46%`）**，经验会计成本比 `1.03570`）。注：此前相对风险优化 CP-SAT 参考解（`$19,276.92/日`）的跨目标参考比例为 `92.10%–95.67%`，因目标函数不同（CP-SAT 优化含残余违约风险的 $J$ 而非纯会计成本 $C$，导致 `dynamic_budget_pacing` 在 `88/147` 天会计成本低于 CP-SAT 参考解），**不再混称会计恢复率**。
- **风险调整目标（Solver Objective $J$）最强策略**：`rolling_horizon_mpc` 达到 **`$10,010.12/日`**，同目标风险差距缩小 **`85.95%`**（经验风险目标比 `1.04626`）。
- **VIP 保护与硬约束门禁**：`dynamic_budget_pacing` 达到最高 P1 VIP 履约率 **`94.61%`**；全周期预算/运力/审批违约 = `0`，前缀不变性 = `True`，双下界检验（`Online >= Exact Risk Oracle` 与 `Online >= Accounting Oracle`）= `147/147` 全通过。
- **求解器状态与 11 天非零 Optimality Gap 诚实披露**：CP-SAT 风险参考解 147 日状态为 **`OPTIMAL=135 / FEASIBLE=12`**；HiGHS 默认容差风险求解器存在 **`11` 天非零 optimality gap**（最大 `mip_gap = 9.835e-05`），经 `mip_rel_gap=0.0` 严格复算验证最大目标差 `1.128e-09 USD`。

## 2. 样本外主对照表（147 测试日，Nominal `$1,200/日` 预算，`standby=24`）

> 指标说明：**同目标会计恢复率**以 `offline_accounting_oracle`（`$18,711.46/日`）为分母；**跨目标 CP-SAT 参考比**以风险优化 `offline_clairvoyant`（`$19,276.92/日`）为参考，仅供口径对照；经验比值为样本外实证比值而非理论最坏竞争比；批处理与离线求解器逐单延迟标注为 `— (batch)`。

| 策略 | 日均成本 (USD) | 相对 Myopic 降本 ($/日 / %) | 同目标会计恢复率 % | 跨目标 CP-SAT 参考比 % | 风险目标 $J$ 差距缩小 % | 经验比值 (Cost / Obj) | 整体履约率 % | P1 VIP 履约率 % | 过早耗尽率 (<70%) % | 单单延迟 p50 / p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `offline_accounting_oracle` | 18,711.46 | +2,931.20 (+13.54%) | **100.00%** | 123.90% | 69.46% | 1.00000 / 1.10056 | 99.65% | 99.82% | 0.0% | — / — (batch) |
| `offline_clairvoyant` | 19,276.92 | +2,365.74 (+10.93%) | **80.71%** | 100.00% | 99.83% | 1.03022 / 1.00056 | 98.23% | 96.35% | 0.0% | — / — (batch) |
| `offline_clairvoyant_exact` | 19,277.59 | +2,365.07 (+10.93%) | **80.69%** | 99.97% | 100.00% | 1.03026 / 1.00000 | 98.27% | 96.44% | 0.0% | — / — (batch) |
| `online_wave_8h` | 21,352.73 | +289.93 (+1.34%) | **9.89%** | 12.26% | 15.02% | 1.14116 / 1.27983 | 87.81% | 76.89% | 0.0% | — / — (batch) |
| `online_wave_4h` | 21,489.94 | +152.72 (+0.71%) | **5.21%** | 6.46% | 8.15% | 1.14849 / 1.30243 | 86.94% | 74.89% | 0.0% | — / — (batch) |
| `myopic_online` | 21,642.66 | +0.00 (+0.00%) | **0.00%** | 0.00% | 0.00% | 1.15665 / 1.32927 | 85.93% | 74.06% | 44.9% | 0.011 / 0.015 |
| `dynamic_budget_pacing` | 19,379.38 | +2,263.28 (+10.46%) | **77.21%** | 95.67% | 74.12% | 1.03570 / 1.08522 | 98.08% | 94.61% | 0.0% | 0.014 / 0.025 |
| `nested_protection_emsrb` | 19,399.36 | +2,243.30 (+10.37%) | **76.53%** | 94.82% | 78.10% | 1.03676 / 1.07212 | 97.50% | 93.97% | 0.7% | 0.018 / 0.028 |
| `online_dual_bid_price` | 19,463.86 | +2,178.80 (+10.07%) | **74.33%** | 92.10% | 84.65% | 1.04021 / 1.05054 | 95.63% | 89.04% | 4.1% | 0.018 / 0.027 |
| `rolling_horizon_mpc` | 19,421.30 | +2,221.36 (+10.26%) | **75.78%** | 93.90% | 85.95% | 1.03794 / 1.04626 | 96.59% | 92.51% | 0.0% | 3.340 / 4.762 |
| `hybrid_dual_protection` | 19,436.54 | +2,206.12 (+10.19%) | **75.26%** | 93.25% | 84.16% | 1.03875 / 1.05217 | 95.55% | 89.86% | 4.8% | 0.027 / 0.036 |

## 3. 配对统计推断（7 日循环时间块 Block Bootstrap 95% CI + CRN 配对检验）

> **统计严谨性声明**：147 天公开 DataCo 面板属于具有周周期与季节结构变化（2017-10 切换）的时间序列历史再分析（`historical_reanalysis`），日级残差存在时间自相关。因此主推断采用 **7 日循环时间块 Block Bootstrap（21 块 × 7 日，`B=10,000`，seed `2026032`）95% 置信区间**与共同随机数（CRN）配对差值；Wilcoxon 符号秩检验 p 值仅作描述性补充，不解释为独立同分布假设下的严格总体显著性证明。

### 3.1 5 个在线挑战者相对 Myopic Online 与 8h 批处理的配对成本差（负值表示降本）

| 挑战者策略 | vs Myopic 日均差 (USD) | 7日 Block Bootstrap 95% CI | Wilcoxon p（描述性） | vs 8h Wave 日均差 (USD) | vs 8h 7日 Block 95% CI | vs 8h Wilcoxon p（描述性） | 胜/平/负（vs Myopic） |
|---|---:|---|---:|---:|---|---:|:---:|
| `dynamic_budget_pacing` | -2,263.28 | [-3,759.32, -1,013.86] | 2.749e-25 | -1,973.35 | [-3,319.23, -873.80] | 5.306e-24 | 140/0/7 |
| `nested_protection_emsrb` | -2,243.29 | [-3,874.45, -889.63] | 1.820e-21 | -1,953.37 | [-3,408.07, -760.26] | 1.192e-20 | 120/26/1 |
| `online_dual_bid_price` | -2,178.80 | [-3,725.26, -881.44] | 3.085e-23 | -1,888.87 | [-3,257.09, -740.83] | 2.807e-21 | 139/0/8 |
| `rolling_horizon_mpc` | -2,221.36 | [-3,816.29, -908.73] | 1.502e-23 | -1,931.43 | [-3,350.66, -760.76] | 4.293e-21 | 136/0/11 |
| `hybrid_dual_protection` | -2,206.12 | [-3,794.17, -882.74] | 2.230e-22 | -1,916.19 | [-3,328.92, -737.07] | 1.171e-21 | 138/0/9 |

### 3.2 高级策略两两配对检验（以 `online_dual_bid_price` 为参照：`Candidate - Dual`，7 日 Block Bootstrap 95% CI）

| 对比策略 | 会计成本日均差 (USD) | 7日 Block 95% CI | 描述性 p 值 | 风险目标日均差 (USD) | 目标 7日 Block 95% CI | 描述性 p 值 |
|---|---:|---|---:|---:|---|---:|
| `dynamic_budget_pacing_minus_online_dual_bid_price` | -84.48 | [-222.51, +75.13] | 4.350e-02 | +331.81 | [+132.76, +586.55] | 4.583e-08 |
| `nested_protection_emsrb_minus_online_dual_bid_price` | -64.49 | [-211.23, +63.63] | 2.024e-01 | +206.45 | [+70.66, +383.37] | 1.610e-04 |
| `rolling_horizon_mpc_minus_online_dual_bid_price` | -42.56 | [-155.87, +53.11] | 1.393e-01 | -41.02 | [-118.08, +35.60] | 1.339e-02 |
| `hybrid_dual_protection_minus_online_dual_bid_price` | -27.32 | [-86.73, +24.14] | 4.261e-01 | +15.54 | [-5.54, +37.73] | 2.908e-01 |

## 4. 求解器状态与 11 天非零 Optimality Gap 完整披露

- **`offline_clairvoyant`（OR-Tools CP-SAT，0.25s 确定性限时，0.5% 相对间隙容差）**：147 天中 **`OPTIMAL = 135`**、**`FEASIBLE = 12`**。12 个 FEASIBLE 日期：`2017-10-09, 2017-10-14, 2017-10-19, 2017-12-01, 2017-12-05, 2017-12-07, 2017-12-25, 2018-01-08, 2018-01-09, 2018-01-14, 2018-01-25, 2018-01-28`。
- **`offline_clairvoyant_exact`（SciPy HiGHS 默认 `mip_rel_gap=1e-4`）**：147 天中共有 **`11` 天存在非零 optimality gap**（最大 `mip_gap = 9.835e-05`）；以 `mip_rel_gap=0.0` 严格复算后，147 天最大目标差为 `1.128e-09 USD`（零影响，但必须如实披露）。
- **`offline_accounting_oracle`（SciPy HiGHS 严格 `mip_rel_gap=0.0`）**：147 天全部 `OPTIMAL`，非零 gap 天数 = **`0`**，最大 `mip_gap = 0.000e+00`。

| # | 非零 Gap 日期 | HiGHS 默认 `mip_gap` | 严格 `mip_rel_gap=0.0` 目标差 (USD) |
|---:|---|---:|---:|
| 1 | `2017-09-13` | `8.270892e-05` | `0.000e+00` |
| 2 | `2017-09-20` | `7.639219e-05` | `0.000e+00` |
| 3 | `2017-10-10` | `1.834861e-06` | `0.000e+00` |
| 4 | `2017-10-12` | `9.154737e-05` | `0.000e+00` |
| 5 | `2017-10-13` | `2.107118e-06` | `1.128e-09` |
| 6 | `2017-11-01` | `6.509355e-05` | `9.095e-13` |
| 7 | `2017-11-20` | `6.944701e-05` | `1.819e-11` |
| 8 | `2017-11-22` | `9.834935e-05` | `0.000e+00` |
| 9 | `2017-12-13` | `1.640866e-05` | `0.000e+00` |
| 10 | `2017-12-21` | `4.557897e-06` | `0.000e+00` |
| 11 | `2017-12-24` | `8.456672e-05` | `3.638e-12` |

## 5. 三元归因消融与六大场景 V3.1 因果联合对照

### 5.1 三元顺序归因消融（增量节省 USD/日，7 日循环 Block Bootstrap 95% CI）

| 场景（V3.1 零泄露因果生成器） | ① 阈值与均匀节流 (`flat_pacing - myopic`) | ② 滚动日内 CDF 预测 (`pacing - flat_pacing`) | ③ 因果 LP 影子价叠加 (`priced_pacing - pacing`) |
|---|---:|---:|---:|
| `nominal` | `$+2,169.91` [992.14, 3,586.49] | `$+93.37` [11.20, 196.45] | `$+338.55` [175.91, 548.48] |
| `demand_surge` | `$+3,242.59` [1,909.40, 4,845.29] | `$-0.27` [-31.65, 34.82] | `$+52.05` [14.87, 93.91] |
| `slot_reduction` | `$+2,052.12` [740.03, 3,607.83] | `$+39.49` [14.30, 65.78] | `$+200.44` [115.92, 302.89] |
| `freight_rate_spike` | `$+1,693.67` [579.37, 3,037.58] | `$+103.24` [25.19, 201.18] | `$+239.46` [85.72, 436.97] |
| `sailing_cancellation` | `$+1,731.70` [876.46, 2,784.45] | `$+12.58` [-47.54, 74.61] | `$+220.34` [100.82, 377.05] |
| `combined` | `$+1,056.12` [301.61, 2,000.58] | `$-64.93` [-174.13, 2.31] | `$+23.91` [0.91, 55.15] |

### 5.2 六大场景 V3.1 因果联合对照表（日均会计成本 USD / 同目标会计恢复率 %）

| 场景 | `cash_oracle` | `myopic_online` | `online_wave_8h` | `dynamic_budget_pacing` | `rolling_horizon_mpc` | `online_dual_bid_price` | `hybrid_dual_protection` | `priced_pacing` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `nominal` | $18,711.46 (100.0%) | $21,642.66 (0.0%) | $21,352.73 (9.9%) | $19,379.38 (77.2%) | $19,421.30 (75.8%) | $19,463.86 (74.3%) | $19,436.54 (75.3%) | $19,040.82 (88.8%) |
| `demand_surge` | $34,377.26 (100.0%) | $39,297.94 (0.0%) | $38,300.22 (20.3%) | $36,055.61 (65.9%) | $36,240.42 (62.1%) | $36,575.73 (55.3%) | $36,548.75 (55.9%) | $36,003.57 (67.0%) |
| `slot_reduction` | $19,916.56 (100.0%) | $22,887.12 (0.0%) | $22,546.04 (11.5%) | $20,795.52 (70.4%) | $20,838.30 (69.0%) | $21,111.85 (59.8%) | $21,073.23 (61.1%) | $20,595.08 (77.2%) |
| `freight_rate_spike` | $18,711.46 (100.0%) | $21,047.74 (0.0%) | $20,728.89 (13.7%) | $19,250.83 (76.9%) | $19,197.50 (79.2%) | $19,257.30 (76.6%) | $19,183.58 (79.8%) | $19,011.37 (87.2%) |
| `sailing_cancellation` | $20,212.12 (100.0%) | $22,991.35 (0.0%) | $22,600.16 (14.1%) | $21,247.08 (62.8%) | $21,081.91 (68.7%) | $21,154.38 (66.1%) | $21,116.56 (67.5%) | $21,026.73 (70.7%) |
| `combined` | $39,369.41 (100.0%) | $42,745.91 (0.0%) | $42,082.80 (19.6%) | $41,754.73 (29.4%) | $41,155.72 (47.1%) | $41,320.61 (42.2%) | $41,327.16 (42.0%) | $41,730.83 (30.1%) |

## 6. 分层分析：常规日 vs 高需求压力日 & 结构切换期前后

### 6.1 常规日（异常单 < P75）（110 日）

| 策略 | 日均成本 (USD) | 降本 vs Myopic ($/日) | 同目标会计恢复率 % | 经验风险目标比 | 履约率 % | VIP 履约率 % | 过早耗尽率 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| `offline_accounting_oracle` | 17,275.89 | +2,491.00 | 100.00% | 1.13119 | 99.88% | 100.00% | 0.0% |
| `offline_clairvoyant` | 17,861.27 | +1,905.62 | 76.50% | 1.00052 | 98.49% | 96.89% | 0.0% |
| `myopic_online` | 19,766.89 | +0.00 | 0.00% | 1.34132 | 89.14% | 78.47% | 35.5% |
| `dynamic_budget_pacing` | 17,910.22 | +1,856.67 | 74.54% | 1.09581 | 98.30% | 94.16% | 0.0% |
| `nested_protection_emsrb` | 17,932.09 | +1,834.80 | 73.66% | 1.07570 | 97.97% | 93.39% | 0.9% |
| `online_dual_bid_price` | 17,804.89 | +1,962.00 | 78.76% | 1.04517 | 97.17% | 93.51% | 0.9% |
| `rolling_horizon_mpc` | 17,824.37 | +1,942.52 | 77.98% | 1.04142 | 97.60% | 95.07% | 0.0% |
| `hybrid_dual_protection` | 17,809.94 | +1,956.95 | 78.56% | 1.04473 | 97.07% | 93.64% | 0.9% |

### 6.2 高需求压力日（异常单 ≥ P75）（37 日）

| 策略 | 日均成本 (USD) | 降本 vs Myopic ($/日) | 同目标会计恢复率 % | 经验风险目标比 | 履约率 % | VIP 履约率 % | 过早耗尽率 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| `offline_accounting_oracle` | 22,979.38 | +4,239.89 | 100.00% | 1.05041 | 98.98% | 99.38% | 0.0% |
| `offline_clairvoyant` | 23,485.63 | +3,733.64 | 88.06% | 1.00063 | 97.44% | 95.06% | 0.0% |
| `myopic_online` | 27,219.27 | +0.00 | 0.00% | 1.30955 | 76.39% | 63.58% | 73.0% |
| `dynamic_budget_pacing` | 23,747.15 | +3,472.12 | 81.89% | 1.06790 | 97.40% | 95.68% | 0.0% |
| `nested_protection_emsrb` | 23,761.54 | +3,457.73 | 81.55% | 1.06625 | 96.10% | 95.37% | 0.0% |
| `online_dual_bid_price` | 24,395.92 | +2,823.35 | 66.59% | 1.05933 | 91.06% | 78.40% | 13.5% |
| `rolling_horizon_mpc` | 24,168.91 | +3,050.36 | 71.94% | 1.05417 | 93.58% | 86.42% | 0.0% |
| `hybrid_dual_protection` | 24,272.36 | +2,946.91 | 69.50% | 1.06435 | 91.02% | 80.86% | 16.2% |

### 6.3 结构切换前（2017-09，重货高单价期）（25 日）

| 策略 | 日均成本 (USD) | 降本 vs Myopic ($/日) | 同目标会计恢复率 % | 经验风险目标比 | 履约率 % | VIP 履约率 % | 过早耗尽率 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| `offline_accounting_oracle` | 57,339.06 | +11,758.55 | 100.00% | 1.03107 | 97.62% | 99.39% | 0.0% |
| `offline_clairvoyant` | 58,340.28 | +10,757.33 | 91.49% | 1.00060 | 95.67% | 91.49% | 0.0% |
| `myopic_online` | 69,097.61 | +0.00 | 0.00% | 1.46159 | 62.05% | 56.53% | 100.0% |
| `dynamic_budget_pacing` | 59,399.54 | +9,698.07 | 82.48% | 1.08575 | 95.25% | 92.40% | 0.0% |
| `nested_protection_emsrb` | 58,814.68 | +10,282.93 | 87.45% | 1.06467 | 95.46% | 93.92% | 0.0% |
| `online_dual_bid_price` | 59,174.77 | +9,922.84 | 84.39% | 1.04097 | 94.06% | 86.63% | 4.0% |
| `rolling_horizon_mpc` | 58,999.67 | +10,097.94 | 85.88% | 1.04223 | 95.18% | 88.45% | 0.0% |
| `hybrid_dual_protection` | 58,958.57 | +10,139.04 | 86.23% | 1.04138 | 94.41% | 88.75% | 8.0% |

### 6.4 结构切换后（2017-10..2018-01，轻货高单量期）（122 日）

| 策略 | 日均成本 (USD) | 降本 vs Myopic ($/日) | 同目标会计恢复率 % | 经验风险目标比 | 履约率 % | VIP 履约率 % | 过早耗尽率 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| `offline_accounting_oracle` | 10,795.97 | +1,122.31 | 100.00% | 1.18584 | 100.00% | 100.00% | 0.0% |
| `offline_clairvoyant` | 11,272.14 | +646.14 | 57.57% | 1.00051 | 98.67% | 98.43% | 0.0% |
| `myopic_online` | 11,918.28 | +0.00 | 0.00% | 1.16689 | 90.03% | 81.59% | 33.6% |
| `dynamic_budget_pacing` | 11,178.52 | +739.76 | 65.91% | 1.08458 | 98.56% | 95.56% | 0.0% |
| `nested_protection_emsrb` | 11,322.46 | +595.82 | 53.09% | 1.08127 | 97.85% | 93.99% | 0.8% |
| `online_dual_bid_price` | 11,326.37 | +591.91 | 52.74% | 1.06229 | 95.90% | 90.08% | 4.1% |
| `rolling_horizon_mpc` | 11,310.98 | +607.30 | 54.11% | 1.05120 | 96.83% | 94.26% | 0.0% |
| `hybrid_dual_protection` | 11,337.76 | +580.52 | 51.73% | 1.06541 | 95.74% | 90.34% | 4.1% |

### 6.5 因果滚动先验 vs 冻结训练/验证先验消融（应对 2017-10 结构切换）

| 策略 | 冻结先验日均成本 (USD) | 因果滚动30日日均成本 (USD) | 滚动适应成本差 ($/日) | 冻结先验目标 (USD) | 滚动先验目标 (USD) | 目标差 ($/日) |
|---|---:|---:|---:|---:|---:|---:|
| `dynamic_budget_pacing` | 19,335.82 | 19,379.38 | +43.56 | 10,410.71 | 10,382.95 | -27.76 |
| `nested_protection_emsrb` | 19,262.79 | 19,399.36 | +136.57 | 10,211.26 | 10,257.58 | +46.32 |
| `online_dual_bid_price` | 19,349.54 | 19,463.86 | +114.32 | 10,352.66 | 10,051.13 | -301.53 |
| `rolling_horizon_mpc` | 19,305.68 | 19,421.30 | +115.62 | 10,159.09 | 10,010.12 | -148.97 |
| `hybrid_dual_protection` | 19,279.51 | 19,436.54 | +157.03 | 10,399.02 | 10,066.67 | -332.35 |

## 7. 多资源稀缺度敏感性扫描（Regime Sweep，147 测试日样本外，V3.1 因果激增）

| 稀缺度场景 | Accounting Oracle | Myopic | P1 Pacing (AccRec%) | P2 EMSR-b (AccRec%) | P3 Dual (AccRec%) | P4 MPC (AccRec%) | P5 Hybrid (AccRec%) | 最强会计成本策略 | 最强风险目标策略 |
|---|---:|---:|---|---|---|---|---|---|---|
| `budget_0.50x` | $19,070.01 | $22,026.54 | $19,868.38 (73.0%) | $19,658.41 (80.1%) | $20,012.68 (68.1%) | $19,960.47 (69.9%) | $19,993.64 (68.8%) | `nested_protection_emsrb` | `online_dual_bid_price` |
| `budget_0.70x` | $18,782.24 | $21,838.65 | $19,236.91 (85.1%) | $19,197.92 (86.4%) | $19,372.16 (80.7%) | $19,417.98 (79.2%) | $19,334.90 (81.9%) | `nested_protection_emsrb` | `online_dual_bid_price` |
| `budget_0.85x` | $18,742.44 | $21,683.99 | $19,230.54 (83.4%) | $19,263.12 (82.3%) | $19,448.71 (76.0%) | $19,432.53 (76.5%) | $19,400.19 (77.6%) | `dynamic_budget_pacing` | `rolling_horizon_mpc` |
| `budget_1.00x` | $18,711.46 | $21,642.66 | $19,379.38 (77.2%) | $19,399.36 (76.5%) | $19,463.86 (74.3%) | $19,421.30 (75.8%) | $19,436.54 (75.3%) | `dynamic_budget_pacing` | `rolling_horizon_mpc` |
| `budget_1.20x` | $18,693.91 | $21,457.72 | $19,477.49 (71.7%) | $19,664.98 (64.9%) | $19,464.37 (72.1%) | $19,507.57 (70.6%) | $19,422.45 (73.6%) | `hybrid_dual_protection` | `hybrid_dual_protection` |
| `budget_2.00x` | $18,650.98 | $20,295.81 | $19,562.54 (44.6%) | $19,785.62 (31.0%) | $19,429.25 (52.7%) | $19,548.54 (45.4%) | $19,431.08 (52.6%) | `online_dual_bid_price` | `online_dual_bid_price` |
| `slot_reduction_0.50x` | $19,916.56 | $22,887.12 | $20,795.52 (70.4%) | $20,865.37 (68.1%) | $21,111.85 (59.8%) | $20,838.30 (69.0%) | $21,073.23 (61.1%) | `dynamic_budget_pacing` | `rolling_horizon_mpc` |
| `demand_surge_1.65x` | $34,377.26 | $39,297.94 | $36,055.61 (65.9%) | $36,543.34 (56.0%) | $36,575.73 (55.3%) | $36,240.42 (62.1%) | $36,548.75 (55.9%) | `dynamic_budget_pacing` | `rolling_horizon_mpc` |
| `no_standby_buffer` | $19,225.13 | $21,587.96 | $20,315.80 (53.8%) | $20,403.71 (50.1%) | $20,300.23 (54.5%) | $20,331.10 (53.2%) | $20,281.38 (55.3%) | `hybrid_dual_protection` | `rolling_horizon_mpc` |
| `tight_budget_0.70x_slots_0.75x` | $19,217.98 | $22,419.24 | $19,881.85 (79.3%) | $19,825.87 (81.0%) | $20,097.54 (72.5%) | $20,019.29 (75.0%) | $20,089.66 (72.8%) | `nested_protection_emsrb` | `online_dual_bid_price` |

## 8. 验证集锁参记录与诚实边界/负面发现

- **锁参准则**：minimum mean validation risk-adjusted solver objective averaged over nominal (1.00x) and tight (0.70x) budget; tie-break by mean validation total cost（验证集 `172` 日，耗时 `308.39s`，零测试集泄漏，全部 `100` 组候选参数记录均已存档至 JSON）。
  - `dynamic_budget_pacing`（扫描 `18` 组）：val 均目标 `$36,154.96`，nominal 成本 `$62,294.97`，0.70× 紧缩成本 `$62,501.58`。
  - `nested_protection_emsrb`（扫描 `24` 组）：val 均目标 `$35,764.69`，nominal 成本 `$61,975.36`，0.70× 紧缩成本 `$62,132.01`。
  - `online_dual_bid_price`（扫描 `36` 组）：val 均目标 `$35,186.18`，nominal 成本 `$62,299.04`，0.70× 紧缩成本 `$62,442.18`。
  - `rolling_horizon_mpc`（扫描 `6` 组）：val 均目标 `$35,603.82`，nominal 成本 `$62,644.10`，0.70× 紧缩成本 `$63,030.12`。
  - `hybrid_dual_protection`（扫描 `16` 组）：val 均目标 `$35,558.57`，nominal 成本 `$62,358.03`，0.70× 紧缩成本 `$62,238.92`。

### 诚实边界与负面发现
- Same-objective vs cross-objective recovery separation: Against the exact same-objective Offline Accounting Oracle ($18,711.46/day, HiGHS mip_rel_gap=0.0), the five online challengers recover 74.33%–77.21% of the accounting gap vs Myopic ($21,642.66/day). Earlier 92.10%–95.67% figures divided accounting savings by the cross-objective CP-SAT risk-adjusted reference ($19,276.92/day), which optimizes risk-weighted J rather than accounting cost C and is undercut on realized cash cost on 88/147 days by dynamic_budget_pacing; cross-objective ratios are now strictly segregated and never called accounting recovery.
- Solver optimality gap disclosure: On the 147-day nominal panel, OR-Tools CP-SAT terminates OPTIMAL on 135 days and FEASIBLE on 12 days under its 0.25s deterministic budget; SciPy HiGHS with default tolerance exhibits 11 days with non-zero mip_gap (max 9.835e-05), verified via strict mip_rel_gap=0.0 re-solve to shift objective by <= 1.128e-09 USD. Batch/oracle policies report null (not 0.0 ms) for per-order latency.
- 3-way sequential attribution boundary: Decomposing gains on the V3.1 causal generator shows threshold & uniform pacing accounts for the bulk of savings (+$2,169.91/day nominal, 7-day block 95% CI [+$992.14, +$3,586.49]), causal LP shadow prices add +$338.55/day [+$175.91, +$548.48], and rolling intraday CDF forecasting adds +$93.37/day [+$11.20, +$196.45] nominally but turns flat/negative under causal demand surge (-$0.27/day) and combined shock (-$64.93/day) when intraday shape shifts.
- Distribution shift sensitivity (Oct 2017 structural break): DataCo shifts sharply from heavy-cargo exceptions (Sep 2017) to lighter, higher-count exceptions (Oct 2017–Jan 2018). Frozen train/val priors degrade out-of-sample adaptation unless causally updated via a trailing rolling window of completed past days.
- Diminishing complexity returns & convergence under abundant budget: At budget_2.00x ($2,400/day), daily remediation budget rarely binds and policies converge; under severe causal demand surge or combined shock, physical slot scarcity bounds all online controllers.
- Historical reanalysis & autocorrelation scope: This is a retrospective historical_reanalysis on 147 serially correlated public DataCo test days with illustrative Tianjin-to-Europe sample parameters. Primary statistical inference uses 7-day circular block bootstrap 95% CIs under CRN; Wilcoxon p-values are descriptive only and do not imply iid live-deployment guarantees.
