# SOP-09: Air Waybill (MAWB & HAWB) Operations & Chargeable Weight Rules
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP; aligned with IATA air cargo standards)
- **Version**: 3.3.0
- **Scope**: Air freight Master Air Waybill (MAWB) vs House Air Waybill (HAWB), chargeable weight calculation, security screening, and airport cargo release

## §9.1 MAWB vs HAWB Structure & Legal Nature
- **MAWB (Master Air Waybill / 空运主单)**: Issued by the airline (3-digit airline prefix + 8-digit serial) for a direct shipment or consolidated air shipment ("Consolidation as per attached manifest").
- **HAWB (House Air Waybill / 空运分单)**: Issued by the air freight forwarder to each individual shipper/consignee within an air consolidation, specifying actual shipper, consignee, piece count, and freight terms.
- **Non-Negotiable Nature**: Unlike an ocean Original B/L, neither MAWB nor HAWB is a negotiable document of title; cargo is released to the named consignee (or authorized customs broker) upon arrival notice, identity verification, and freight/charges settlement.
中文要点（MAWB 空运主单与 HAWB 空运分单）：MAWB 由航空公司签发（3 位航司前缀+8 位编号），覆盖直单或集中托运主单；HAWB 由空运货代签发给集中托运中的每票实际发/收货人。空运单均不可转让且非物权凭证，目的港凭到货通知、收货人身份核验及费用结清办理放货。

## §9.2 Chargeable Weight (1:6000) & Dimension Audit
- **Volumetric Weight Formula**: Standard air cargo volumetric weight equals `(Length cm × Width cm × Height cm) / 6,000` (equivalent to **167 kg per CBM**).
- **Chargeable Weight (计费重)**: Billed on the greater of Actual Gross Weight (kg) or Volumetric Weight (kg), rounded up to the next 0.5 kg / 1.0 kg per airline tariff rule.
- **Pre-Tender Verification**: Origin warehouse must re-weigh and re-measure all cartons prior to airline tender; discrepancies exceeding **5%** between shipper declaration and warehouse scale must be notified to the customer before MAWB execution.
中文要点（空运计费重与体积重审核）：空运标准体积重公式为 `长×宽×高(cm) / 6000`（约等于 1 CBM = 167 公斤），计费重取实际毛重与体积重之较大值。交航前仓库须复磅复尺，若与客户申报差异超过 5%，须在签发 MAWB 前书面通知客户确认。

## §9.3 Air Security Screening, Known Consignor & Destination Release
- **Security Screening**: All air cargo must pass mandatory aviation security clearance (X-ray, explosive trace detection, or verified Known Consignor / Regulated Agent chain of custody) before uplift; lithium batteries and regulated chemicals require full IATA DGR compliance (see SOP-16).
- **Destination Release & Storage**: Airport cargo terminals typically grant only **24–48 hours** of free storage after arrival notice. Operations must transmit pre-alert (MAWB, HAWB, Commercial Invoice, Packing List) at least **4 hours before flight departure** so destination brokerage avoids airport storage charges.
中文要点（空运安检与目的港放货）：所有空运货须经航空安检（X 光、防爆检测或合规已知托运人链条）方可装机；含锂电池或危险品须严格遵守 IATA DGR 及 SOP-16。机场货站免费堆存期通常仅 24–48 小时，须在航班起飞前至少 4 小时向目的港代理发送预报单证以防高额机场仓储费。
