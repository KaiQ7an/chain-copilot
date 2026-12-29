# Decision-Making Under Uncertainty: From Global Logistics to Motorsport Strategy

**ChainCopilot V3.0.0 · Applied AI and operations research · Retrospective six-page decision workbench**

Would you pay for the last slot on a ship that might never sail? I built **ChainCopilot V3.0.0**, a freight decision simulator and six-page Maritime Precision workbench, to find out when a reservation earns its fee. The most revealing experiment replaced my forecasting model with a fixed booking rule. **It matched the model on every test day.**

## From the forwarding desk

During my international freight forwarding internship, I monitored space releases for air and ocean import and export work. A missed cutoff could affect several customers sharing one container. Waiting kept a cheaper option open, but a late switch could consume the budget needed for the next shipment.

I reconstructed this trade-off using public DataCo orders and synthetic rates, shipment dimensions, approvals and disruptions. No proprietary employer records, live carrier credentials, or realized enterprise savings are represented. An anonymous bilingual practitioner validation questionnaire is finalized and ready for offline field collection (**0 interviews collected to date**).

## One question across two projects

How much flexibility should I keep for the next decision? This is my design comparison with GridPulse. The racing column describes the strategy questions I would test. All measured results below belong to ChainCopilot.

| Method | ChainCopilot | GridPulse · motorsport analogue |
|---|---|---|
| Prediction | Which orders may be late? | How quickly will lap pace decay? |
| Monte Carlo | Sample demand shocks | Sample safety-car timing |
| Scarce resources | Slots and recovery budget | Tyre sets and pit windows |
| Dynamic decisions | Wait, reroute or split | Pit now or extend a stint |
| Risk | Tail cost of disruption | Exposure to a badly timed stop |
| Historical replay | Reveal orders in time order | Reveal laps in race order |
| Objective | Limit cost while tracking fulfillment | Minimize race time under uncertainty |

## How a recommendation is made (V3.0.0 Six-Page Workbench)

1. **Executive Overview & Triage (`Executive Overview` / `Risk Intelligence`)** — Three one-click disruption scenarios (**Capacity Shortage**, **Demand Surge**, **Sailing Cancellation**) open structured five-part decision packets anchored to the 10-step export workflow. Calibrated XGBoost flags orders for review while TreeSHAP separates actionable levers from contextual features; the allocation study fits its own failure rates strictly on training data.
2. **Reserve & Stress Test (`Simulation Lab`)** — A HiGHS mixed-integer model (`mip_rel_gap = 0.0`) buys contingency capacity before demand is known, balancing expected loss and $\text{CVaR}_{0.95}$ (the mean loss in the worst 5% of modeled days) under strict train/validation/test isolation alongside Two-Stage SAA and Validation audits.
3. **Recover & Consolidate (`Decision Optimizer` / `Shipment Operations` / `AI Copilot`)** — OR-Tools CP-SAT allocates feasible actions against shared budgets, slots, and approval limits. **Shipment Operations** integrates the read-only **Carrier Slot Radar** (`OCEAN-ALPHA`–`OCEAN-DELTA`, zero auto-booking) and the **LCL 3D Consolidation Studio** (desktop 72/28 canvas-and-inspector split, 3D isometric + 2D orthographic blueprints, Center-of-Gravity target, CTU Code dunnage, and LCL-vs.-FCL breakeven). **AI Copilot** provides deterministic-first multilingual SOP citations with a raw-score abstention gate. People verify the quote, cutoff, cargo constraints, and authorization before any execution.

## Evidence that changed my design

The isolated replay used **45,467 training, 9,817 validation and 9,766 test orders**. The test spans 147 days. Costs are modeled USD per day. Each row uses its own stated comparison.

| Experiment | Result | Interpretation |
|---|---|---|
| [Prediction](../Technical-Report.md#prediction-and-identification) · separate 9,863-order test | Raw → calibrated ECE 0.0228 → 0.0161, AUC 0.7732 → 0.7729 | Better probability agreement with little change in ranking |
| [A–G](../audit/policy_ablation_95a77d0.md) · surge, D → E | Fulfillment 75.03% → 85.50%, E margin −0.28% | Service improved while margin stayed negative |
| [Capacity control](../audit/forecast_ablation_05782e8.md) · nominal | E − D = −$686.37, E − fixed 24 slots = $0.00 | Paid capacity explained 100% of this saving |
| [Forecast](../audit/forecast_ablation_05782e8.md) · rolling EWMA vs static mean | Daily exception MAE 6.48 → 5.55 orders, surge cost +$90.91 | Cheaper bookings left expensive shortages |
| [Tail study](../audit/tail_cvar_05782e8.md) · surge, cap 24 → 100, budget $1,200 | Booking 24 → 42, margin −0.23% → +0.62%, nominal cost +$133.81 | Extra protection has a quiet-day price |
| [Arrival replay](../audit/forecast_ablation_05782e8.md) · nominal E, sequential vs full day | +$2,365.73, fulfillment −12.30 percentage points | Early spending left later orders stranded |

## Why I kept the failures

Tracing the [legacy booking inputs](../audit/cvar_isolation_95a77d0.md) exposed test orders in scenario construction. I rebuilt scenarios from training alone, selected on validation and checked that removing test data left bookings unchanged. The [last slot](../audit/cvar_weight_diagnostic_95a77d0.md) cost $8 and reduced expected recovery cost by $63.38. Even the risk-neutral model wanted it. Changing risk weights could add nothing at that cap.

The next test I would run reserves part of the budget for later arrivals and compares it against sequential spending on the same order streams.

**Engineering (V3.0.0)** · Python 3.11, FastAPI (**26 OpenAPI 3.1 paths** across 7 tags), OR-Tools CP-SAT, HiGHS, React 19, and TypeScript. Fingerprint-keyed `lock_policy` caching cut isolated stress-simulation p50 latency by **-90.6%** (`1,160.40 ms → 108.54 ms`, `10.7×` faster on 22d synthetic parity; real DataCo 37d `3,196.4 ms → 595.2 ms`). [Lazy loading and vendor splitting](../audit/frontend_bundle_split_05782e8.md) reduced the largest raw JavaScript chunk from `935.44 kB` to **`305.05 kB`** (`0` chunk warnings), with **200 passing backend tests** (`0` skipped under real DataCo config) and Round 7 six-page UI sign-off (`APPROVED`, 320px–1920px responsive verified). [CI](../../.github/workflows/ci.yml) checks Ruff, pytest, and the frontend build.

**Companion documents** · [11-Section Technical Report V3.0.0](../Technical-Report-V3.md) · [112+8 Metric Fact-Check](../audit/v30_report_factcheck.md) · [2:40 Demo Video Script](demo_video_script_v3.md) · [Interview Defense Q&A](masters_interview_defense_qa.md)

## 中文摘要

我把国际货代实习中等放舱、保截单与拼箱协调的取舍做成 **ChainCopilot V3.0.0** 六页决策工作台与历史回放研究（Executive Overview / Shipment Operations / Risk Intelligence / Decision Optimizer / Simulation Lab / AI Copilot）。加入固定满订对照后，原先归给预测的节省全部可由付费容量解释；逐单决策进一步暴露了早间预算耗尽的问题；工程侧将隔离仿真 p50 从 1,160.40 ms 降至 108.54 ms 并完成 200 项后端测试与六页 UI 终审签收。下一步将测试为晚到订单保留预算的策略并推进线下匿名从业者访谈（当前已备问卷、采集数为 0）。所有成本均为模拟结果。
