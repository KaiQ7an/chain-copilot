# SOP-04: Cross-Border Customs Clearance Exception Handling
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Cross-border import/export customs pre-clearance screening, commercial document discrepancies, and customs hold escalation

## §4.1 High-Complexity Customs Screening
Shipments with `customs_complexity_score >= 0.70` or high-value **Electronics / Industrial Parts** moving under **DDP (Delivered Duty Paid)** must undergo pre-arrival document verification 24 hours before port arrival.
中文要点（高复杂度清关预审）：清关复杂度评分 ≥ 0.70 或以 DDP（完税后交货）运输的高价值电子产品/工业零部件，须在抵港前 24 小时完成到港前单证预审。

## §4.2 Missing Commercial Invoice or HS Code Discrepancy
- Immediately place the shipment in `CUSTOMS_HOLD_REVIEW` status.
- Request corrected Commercial Invoice, Packing List, and verified 6-digit/10-digit HS Code from the shipper within **6 business hours**.
- Under **DDP**, the seller/logistics operator bears responsibility for import duties, taxes, and brokerage clearance delays.
- Under **DAP / FOB**, notify the consignee (buyer) immediately that buyer-side customs broker action is required to prevent demurrage charges.
中文要点（商业发票缺失或 HS 编码不符）：立即置为 `CUSTOMS_HOLD_REVIEW` 状态，并在 6 个工作小时内向发货人索要更正后的商业发票、装箱单及核实后的 6 位/10 位 HS 编码（海关税则号）。DDP 下由卖方/物流商承担进口税费与清关延误责任；DAP/FOB 下须立即通知收货人（买方）安排清关行介入以避免滞港费。

## §4.3 Demurrage & Detention Prevention
If customs hold exceeds **48 hours** at destination port, escalate to the Customs Brokerage Lead to file an expedited release or bonded warehouse transfer to avoid port storage penalties.
中文要点（防滞港滞箱升级）：目的港海关扣货超过 48 小时，必须升级至清关负责人申请加急放行或转入保税仓，防止产生高额港口堆存与滞港费（详见 SOP-14）。
