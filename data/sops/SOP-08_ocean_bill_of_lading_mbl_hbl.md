# SOP-08: Ocean Bill of Lading (MBL & HBL) Issuance and Cargo Release Controls
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Ocean freight Master Bill of Lading (MBL) vs House Bill of Lading (HBL) governance, Telex Release, Sea Waybill, and anti-fraud cargo release controls

## §8.1 MBL vs HBL Roles & Party Mapping
- **MBL (Master Bill of Lading / 船东单/海运主单)**: Issued by the ocean carrier (shipping line) to the freight forwarder/NVOCC. Shipper is the origin forwarder and Consignee is the destination agent (for LCL or NVOCC-managed FCL).
- **HBL (House Bill of Lading / 货代单/海运分单)**: Issued by the licensed NVOCC/freight forwarder to the actual shipper and consignee. Used for LCL consignments, Letters of Credit (L/C) requiring custom clauses, or shipper payment-control protection.
- **Data Consistency**: Cargo description, piece count, gross weight, container/seal numbers, and HS code on HBL must reconcile 100% with the underlying MBL and customs manifest.
中文要点（MBL 船东单与 HBL 货代单区别）：MBL 由船公司签发给货代/无船承运人（NVOCC），发货人通常为起运港货代、收货人为目的港代理；HBL 由持牌货代签发给实际发货人与收货人，常用于拼箱、信用证结算或货权控制。HBL 与 MBL 的件数、毛重、箱封号及品名必须 100% 一致。

## §8.2 Original B/L, Telex Release & Sea Waybill Governance
- **Original B/L (正本提单)**: Negotiable document of title. Destination release requires surrender of at least one duly endorsed original B/L (full set typically 3 originals) plus freight settlement.
- **Telex Release / Surrender B/L (电放提单)**: Permitted ONLY after the shipper surrenders all issued originals (or confirms electronic surrender prior to printing), submits a signed Telex Release Application / Letter of Indemnity (LOI), and origin finance confirms all prepaid freight charges are cleared.
- **Sea Waybill (SWB / 海运单)**: Non-negotiable receipt allowing release directly to the named consignee upon identity verification without surrendering originals. Suitable only for trusted/intra-company shipments where title retention is not required.
中文要点（正本、电放与海运单管控）：正本提单具备物权凭证属性，目的港必须收回有效背书正本提单并结清费用方可放货；电放仅限发货人交回全部正本提单（或未签发正本时出具盖章电放保函）且起运港财务确认预付费用到账后执行；海运单（SWB）不可转让，仅适用于集团内部或高信任度无需控货的业务。

## §8.3 Cargo Release Risk Controls & Mandatory Supervisor Sign-Off
- **Strict Prohibition of Unauthorized Release**: Releasing cargo without surrendered Original B/L, verified Telex Release confirmation from origin, or Sea Waybill authorization is a critical compliance violation exposing the operator to full cargo-value misdelivery liability.
- **Mandatory Escalation**: Any request for release against a Letter of Indemnity (LOI) without original B/L, lost B/L replacement, switch B/L (换单), or release while freight/D&D invoices remain unpaid MUST be rejected by automated workflows and escalated for **Shift Supervisor + Finance Controller + Legal/Compliance Manager** written approval.
- **AI Copilot Boundary**: The AI assistant may explain release prerequisites but is strictly prohibited from authorizing cargo release or waiving original B/L surrender.
中文要点（放货风险控制与主管强制审批）：严禁在未收回正本提单、未获起运港正式电放确认或未结清运费/滞港费的情况下擅自放货（无单放货将导致全额货值赔偿风险）。涉及凭保函放货、遗失提单补发、异地换单（Switch B/L）或欠费特批放货，必须拒绝自动放行并强制提交值班主管、财务及法务合规联合书面审批。
