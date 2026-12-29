# SOP-11: ETD & ETA Vessel Schedule Tracking & Proactive Alerting
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Ocean and air Estimated/Actual Time of Departure & Arrival (ETD/ATD/ETA/ATA) monitoring, transshipment connection risk, and customer schedule alerts

## §11.1 ETD / ETA vs ATD / ATA Milestone Definitions
- **ETD (Estimated Time of Departure / 预计开船/起飞时间)** vs **ATD (Actual Time of Departure / 实际开船/起飞时间)**: ETD is the carrier's planned sailing or flight departure; ATD is confirmed only after vessel unberthing or aircraft wheels-up.
- **ETA (Estimated Time of Arrival / 预计到港时间)** vs **ATA (Actual Time of Arrival / 实际到港时间)**: ETA reflects the live carrier schedule plus transit/port congestion updates; ATA is recorded upon vessel berthing or aircraft touchdown.
- **Tracking Cadence**: Operations must reconcile carrier EDI / AIS schedule feeds at least once every **24 hours** for active ocean shipments and every **6 hours** for urgent air or cold-chain shipments.
中文要点（ETD/ETA 与 ATD/ATA 节点定义）：ETD 为预计开船/起飞时间，ATD 为实际离泊/起飞确认时间；ETA 为动态更新的预计到港时间，ATA 为实际靠泊/落地时间。在途海运货件须至少每 24 小时核对一次船司 EDI/AIS 船期，紧急空运或冷链货件每 6 小时复核一次。

## §11.2 Schedule Slippage Thresholds & Transshipment Connection Risk
- **Minor Slippage (<= 24 Hours)**: Log updated ETD/ETA in the TMS and refresh automated customer tracking visibility; no manual escalation required unless tied to a Just-in-Time factory SLA.
- **Moderate Slippage (24–72 Hours)**: Trigger a Schedule Revision Alert within **4 business hours** of carrier notice; inspect destination customs pre-clearance timing and drayage appointments.
- **Severe Slippage (> 72 Hours) or Missed Transshipment Connection**: Immediately escalate to Senior Operations Coordinator; evaluate alternate routing (SOP-02), rollover recovery (SOP-13), or Sea-Air conversion (SOP-15) if total ETA slip threatens > 7 days on critical cargo.
中文要点（船期延误分级与中转衔接风险）：延误 ≤ 24 小时记录系统并更新追踪；延误 24–72 小时须在收到船司通知 4 个工作小时内发出船期预警并同步调整清关与拖车预约；延误超过 72 小时或面临中转港甩船/漏接二程船时，立即升级至高级运营协调员，评估改派（SOP-02）、甩柜恢复（SOP-13）或海空联运（SOP-15）。

## §11.3 Customer & Consignee ETA Communication Protocol
- **Proactive Advisory**: Send revised ETD/ETA notifications to both shipper and destination consignee/broker as soon as verified slippage exceeds **24 hours**, citing carrier vessel/voyage number, cause (e.g., berth congestion, weather omission, port strike), and updated arrival estimate.
- **Downstream Synchronization**: Whenever ETA shifts by >= 48 hours, notify destination customs broker and trucking vendor to reschedule delivery appointments and avoid wasted dry-run trucking fees or missed Free Time planning (SOP-14).
中文要点（船期变更客户沟通规范）：确认船期延误超 24 小时后，须第一时间向发货人、目的港收货人及清关行发送含船名航次、客观原因与最新 ETA 的书面预警；若 ETA 变动 ≥ 48 小时，须同步重排目的港清关与拖车预约，避免产生放空费并提前规划免箱期（SOP-14）。
