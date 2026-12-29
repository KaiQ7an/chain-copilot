# ChainCopilot V3.0.0 | Would you pay for the last slot?

**Recording plan · 2:40** — Read only the blockquotes. Use the timecodes as cut points. Preload the English **ChainCopilot V3.0.0** six-page Maritime Precision workbench (`Executive Overview`, `Shipment Operations`, `Risk Intelligence`, `Decision Optimizer`, `Simulation Lab`, `AI Copilot`) in offline/synthetic demo mode. Use only synthetic manifests and carrier codes (`OCEAN-ALPHA`–`OCEAN-DELTA`); keep any proprietary employer systems off screen.

## 0:00–0:20 · The decision

> During my international freight forwarding internship, I followed air and ocean imports and exports. When a sailing sold out, we had to watch for released space while keeping several customers’ cargo together in a shared container. How long could we afford to wait?

- **0:00** Start on **Executive Overview** (`v3-final-01-overview.png`) and trace the 10-step export workflow. **0:07** Freeze on “Sold out” in **Shipment Operations → Carrier Slot Radar** (`v3-final-02-operations-radar.png`). **0:13** Highlight linked shipments in **Shipment Operations → LCL 3D Consolidation Studio** (`v3-final-02b-operations-lcl.png`).
- **Lower third** · ChainCopilot V3.0.0 · Wait for space or protect the cutoff? | Synthetic example

## 0:20–0:45 · Building a replay

> I built ChainCopilot to replay that decision using public DataCo orders. I separated training, validation and testing by date, leaving nearly ten thousand orders for the final replay. I then added synthetic freight rates, capacity limits and disruptions. That lets me change one operating assumption while keeping the order history fixed.

- **0:20** Show the public order timeline. **0:28** Reveal the three counts and training label gap. **0:37** Overlay synthetic rate and capacity cards.
- **Lower third** · Isolated replay | Train 45,467 · Validation 9,817 · Test 9,766 orders

## 0:45–1:15 · Reading a risk score

> First, which orders deserve attention? In a separate prediction study, I compared raw XGBoost with an isotonic calibration fitted on validation data. Calibration reduced the gap between predicted and observed late rates, while ranking barely changed. Here I can open an order and see which features drove its score. Actionable SHAP separates possible levers from context. It cannot tell me whether changing service would actually prevent a delay.

- **0:45** Open **Risk Intelligence** (`v3-final-03-risk.png`) and expand the Methodology Details benchmark. **0:55** Underline ECE, then AUC. **1:03** Select an order in the triage table. **1:09** Point to both Actionable and Contextual SHAP groups.
- **Lower third** · Separate test, 9,863 orders | ECE 0.0228 → 0.0161 · AUC 0.7732 → 0.7729

## 1:15–1:50 · Choosing an action

> Now watch what happens when I switch from a shortage to a demand surge, then cancel the sailing. A standby slot on that ship becomes useless. The booking model reserves capacity in advance. Once orders are visible, a constraint solver called CP-SAT assigns recovery actions within budget and space limits. For shared containers, I also check loading order and weight balance. A coordinator still confirms space and rates, and a manager must approve a switch to air.

- **1:15 / 1:20 / 1:25** On **Executive Overview**, click through the three one-click disruption scenarios (**Capacity Shortage**, **Demand Surge**, **Sailing Cancellation**) and follow the deep link into **Carrier Slot Radar** (`OCEAN-BETA` vs `OCEAN-GAMMA`) and **Simulation Lab** (`v3-final-05-simulation.png`). **1:30** Cut to **Decision Optimizer** (`v3-final-04-optimizer.png`) showing CP-SAT batch allocation and human approval boundary. **1:38** Cut to **LCL 3D Consolidation Studio** (72/28 blueprint-and-inspector split) to show the 3D loading sequence and Center of Gravity target (`SYN-MCH-04#001`). **1:45** Hold the read-only approval checklist (and optional **AI Copilot** SOP citation + abstention panel, `v3-final-06-copilot.png`).
- **Lower third** · Synthetic scenarios | HiGHS booking → CP-SAT recovery → LCL 72/28 studio → human review

## 1:50–2:20 · Testing the claim

> I found that the original booking model reused test orders. I rebuilt its scenarios from training data and locked the policy after validation. Across seven policies, I compared average cost with the average loss in the worst five percent of days. All three risk weights booked the same twenty-four slots. Under a demand surge, halving the recovery budget turned a cost advantage over the heuristic into a loss.

- **1:50** Cross out test → booking. **1:57** Reveal A–G and the CVaR95 column. **2:05** Stack the three identical bookings. **2:12** Switch to the sensitivity grid, locked policy minus heuristic.
- **Lower third** · Surge | Budget $1,200 → $600 · Mean cost difference −$717.84 → +$299.01/day

## 2:20–2:40 · What survived

> Paid capacity explained the entire saving against unreserved optimization. A more accurate forecast actually increased surge costs. And deciding order by order cost about twenty-four hundred dollars more per day than planning with full daily visibility. My next experiment would reserve budget for later arrivals.

- **2:20** Insert D+ between D and E. **2:26** Show the forecast and surge deltas. **2:32** Replace the full day with an arrival clock. **2:37** Hold on “How much budget should noon leave for dusk?”
- **Lower thirds** · Nominal D → E | 100% capacity in replay · Surge EWMA +$90.91/day · Nominal E sequential vs batch +$2,365.73/day

**Edit references** — [V3.0.0 Technical Report](../Technical-Report-V3.md), [Prediction](../Technical-Report.md#prediction-and-identification), [isolation](../audit/cvar_isolation_95a77d0.md), [A–G](../audit/policy_ablation_95a77d0.md), [budget grid](../audit/sensitivity_95a77d0.md), [forecast and arrivals](../audit/forecast_ablation_05782e8.md), [V3.0.0 integration](../audit/v27_v28_fullstack_integration.md). All dollars are simulated; anonymous practitioner interviews remain pending offline collection (`0` collected to date).
