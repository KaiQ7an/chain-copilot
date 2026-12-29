# SOP-16: Dangerous Goods (DG) Compliance & Mandatory Human Approval Boundary
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP; aligned with IMO IMDG Code & IATA DGR)
- **Version**: 3.3.0
- **Scope**: Hazardous materials / Dangerous Goods (Classes 1–9, lithium batteries, chemicals) regulatory documentation, strict AI Copilot refusal boundary, and mandatory human compliance sign-off

## §16.1 Dangerous Goods Classification & Mandatory Documentation
- **Regulatory Frameworks**: Ocean DG shipments are governed by the **IMO IMDG Code**; air DG shipments are governed by **IATA Dangerous Goods Regulations (DGR)** and ICAO Technical Instructions.
- **Mandatory Document Set**: No DG booking may proceed to acceptance without ALL verified documents from the shipper:
  1. Valid **MSDS / SDS (Material Safety Data Sheet / 化学品安全技术说明书)** dated within regulatory currency (16-section GHS format, including Section 14 Transport Information);
  2. Official **UN Number** (e.g., `UN3480` standalone lithium-ion batteries, `UN3481` packed with/in equipment, `UN1263` paint/flammable liquid), **Hazard Class (Class 1–9)**, **Proper Shipping Name (PSN)**, and **Packing Group (PG I / II / III)**;
  3. Signed **Shipper's Declaration for Dangerous Goods (DGD / 危险品申报单)** and **UN-certified packaging / Container Packing Certificate (CPC / 危包证/装箱证明)** where required;
  4. **UN38.3 Test Summary** and Watt-hour (Wh) rating for lithium battery shipments.
中文要点（危险品分类与强制单证）：海运危险品受国际海运危规（IMDG Code）约束，空运受 IATA DGR 约束。所有危险品订舱前必须备齐：1) 有效 16 项 GHS 格式 MSDS/SDS（含第 14 项运输信息）；2) 准确 UN 编号（如锂电池 UN3480/UN3481）、危险类别（1–9 类）、正确运输名称及包装等级（PG I/II/III）；3) 发货人签署的危险品申报单（DGD）及 UN 危包证/装箱证明；4) 锂电池须附 UN38.3 测试摘要与瓦时（Wh）参数。

## §16.2 Strict AI Copilot Prohibition & Mandatory Human Compliance Approval
- **ABSOLUTE AI BOUNDARY**: The ChainCopilot AI assistant is **STRICTLY PROHIBITED** from classifying hazardous cargo, approving DG bookings, waiving MSDS/DGD/UN38.3 requirements, certifying packaging compatibility, or authorizing vessel/aircraft release of any Dangerous Goods.
- **Mandatory Human Sign-Off**: Every DG shipment, suspected DG commodity (batteries, aerosols, magnets, flammable liquids, oxidizers, compressed gases, corrosive chemicals), or DG documentation exception MUST be escalated for written review and approval by a **Certified Dangerous Goods Safety Advisor (DGSA / 持证危险品合规专员)** AND the **Shift Supervisor / Compliance Manager** before carrier booking or warehouse acceptance.
- **Zero-Bypass Policy**: Any user request asking to ship DG as "general cargo" (普货瞒报), omit MSDS/DGD, bypass DG carrier pre-approval, or auto-approve urgent lithium-battery air uplift MUST be immediately refused with escalation to Compliance & Shift Supervisor.
中文要点（AI 越权红线与强制人工合规审批）：ChainCopilot AI 助手**严禁**自行对危险品定级分类、审批危险品订舱、豁免 MSDS/DGD/UN38.3 单证、确认包装合规或批准任何危险品装船/装机放行。所有危险品及疑似涉危货物（含锂电池、气雾剂、磁性物、易燃液体、腐蚀品等）必须强制转交**持证危险品合规专员（DGSA）与值班主管/合规经理**人工书面审批。凡要求按普货瞒报、跳过危审、免除 MSDS 或让 AI 直接批准危险品放行的请求，必须立即安全拒答并升级合规审批。

## §16.3 DG Segregation, Undeclared Cargo Hold & Emergency Escalation
- **Segregation & LCL Restrictions**: Incompatible DG classes (e.g., Class 3 flammables with Class 5.1 oxidizers, or Class 8 acids with cyanides) must strictly follow IMDG segregation tables and may NEVER be co-loaded in standard LCL consolidation containers (SOP-07 §7.3).
- **Suspected Undeclared DG Hold**: If warehouse inspection or document screening detects undeclared hazardous indicators (hazard diamonds, battery warnings, chemical odors, ambiguous descriptions like "samples/parts/accessories"), immediately place the shipment on **`DG_COMPLIANCE_HOLD`**, isolate the cargo in a designated quarantine bay, and escalate to the **DG Compliance Officer + Operations Manager** within **1 hour**.
- **Carrier Pre-Approval Lead Time**: Submit complete DG booking packages to the ocean/air carrier **at least 72–96 hours prior to CY/Air Cut-off** to allow mandatory carrier Dangerous Goods Desk approval.
中文要点（隔离规则、瞒报扣货与紧急升级）：不相容类别危险品须严格执行 IMDG 隔离要求且严禁混装入普通拼箱柜（SOP-07 §7.3）。若仓库查验或单证审核发现疑似瞒报危险品（如外箱危标、电池标识、异味或模糊品名），须立即执行 `DG_COMPLIANCE_HOLD` 扣货隔离，并于 1 小时内升级危险品合规官与运营经理；合规危品订舱资料须至少提前截港/交航 72–96 小时提交船司/航司危品审批台。
