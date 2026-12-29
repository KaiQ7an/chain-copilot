# SOP-02: Carrier Rerouting & Express Upgrade Policy
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Pre-line-haul carrier rerouting, express tier upgrades, and regional carrier budget authority limits

## §2.1 Eligibility for Carrier Rerouting
Orders classified as **High Risk (Probability >= 0.70)** or delayed at origin dispatch for more than **36 hours** are eligible for carrier rerouting or service-tier upgrade prior to final line-haul departure.
中文要点（承运商改派资格）：高风险订单（延误概率 ≥ 70%）或始发地发运滞留超过 36 小时的货件，在干线发运前具备承运商改派或服务等级升级资格。

## §2.2 Budget Authority Limits
- **Tier 1 (Up to USD $35 extra cost)**: Operations Specialist may auto-approve rerouting via the OR-Tools Rerouting Optimizer without manager sign-off.
- **Tier 2 (USD $35.01 to USD $60 extra cost)**: Permitted for Corporate segment orders or orders with value >= USD $1,000; requires Shift Supervisor approval.
- **Tier 3 (Above USD $60, e.g., Same-Day Dedicated Air)**: Restricted to Cold Chain Goods, VIP Corporate SLAs, or orders >= USD $2,000 with Regional Operations Manager sign-off.
中文要点（预算审批权限）：一级权限（额外费用 ≤ 35 美元）由运营专员自动审批；二级权限（35.01 至 60 美元）适用于企业客户或货值 ≥ 1,000 美元订单，须经值班主管审批；三级权限（超过 60 美元，如当日专机空运）仅限冷链、VIP 企业协议或货值 ≥ 2,000 美元订单，须经区域运营经理审批。

## §2.3 Regional Carrier Preferences
- For **Southeast Asia, East Asia, and Oceania** lanes, prioritize `CAR-REG-04` (APAC SmartHub Regional Courier) when budget is between USD $32 and $44, as it provides 3 days of transit savings at lower cost than global air charters.
- If no carrier satisfies both the budget cap and daily capacity constraint, retain the current carrier and execute proactive customer compensation under SOP-03.
中文要点（区域承运商偏好）：东南亚、东亚及大洋洲航线在预算 32–44 美元区间优先选用区域承运商 `CAR-REG-04`（可节省 3 天时效）；若无承运商同时满足预算上限与每日运力约束，则维持原承运商并按 SOP-03 执行主动客户赔付。
