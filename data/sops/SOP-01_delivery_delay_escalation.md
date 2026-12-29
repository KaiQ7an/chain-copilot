# SOP-01: Delivery Delay Risk Escalation Protocol
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Cross-border and domestic fulfillment shipments monitored by ChainCopilot (All lanes, Standard/Express/Cold Chain)

## §1.1 Purpose & Scope
This Standard Operating Procedure (SOP-01) defines proactive risk thresholds and mandatory escalation workflows for all cross-border and domestic fulfillment shipments monitored by ChainCopilot.
适用范围：本标准操作规程规定跨境及国内履约货件的延误风险分级阈值与强制升级处理流程。

## §1.2 Risk Tier Definitions
- **Low Risk (Predicted Delay Probability < 0.40)**: Standard automated tracking. No manual intervention required.
- **Medium Risk (0.40 <= Probability < 0.70)**: Automated alert routed to the regional operations queue. Operations specialist must review carrier handoff status within 12 hours.
- **High Risk (Probability >= 0.70)**: Immediate escalation triggered. Operations must evaluate carrier rerouting (see SOP-02) within 4 hours and prepare proactive customer notification (see SOP-03).
中文要点（风险分级）：低风险（预测延误概率 < 40%）采用自动追踪；中风险（40% ≤ 概率 < 70%）需在 12 小时内由区域运营专员复核承运商交接状态；高风险（概率 ≥ 70%）须立即升级，4 小时内评估承运商改派（SOP-02）并准备主动客户预警（SOP-03）。

## §1.3 Escalation Ownership & SLA
- **Corporate & Cold Chain Orders (High Risk)**: Must be escalated immediately to the Senior Fulfillment Coordinator and Account Manager.
- **Port Congestion > 0.80 or Warehouse Dispatch > 36 Hours**: Flag shipment for root-cause inspection even if total risk score is in the Medium tier.
- All escalation actions must be logged against the `order_id` with timestamp, root-cause factors (SHAP attribution), and chosen mitigation.
中文要点（升级归属与时效）：高风险企业大客户（Corporate）与冷链（Cold Chain）订单必须立即升级至高级履约协调员与客户经理；若港口拥堵指数 > 0.80 或仓库发运积压 > 36 小时，即使处于中风险等级也须标记根因排查，并按订单号记录时间、根因归因与缓解措施。
