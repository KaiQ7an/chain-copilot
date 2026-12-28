# CVaR 95a77d0 隔离审计

结论：原实现的 Stage-1 预订读取了随后用于评估的 test 订单及其需求、体积、重量、费用和罚金统计。已在独立 detached 工作树 `v24-cvar-isolated` 增加隔离审计入口；没有安装依赖、提交、推送、合并，亦未修改其他工作树。旧冻结结果 `docs/audit/cvar_stress.json` 和旧 eval 入口逐字保留，原 API 默认仍为历史基线；本次隔离结论及新结果只适用于新入口 `python -m eval.cvar_isolation`。

## 原版证据与数据流（行号均针对 95a77d0）

| 位置 | 证据 |
|---|---|
| `src/reasoning/remediation.py:408–428` | `_load_enriched_panel_cached` 读取 `test.csv` 并按 test interior 日过滤、丰富订单 |
| `src/reasoning/remediation.py:431–439` | 两个公共 loader 返回同一 147 日 test 面板 |
| `src/reasoning/cvar_stress.py:279–289` | 优化场景生成读取两个 test loader，按异常订单数排序并识别重货日 |
| `src/reasoning/cvar_stress.py:298–330` | 从上述 test 日分层抽样，尾部场景也从 test 重货日选择；随后放大同一批订单 |
| `src/reasoning/cvar_stress.py:341–410` | 计算 test 订单体积、重量、采购价分位数及未履约罚金均值，进入场景 `sm/lg` 统计 |
| `src/reasoning/cvar_stress.py:449–450` | `optimize_cvar_buffers` 使用上述场景建立预订 MILP |
| `src/reasoning/cvar_stress.py:839–840,889–903` | 评估再次载入 test 订单，用已求得预订调用日级补救求解器 |
| `src/reasoning/cvar_stress.py:781–817` | 旧压力评估为按日序号决定的固定冲击，不是原封重放 64 个优化场景 |
| `eval/cvar_stress.py:37–42` | eval 直接调用上述 suite，未增加 train/validation 隔离或风险权重选择 |

数据流为 `test.csv → enriched test panel → demand ranking / source-day sampling / class cost statistics → reservation MILP → same test.csv daily evaluation`。现场复核默认 seed=2026、64 场景时，抽到 64 个不同 test 来源日，涉及 4,272 个原始订单；排序及尾部选择更已读取全部 147 日、9,766 个 test 订单。因此不能用“场景经过抽样”作为样本外评估证据。这里证实的是订单和统计泄漏，不声称两阶段的压力场景对象完全相同。

## 隔离协议和复现范围

实现位置：`src/reasoning/cvar_isolation.py:32–80` 为面板检查、train-only 概率拟合和独立压力流；`:93–125` 只读取 train/validation 并锁定预订和权重；`:136–178` 在锁定后首次读取 test，同一订单、冲击和求解后端配对比较。`src/reasoning/cvar_stress.py` 仅抽取可显式传入面板的场景构建函数，并允许显式传入优化场景、评估面板和冲击；显式评估若缺锁定预订会拒绝回落到旧 test 优化路径。

固定候选权重为 `(0, 0.50, 0.85)`。validation 按 nominal 日成本 CVaR95 最小、均值成本最小、alpha 最小的字典序选取；锁定后不在 train+validation 上重拟合，不以 test 指标改选权重。优化使用 64 个 train 场景，PCG64 seed=2026；validation 流 seed=2027，因既定选参只评 nominal 而不影响选参；test 压力流 seed=2028，独立决定需求峰值和取消航班发生日。其他三种固定冲击幅度沿用旧业务假设。所有策略在同一 scenario 下共享 test 日订单和同一冲击，既有启发式和不补救基线也使用这些订单。

原始切分共有 46,026 / 9,863 / 9,863 单，train/validation 原始边界在 2017-03-16 同日，validation/test 在 2017-09-05 同日。每个保留面板去除首末边界日，train 额外采用 validation 首日之前七日的标签成熟间隔；实际保留：

| 阶段 | 日期 | 日数 | 订单数 |
|---|---|---:|---:|
| train | 2015-01-02 至 2017-03-07 | 796 | 45,467 |
| validation | 2017-03-17 至 2017-09-04 | 172 | 9,817 |
| test | 2017-09-06 至 2018-01-30 | 147 | 9,766 |

保留的三段两两日期重叠为 0、订单重叠为 0，同时检查 `order_id` 与原始 `Order Id`；段内重复也拒绝。JSON 中记录精确首末订单时间、订单 ID 集合摘要、输入文件 SHA256、优化来源日、场景摘要、test 冲击序号及各阶段种子。

数据仅为现存公开 DataCo CSV 与已处理 split，读取位置为 `data/`；使用该项目已存在的 `.venv`。未重新下载或重建公共数据切分，未访问企业数据。业务运价、预订费用、容量、利润率和罚金均为原有 illustrative sample 参数。这是已看历史数据的回溯性重分析，不是全新外部验证；不据此声称真实企业收益或统计显著性。

相同预订只求解一次并在对应 alpha 行复用，避免旧 CP-SAT 的 0.25 秒限时造成同一策略的求解噪声。`evaluation_seconds` 是该唯一预订的评估耗时，复用行不代表另一次独立计时；`fit_book_select_seconds` 单列共享准备时间，候选 `solver_ms` 是各自 Stage-1 MILP 时间。旧 CP-SAT 仍有 0.5% gap/0.25 秒上限，跨运行的成本和时间可能小幅变化。本次采用 CP-SAT 日级后端及 HiGHS 预订后端，未更改既有补救算法。

毛利统一按同一冲击订单集合的固定合同销售收入减去采购、补救、SLA、未履约罚金及预订费用，见 `net_gross_margin_pct`、`gross_margin_change_pct`；同场景内可比，跨场景订单量不同，勿把毛利率百分点与利润金额混用。履约率为 `1 - unfulfilled_order_ratio`，不是交付及时率。原 MILP 的 `objective_value_usd` 省略与决策无关的 `(1-alpha)*mean(base buying)` 常数，不能作为跨 alpha 的真实总成本；比较以评估实际总成本为准。

## 回归与兼容性

`tests/test_cvar_isolation.py:38–64` 将现有公开 split 复制到临时目录，拦截任何锁定前的 `test.csv` 读取；第一次锁定后彻底替换 test 文件内容，再次锁定，逐一断言 train 概率、优化场景、全部候选预订、目标值、validation 结果和选中权重相同。扰动回归与正式审计均使用 64 个优化场景。其他新测试覆盖日/两种订单 ID 重叠拒绝、独立随机流可复现、显式场景不调用旧 loader。

最终相关测试为 8 passed；ruff 与 git diff --check 通过。首次未设置旧入口的 `PROCESSED_DIR` 时旧测试有两项因新工作树缺少 processed CSV 而失败，补齐环境变量后全部通过；该配置错误不隐藏。旧冻结 JSON 和 `eval/cvar_stress.py` 与 95a77d0 比较无差异。

最终 64 场景扰动回归及旧接口测试运行耗时 13.87 秒，8 passed、0 skipped。旧冻结 JSON SHA256 为 `f8974e8e67068afeab3352dfebc88c1fe5b5281cdf0abf33521f2af8ab6591f3`，逐字节与基准提交一致；正式结果额外校验所有策略在同场景下订单数、合同收入一致，三个相同预订的风险候选各项成本、未履约率、毛利相同，优化来源日期与 test 日期无交集。

## 复现命令

从新工作树根目录运行（均复用现有环境，不安装）：

```sh
PUBLIC_ROOT=/path/to/public-data-project
"$PUBLIC_ROOT/.venv/bin/python" -m eval.cvar_isolation --processed "$PUBLIC_ROOT/data/processed" --raw "$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" --backend cp_sat --scenarios 64
PROCESSED_DIR="$PUBLIC_ROOT/data/processed" RAW_DATACO_CSV="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" CVAR_PUBLIC_PROCESSED="$PUBLIC_ROOT/data/processed" CVAR_PUBLIC_RAW="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" "$PUBLIC_ROOT/.venv/bin/python" -m pytest -q tests/test_cvar_isolation.py tests/test_cvar_stress.py
"$PUBLIC_ROOT/.venv/bin/ruff" check src/reasoning/cvar_stress.py src/reasoning/cvar_isolation.py eval/cvar_isolation.py tests/test_cvar_isolation.py
git diff --check
git diff --exit-code 95a77d0 -- docs/audit/cvar_stress.json eval/cvar_stress.py
```

## 正式结果

下表由同名 JSON 生成；完整各策略、各场景的逐项成本、未履约率、毛利与耗时保留在 `cvar_isolation_95a77d0.json`。固定对照是 no-remediation、static heuristic、risk-neutral α=0；另保留 α=.5/.85 两个固定候选，避免只呈现选中策略。

选中 α=0.0；所有候选均预订 standby=24，其余为 0，每日费用 $192。三个候选 validation 均值成本 $61535.84、CVaR95 $82607.77，故按预先确定的较小 alpha 决胜。本数据下没有 CVaR 风险权重带来额外收益的证据。

全流程耗时 33.2679 秒，其中拟合、预订及选参 2.4618 秒。三个 Stage-1 MILP 耗时（毫秒）为 [15.36, 11.0, 10.75]。

| 场景 | 策略 | 日均成本 USD | 日成本 CVaR95 USD | 履约率 % | 未履约率 % | 毛利率 % | 毛利变化 pp | 评估秒 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| nominal | 不补救 | 22450.10 | 83512.19 | 60.6492 | 39.3508 | -6.35 | -26.69 | 0.0205 |
| nominal | 静态启发式 | 19549.09 | 71507.03 | 95.7403 | 4.2597 | 7.39 | -12.95 | 0.0546 |
| nominal | 锁定 α=0 / RN / α=.5 / α=.85 | 19279.31 | 67741.43 | 98.1978 | 1.8022 | 8.67 | -11.67 | 5.7317 |
| demand_surge | 不补救 | 40233.95 | 165723.59 | 49.3526 | 50.6474 | -13.09 | -33.44 | 0.0363 |
| demand_surge | 静态启发式 | 36373.09 | 150412.58 | 76.5973 | 23.4027 | -2.24 | -22.59 | 0.1363 |
| demand_surge | 锁定 α=0 / RN / α=.5 / α=.85 | 35657.20 | 147961.34 | 85.5397 | 14.4603 | -0.23 | -20.58 | 3.5554 |
| slot_reduction | 不补救 | 24463.43 | 91338.02 | 43.0678 | 56.9322 | -15.89 | -36.23 | 0.023 |
| slot_reduction | 静态启发式 | 21894.99 | 79735.72 | 73.1927 | 26.8073 | -3.72 | -24.06 | 0.07 |
| slot_reduction | 锁定 α=0 / RN / α=.5 / α=.85 | 20591.27 | 74674.32 | 95.4434 | 4.5566 | 2.46 | -17.88 | 3.8263 |
| freight_rate_spike | 不补救 | 22450.10 | 83512.19 | 60.6492 | 39.3508 | -6.35 | -26.69 | 0.0202 |
| freight_rate_spike | 静态启发式 | 19566.56 | 71730.75 | 95.7198 | 4.2802 | 7.31 | -13.03 | 0.0519 |
| freight_rate_spike | 锁定 α=0 / RN / α=.5 / α=.85 | 19079.14 | 67705.28 | 98.0033 | 1.9967 | 9.62 | -10.72 | 11.4739 |
| sailing_cancellation | 不补救 | 23699.06 | 88527.36 | 47.2660 | 52.7340 | -12.26 | -32.6 | 0.0223 |
| sailing_cancellation | 静态启发式 | 20834.57 | 77834.01 | 83.7088 | 16.2912 | 1.3 | -19.04 | 0.0623 |
| sailing_cancellation | 锁定 α=0 / RN / α=.5 / α=.85 | 20901.41 | 78403.97 | 85.1628 | 14.8372 | 0.99 | -19.35 | 5.5412 |

负面结果保留：取消航班场景中，锁定策略的均值成本与 CVaR95 均高于静态启发式，毛利率也更低；需求激增场景中锁定策略的毛利率仍为负。更高风险权重没有改善，因为本次三个候选的预订完全相同。没有对这些 test 结果重新选参、改阈值或增添候选。

范围限制：正式复现覆盖完整 147 个 test 日、5 种压力、5 个固定策略及 validation-selected 别名；没有重新生成数据切分、执行全仓库测试或运行 API/UI 集成，不涉及企业数据与全新外部验证。
