# 95a77d0 独立七组消融审计

这是现有公开 DataCo 的历史重分析，不是企业试验或新的外部验证。共同基线为 95a77d0；本工作只新增名称含 ablation 的文件，未修改来源工作树、服务、原版算法入口与冻结结果。没有安装、提交、推送、合并或部署。运行不启动网络服务，不使用端口；重跑输出位于独立 `replay-run`。

## 协议与信息边界

完整沿用隔离审计的时间切分、七日标签成熟间隔、64 场景、PCG64 2026/2027/2028、alpha=(0,.5,.85)、validation nominal 日成本 CVaR95/均值/较小 alpha 的字典序选参及五种冲击。训练 2015-01-02—2017-03-07，共 796 日 45,467 单；验证 2017-03-17—2017-09-04，共 172 日 9,817 单；测试 2017-09-06—2018-01-30，共 147 日 9,766 单。阶段日期与两种订单 ID 均检查无重叠。

先拟合训练期风险频率，生成训练场景，求全部候选预订、validation 选 alpha，并锁定 E 预测及预订，之后首次读取 test。原始 DataCo outcome 列仅用于训练 ID 的风险估计，当前订单 enriched 特征白名单不使用交付结果。新增回归禁止锁定期间读取 test；销毁 test CSV 后重新锁定，训练率、场景、E 预测与预订、所有风险候选预订/目标、validation 和选中 alpha 不变。另对 enrich 输入中的未来标签做破坏，输出不变。

所有策略使用同一日的完整订单、已知冲击、primary arrival allocation、订单属性与训练率，补救在日末批处理；D–G 看得到同日稍晚到达订单，故**不是在线实时无前视证明**。训练锁定阶段与未来 test 严格隔离，测试期间不滚动重训、不读未来日。测试冲击由 seed=2028 的独立共享流决定，nominal / demand_surge / slot_reduction / freight_rate_spike / sailing_cancellation 幅度原样沿用。

## 七组真实实现

| 组 | 实现与差异 |
|---|---|
| A | primary allocation 后不补救、不预订；用于无干预对照 |
| B | 以到达时刻与订单 ID 顺序执行 A→B→D→E→C→F 的固定业务规则，选择第一个资源可行的动作；不预订。它是明确的新固定业务规则，并非冒称原有旧 static heuristic |
| C | 所有可行动作按相对未履约目标损失的边际节省全局降序排列，依次提交可行动作；不预订。不调用优化器，不冒称旧 static heuristic |
| D | 真实 OR-Tools CP-SAT 二进制分配，零预订 |
| E | 训练场景中 63 个 nominal 分层样本的 small/large 需求、采购/SLA/体积/重量等均值，构成单一确定性期望值预测；真实 HiGHS MILP 预订，随后真实 CP-SAT 补救。是截距型历史均值预测，不声称使用 ML、外部预测或观测未来需求 |
| F | 真实 64 场景两阶段 HiGHS MILP，alpha=0；63 nominal + 1 既定 2.2 倍需求尾部，随后真实 CP-SAT 补救 |
| G | 同一 64 场景、带 eta/z 尾部风险线性约束的真实 mean/CVaR MILP；alpha=.0/.5/.85 在 validation 选参，随后真实 CP-SAT 补救 |

CP-SAT 单线程、random_seed=2026、relative gap=.005，独立副本改为 max_deterministic_time=.25；其余日级目标和业务参数不变。此时间是确定性计算工作量，不等于 0.25 秒。返回 FEASIBLE 的日不能宣称全局最优；逐日状态保存在 JSON。F/G 的 Stage-1 仍为类别聚合补救近似 MILP，与 test 的详细订单级 CP-SAT 不是同一个模型，不能声称严格端到端随机整数最优。

E/F/G 都能从相同上限和价格表购买同一预订资源，最终均买 standby=24，其余为零，每日 $192。D 不预订，A–C 也不预订；因此 D→E 同时引入预测和付费资源，**不是严格只改变预测的单因素消融**，不能把差异全归因于预测精度。E→F 改变确定性期望值与场景分布，F→G 只改变风险权重选择。

## 共同成本、动作与约束

相同订单、primary 容量、基础补救容量、每日 $1,200 补救预算、审批限额和动作生成器；预订按同一容量上限、收费和取消规则增加资源。动作 A/B/C/D/E/F 为 wait standby / alt carrier / spot / next sailing / split express / air，另有未履约；不额外给某组隐含运力或免单。A 主动不补救是策略定义。

总成本 = 已发货采购 + 额外补救 + SLA + 未履约罚金 + 预订费用。固定合同收入取该场景全部订单，包括未履约；毛利金额=合同收入−总成本，毛利率=毛利/合同收入。履约率=1−未履约订单占比，不是及时交付率。日损失定义为总运营成本，CVaR95 是离散经验分布最坏 5% 的分数加权均值，**不是负毛利 CVaR**。这些是原隔离审计的 sample 参数与合成海运映射，不是观测企业损益。

每组每测试日检查 primary slot/CBM 非负余量、动作 slot、reserved/unreserved spot/air、air kg、预算、主管/经理审批、订单无重复且完整分区、成本恒等式；共 5×7×147=5,145 个 policy-days。完整 JSON 保存逐日会计与求解状态，任何约束检查失败即中止运行。日级目标仍沿用既有模型，不另改目标以追逐 test 指标。

## 实测结果

准备（拟合、验证、预订）耗时 2.7969 秒，全流程 112.2911 秒。下表总成本覆盖完整 147 日；耗时为每组独立实际评估墙钟秒，不含共享准备，各 E/F/G 都真实重新求解而非复用另一组计时。Stage-1 MILP 耗时在 bookings 中独立记录。日成本 CVaR 的旧优化 objective 常数省略问题不影响这里实际会计总成本比较。

| 场景 | 组 | 总成本 USD | 日均成本 USD | 履约率 % | 毛利 USD | 毛利率 % | 日损失 CVaR95 USD | 评估秒 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| nominal | A | 3300164.52 | 22450.10 | 60.6492 | -196987.53 | -6.3479 | 83512.19 | 0.0222 |
| nominal | B | 2988730.83 | 20331.50 | 94.9621 | 114446.16 | 3.6880 | 77480.52 | 0.0963 |
| nominal | C | 3107741.83 | 21141.10 | 81.8452 | -4564.84 | -0.1471 | 77489.84 | 0.1279 |
| nominal | D | 2934603.87 | 19963.29 | 93.2828 | 168573.12 | 5.4323 | 72688.76 | 2.5722 |
| nominal | E | 2833707.64 | 19276.92 | 98.2285 | 269469.35 | 8.6837 | 67741.43 | 5.7992 |
| nominal | F | 2833707.64 | 19276.92 | 98.2285 | 269469.35 | 8.6837 | 67741.43 | 5.6204 |
| nominal | G | 2833707.64 | 19276.92 | 98.2285 | 269469.35 | 8.6837 | 67741.43 | 5.7885 |
| demand_surge | A | 5914390.76 | 40233.95 | 49.3526 | -684760.57 | -13.0939 | 165723.59 | 0.0418 |
| demand_surge | B | 5577780.10 | 37944.08 | 76.4097 | -348149.91 | -6.6573 | 160553.81 | 0.2843 |
| demand_surge | C | 5665945.69 | 38543.85 | 62.7844 | -436315.50 | -8.3431 | 158255.29 | 0.2557 |
| demand_surge | D | 5476112.16 | 37252.46 | 75.0303 | -246481.97 | -4.7132 | 154485.97 | 3.6275 |
| demand_surge | E | 5244461.58 | 35676.61 | 85.5034 | -14831.39 | -0.2836 | 148069.99 | 4.0492 |
| demand_surge | F | 5244461.58 | 35676.61 | 85.5034 | -14831.39 | -0.2836 | 148069.99 | 3.9923 |
| demand_surge | G | 5244461.58 | 35676.61 | 85.5034 | -14831.39 | -0.2836 | 148069.99 | 3.9753 |
| slot_reduction | A | 3596124.88 | 24463.43 | 43.0678 | -492947.89 | -15.8853 | 91338.02 | 0.0250 |
| slot_reduction | B | 3388267.08 | 23049.44 | 72.6602 | -285090.09 | -9.1870 | 86207.04 | 0.1636 |
| slot_reduction | C | 3379023.07 | 22986.55 | 69.7317 | -275846.08 | -8.8892 | 85098.86 | 0.1504 |
| slot_reduction | D | 3271950.11 | 22258.16 | 72.8855 | -168773.12 | -5.4387 | 81063.45 | 3.4670 |
| slot_reduction | E | 3028966.76 | 20605.22 | 95.4434 | 74210.23 | 2.3914 | 74928.44 | 3.6985 |
| slot_reduction | F | 3028966.76 | 20605.22 | 95.4434 | 74210.23 | 2.3914 | 74928.44 | 3.5906 |
| slot_reduction | G | 3028966.76 | 20605.22 | 95.4434 | 74210.23 | 2.3914 | 74928.44 | 3.5601 |
| freight_rate_spike | A | 3300164.52 | 22450.10 | 60.6492 | -196987.53 | -6.3479 | 83512.19 | 0.0216 |
| freight_rate_spike | B | 2988772.33 | 20331.78 | 94.9621 | 114404.66 | 3.6867 | 77480.52 | 0.0942 |
| freight_rate_spike | C | 3027913.27 | 20598.05 | 89.8116 | 75263.72 | 2.4254 | 76046.16 | 0.0881 |
| freight_rate_spike | D | 2911804.78 | 19808.20 | 94.0405 | 191372.21 | 6.1670 | 72588.93 | 0.9637 |
| freight_rate_spike | E | 2805515.02 | 19085.14 | 97.9930 | 297661.97 | 9.5922 | 67705.28 | 12.5496 |
| freight_rate_spike | F | 2805515.02 | 19085.14 | 97.9930 | 297661.97 | 9.5922 | 67705.28 | 12.6137 |
| freight_rate_spike | G | 2805515.02 | 19085.14 | 97.9930 | 297661.97 | 9.5922 | 67705.28 | 12.9171 |
| sailing_cancellation | A | 3483762.34 | 23699.06 | 47.2660 | -380585.35 | -12.2644 | 88527.36 | 0.0257 |
| sailing_cancellation | B | 3213794.65 | 21862.55 | 82.8179 | -110617.66 | -3.5647 | 84713.53 | 0.1364 |
| sailing_cancellation | C | 3291310.50 | 22389.87 | 69.3733 | -188133.51 | -6.0626 | 83025.59 | 0.1322 |
| sailing_cancellation | D | 3130770.05 | 21297.76 | 81.8042 | -27593.06 | -0.8892 | 79752.07 | 3.2771 |
| sailing_cancellation | E | 3072242.27 | 20899.61 | 85.2038 | 30934.72 | 0.9969 | 78403.97 | 5.1973 |
| sailing_cancellation | F | 3072242.27 | 20899.61 | 85.2038 | 30934.72 | 0.9969 | 78403.97 | 5.1054 |
| sailing_cancellation | G | 3072242.27 | 20899.61 | 85.2038 | 30934.72 | 0.9969 | 78403.97 | 5.1875 |

## 配对差异与负面发现

相同日、相同冲击订单数和合同收入逐日一致才允许配对。JSON 包含每场景全部 21 对（共 105 对）的逐日成本差、均值差、总差、成本较低/相同/较高日数、履约/毛利百分点差和 CVaR 差；下表为相邻组比较。差值方向均为后一组减前一组，负成本差表示改善；CVaR 差是各自风险值之差，不是“成本差的 CVaR”。不提供显著性或因果结论。

| 场景 | 比较 | 日均成本差 USD | 总成本差 USD | 履约差 pp | 毛利差 pp | 日损失 CVaR95 差 USD |
|---|---|---:|---:|---:|---:|---:|
| nominal | B-A | -2118.60 | -311433.69 | 34.3129 | 10.0360 | -6031.67 |
| nominal | C-B | 809.60 | 119011.00 | -13.1169 | -3.8351 | 9.32 |
| nominal | D-C | -1177.81 | -173137.96 | 11.4376 | 5.5794 | -4801.08 |
| nominal | E-D | -686.37 | -100896.23 | 4.9457 | 3.2514 | -4947.33 |
| nominal | F-E | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| nominal | G-F | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| demand_surge | B-A | -2289.87 | -336610.66 | 27.0571 | 6.4366 | -5169.78 |
| demand_surge | C-B | 599.77 | 88165.59 | -13.6254 | -1.6859 | -2298.52 |
| demand_surge | D-C | -1291.38 | -189833.53 | 12.2459 | 3.6300 | -3769.32 |
| demand_surge | E-D | -1575.85 | -231650.58 | 10.4731 | 4.4296 | -6415.98 |
| demand_surge | F-E | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| demand_surge | G-F | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| slot_reduction | B-A | -1414.00 | -207857.80 | 29.5925 | 6.6982 | -5130.97 |
| slot_reduction | C-B | -62.88 | -9244.01 | -2.9285 | 0.2979 | -1108.19 |
| slot_reduction | D-C | -728.39 | -107072.96 | 3.1538 | 3.4504 | -4035.41 |
| slot_reduction | E-D | -1652.95 | -242983.35 | 22.5579 | 7.8301 | -6135.01 |
| slot_reduction | F-E | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| slot_reduction | G-F | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| freight_rate_spike | B-A | -2118.31 | -311392.19 | 34.3129 | 10.0346 | -6031.67 |
| freight_rate_spike | C-B | 266.26 | 39140.94 | -5.1505 | -1.2613 | -1434.36 |
| freight_rate_spike | D-C | -789.85 | -116108.49 | 4.2290 | 3.7416 | -3457.24 |
| freight_rate_spike | E-D | -723.06 | -106289.76 | 3.9525 | 3.4252 | -4883.65 |
| freight_rate_spike | F-E | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| freight_rate_spike | G-F | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| sailing_cancellation | B-A | -1836.51 | -269967.69 | 35.5519 | 8.6997 | -3813.83 |
| sailing_cancellation | C-B | 527.32 | 77515.85 | -13.4446 | -2.4980 | -1687.94 |
| sailing_cancellation | D-C | -1092.11 | -160540.45 | 12.4309 | 5.1734 | -3273.52 |
| sailing_cancellation | E-D | -398.15 | -58527.78 | 3.3995 | 1.8861 | -1348.10 |
| sailing_cancellation | F-E | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |
| sailing_cancellation | G-F | 0.00 | 0.00 | 0.0000 | 0.0000 | 0.00 |

验证集选中 alpha=0；三个权重 validation 结果相同，较小 alpha 决胜。E/F/G 在所有场景的逐日非计时结果相同，**无证据表明随机规划或 CVaR 相对简单均值预测产生额外收益**。贪心 C 在 nominal、需求激增、运价上涨及航班取消下均值成本高于业务规则 B；不能假设“更复杂必更好”。E/F/G 在需求激增下毛利仍为负。

旧冻结 `docs/audit/cvar_stress.json` 和旧 eval/src 与 95a77d0 字节一致。上轮隔离审计与结果逐字复制保存为 `isolation_reference_ablation.md/.json`：包括取消航班下锁定方案比旧 static heuristic 更贵且 CVaR 更差、需求激增毛利为负、风险权重无增益等负面发现。本次 B/C 定义与旧 static heuristic 不同，CP-SAT 确定性限时也不同，不能把新旧表直接当成同一实验或用新结果删除旧负面结论。

## 复现、测试及范围

```sh
PUBLIC_ROOT=/path/to/public-data-project
"$PUBLIC_ROOT/.venv/bin/python" -m eval.policy_ablation --processed "$PUBLIC_ROOT/data/processed" --raw "$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" --out docs/audit/policy_ablation_95a77d0.json
# 独立重跑（自行建立专属临时目录，不占端口）
mkdir -p replay-run
"$PUBLIC_ROOT/.venv/bin/python" -m eval.policy_ablation --processed "$PUBLIC_ROOT/data/processed" --raw "$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" --out replay-run/replay_ablation.json
"$PUBLIC_ROOT/.venv/bin/python" -m eval.replay_ablation docs/audit/policy_ablation_95a77d0.json replay-run/replay_ablation.json --out docs/audit/replay_ablation_95a77d0.json
CVAR_PUBLIC_PROCESSED="$PUBLIC_ROOT/data/processed" CVAR_PUBLIC_RAW="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" "$PUBLIC_ROOT/.venv/bin/python" -m pytest -q tests/test_policy_ablation.py tests/test_isolation_ablation.py
"$PUBLIC_ROOT/.venv/bin/ruff" check eval/*ablation.py src/reasoning/*ablation* tests/*ablation*
git diff --check
git diff --exit-code 95a77d0 -- docs/audit/cvar_stress.json eval/cvar_stress.py src/reasoning/cvar_stress.py src/reasoning/remediation.py
```

10 passed、0 skipped（6.99 秒）；ruff 与 diff 检查通过。没有运行全仓库/API/UI 集成。只复用已存在 `.venv` 与公开数据，未重新下载或重建 split。两个完整独立进程的可复现比较见 `replay_ablation_95a77d0.json`；仅忽略列明的计时字段，比较包括所有逐日指标、状态、预订、选参、场景与配对差异。数据 SHA256 位于正式结果，Python/依赖版本与源码 SHA256 位于 replay 审计。跨场景订单量/合同收入不同，不做跨场景配对；未来企业部署、在线到达、预测精度提升与外部泛化均未验证。

发布版仅将数据路径改为相对路径。重放清单保留原始摘要 original_sha256，并以 sha256 标出路径处理后的摘要。
