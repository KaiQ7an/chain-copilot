# SOP-04: Cross-Border Customs Clearance Exception Handling

## §4.1 High-Complexity Customs Screening
Shipments with `customs_complexity_score >= 0.70` or high-value **Electronics / Industrial Parts** moving under **DDP (Delivered Duty Paid)** must undergo pre-arrival document verification 24 hours before port arrival.

## §4.2 Missing Commercial Invoice or HS Code Discrepancy
- Immediately place the shipment in `CUSTOMS_HOLD_REVIEW` status.
- Request corrected Commercial Invoice, Packing List, and verified 6-digit/10-digit HS Code from the shipper within **6 business hours**.
- Under **DDP**, the seller/logistics operator bears responsibility for import duties, taxes, and brokerage clearance delays.
- Under **DAP / FOB**, notify the consignee (buyer) immediately that buyer-side customs broker action is required to prevent demurrage charges.

## §4.3 Demurrage & Detention Prevention
If customs hold exceeds **48 hours** at destination port, escalate to the Customs Brokerage Lead to file an expedited release or bonded warehouse transfer to avoid port storage penalties.
