# SOP-07: FCL vs LCL Ocean Consolidation & Devanning Policy
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Ocean container mode selection (FCL vs LCL), CFS stuffing/consolidation, co-loading, and destination deconsolidation operations

## §7.1 FCL vs LCL Selection Thresholds & Container Utilization
- **LCL (Less than Container Load / 拼箱)**: Default mode for ocean shipments under **13–15 CBM** or below **60% of a 20GP** usable capacity (approx. 28 CBM / 21.7 MT payload), billed per revenue ton (W/M: 1 CBM or 1,000 kg, whichever is greater).
- **FCL (Full Container Load / 整箱)**: Recommended when cargo volume reaches **>= 15 CBM** (20GP break-even), **>= 38 CBM** (40GP break-even, ~58 CBM usable), or **>= 45 CBM** (40HQ break-even, ~68 CBM usable), OR when cargo is high-value, fragile, time-sensitive, or requires exclusive container seal integrity.
- **Decision Verification**: Mode selection requires verified cargo volume (CBM), gross weight (kg), commodity type, and origin/destination port pair before issuing a binding recommendation.
中文要点（整箱 FCL 与拼箱 LCL 适用条件）：货量低于 13–15 CBM 通常优先走 LCL 拼箱，按计费吨 W/M（1 CBM 与 1 吨取大）计费；货量达到 15 CBM 以上接近 20GP 盈亏平衡点，或高货值、易碎、需独立封条保洁时，应评估升级为 FCL 整箱（20GP 约 28 CBM，40GP 约 58 CBM，40HQ 约 68 CBM）。做模式决策前必须核实准确体积、毛重、品名与起运/目的港。

## §7.2 CFS Consolidation, Stuffing & Deconsolidation Rules
- **Origin CFS Stuffing**: LCL cargo must arrive at the designated Container Freight Station (CFS) before the LCL Warehouse Cut-off (typically 24–48 hours earlier than FCL CY Cut-off) for tally, dimension audit, labeling, and container stuffing.
- **Destination Devanning**: Upon vessel arrival and Master B/L release, the destination CFS strips (devans) the consolidated container within **48–72 hours** after gate-out from port terminal and notifies each House B/L consignee for pickup.
- **Co-Loading Disclosure**: When low-volume lanes require third-party NVOCC co-loading, operations must log the master loader booking reference and verify identical transit-time SLA; high-security or exclusive-routing contracts prohibit co-loading without written customer consent.
中文要点（拼箱装箱与拆箱规则）：LCL 货物须在拼箱截仓时间（通常早于整箱截港 24–48 小时）送达指定 CFS 拼箱仓完成理货、量方与装箱；目的港提柜至 CFS 后一般在 48–72 小时内完成拆箱并通知各 HBL 收货人提货；若冷门航线需同行拼载（Co-load），须登记主拼箱方订舱号并核验时效，保密合同货禁止未经授权同行拼载。

## §7.3 LCL Cargo Restrictions, Compatibility & Heavy-Lift Surcharges
- **Prohibited / Restricted LCL Cargo**: Odorous cargo, loose scrap, unpacked machinery, live cargo, and incompatible Dangerous Goods classes (see SOP-16) are strictly barred from standard LCL consolidation boxes.
- **Over-Length & Over-Weight Rules**: Single packages exceeding **3.0 meters length** or **1,500 kg per piece** trigger LCL over-length/heavy-lift handling surcharges and require origin CFS forklift confirmation before booking acceptance.
- **Non-Stackable Cargo**: Shippers must declare non-stackable pallets in advance; un-declared non-stackable cargo is re-measured to full container height (2.2m) for billing.
中文要点（拼箱货物限制与超长超重规则）：异味货、裸装机械、未申报危险品（见 SOP-16）严禁混装入普通拼箱柜；单件超长 3.0 米或单件超重 1,500 公斤将触发超长/超重操作附加费并须提前获 CFS 叉车确认；不可堆叠托盘须提前申报，否则按集装箱满高重算体积计费。
