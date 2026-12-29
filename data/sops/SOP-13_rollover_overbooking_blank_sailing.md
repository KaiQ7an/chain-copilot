# SOP-13: Rollover, Overbooking & Blank Sailing Contingency Protocol
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Ocean carrier container rollover (甩柜), peak-season vessel overbooking (爆仓), and blank sailing (停航/空班) disruption recovery

## §13.1 Container Rollover & Overbooking Triage
- **Root Causes**: Rollovers (甩柜) occur when carriers overbook vessel slots during peak seasons (爆仓), face crane/berth delays, or drop unverified containers (missing VGM/customs release).
- **Immediate Actions (Within 4 Hours)**:
  1. Obtain written rollover confirmation and new target vessel/voyage/ETD from the ocean carrier;
  2. Verify whether the rollover is **carrier-caused** (overbooking/operational cut) — if so, demand carrier-absorbed origin port storage/demurrage and priority loading guarantee ("Must-Go / Do Not Roll" status) on the next vessel;
  3. Issue a proactive ETD/ETA revision notice to shipper and consignee (SOP-11).
中文要点（甩柜与爆仓应急处置）：甩柜常因旺季船司爆仓超售、码头拥堵或单证未放行引起。确认甩柜后 4 小时内必须：1) 取得船司书面甩柜确认及最新配载船名航次与 ETD；2) 若属船司爆仓原因导致甩柜，须向船司主张免除起运港额外堆存费并锁定下水船“优先保舱（Do Not Roll）”状态；3) 按 SOP-11 主动预警客户。

## §13.2 Blank Sailing Contingency & Alternate Carrier Rebooking
- **Blank Sailing (停航 / 空班)**: Occurs when an ocean carrier cancels a scheduled weekly sailing or omits a loading port to manage fleet capacity or schedule recovery.
- **Recovery Options**:
  1. **Next Weekly Sailing (Same Alliance)**: Default option when cargo SLA tolerates +7 days and freight cost stability is prioritized;
  2. **Alternate Carrier / Service Rebooking**: Shift booking to an alternate ocean carrier with confirmed slot allocation when ETA slip exceeds customer tolerance (verify empty container return/re-stuffing feasibility if already gated in);
  3. **Partial Split Shipment or Sea-Air Upgrade**: For critical line-down or seasonal promotional orders facing >= 10 days slip, split urgent SKUs to Air or Sea-Air Multimodal (SOP-15) while keeping bulk volume on ocean.
中文要点（停航/空班应急方案与改配）：船公司取消周班或跳港（Blank Sailing）时，按紧迫度评估三类方案：1) 顺延同联盟下周班次（适合可容忍 7 天延误且对运费敏感的货件）；2) 改订其他有保舱仓位的船公司（若已进港须核实提柜换箱可行性）；3) 对断产或季节性紧急货件采取拆单部分走空运或海空联运（SOP-15）。

## §13.3 Cost-Delta Approval & Peak-Season Capacity Protection
- **Cost-Delta Approval Tiers**: Rebooking onto a higher-rate spot carrier or premium guaranteed-equipment tier with incremental ocean freight **<= USD $300 per TEU** requires **Shift Supervisor** approval; incremental cost **> USD $300 per TEU** or emergency Air/Sea-Air conversion requires **Regional Operations Manager** sign-off plus written customer freight-rate acceptance.
- **Peak-Season Prevention**: During peak booking windows, lock carrier space **14–21 days prior to ETD**, diversify across at least two carrier alliances, and avoid unconfirmed spot-only commitments without written customer consent.
- **No Fabricated Live Rates**: The AI Copilot must never invent live market spot rates or guarantee unconfirmed vessel space; live quotes must come from verified carrier rate sheets or pricing desk confirmation.
中文要点（改配差价审批与旺季保舱）：改配高价现货舱位或保舱服务时，每标箱（TEU）增费 ≤ 300 美元须值班主管审批，超过 300 美元或转海空/空运须区域运营经理审批并获客户书面确认运费差价。旺季应提前 14–21 天锁舱并分散至少两家船东联盟；AI 严禁编造实时市场运价或虚构保舱承诺。
