# SOP-01: Delivery Delay Risk Escalation Protocol

## §1.1 Purpose & Scope
This Standard Operating Procedure (SOP-01) defines proactive risk thresholds and mandatory escalation workflows for all cross-border and domestic fulfillment shipments monitored by ChainCopilot.

## §1.2 Risk Tier Definitions
- **Low Risk (Predicted Delay Probability < 0.40)**: Standard automated tracking. No manual intervention required.
- **Medium Risk (0.40 <= Probability < 0.70)**: Automated alert routed to the regional operations queue. Operations specialist must review carrier handoff status within 12 hours.
- **High Risk (Probability >= 0.70)**: Immediate escalation triggered. Operations must evaluate carrier rerouting (see SOP-02) within 4 hours and prepare proactive customer notification (see SOP-03).

## §1.3 Escalation Ownership & SLA
- **Corporate & Cold Chain Orders (High Risk)**: Must be escalated immediately to the Senior Fulfillment Coordinator and Account Manager.
- **Port Congestion > 0.80 or Warehouse Dispatch > 36 Hours**: Flag shipment for root-cause inspection even if total risk score is in the Medium tier.
- All escalation actions must be logged against the `order_id` with timestamp, root-cause factors (SHAP attribution), and chosen mitigation.
