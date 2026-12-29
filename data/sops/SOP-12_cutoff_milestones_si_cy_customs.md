# SOP-12: Export Cut-off Milestones (SI, CY Gate-In & Customs Cut-off)
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Export ocean freight operational cut-off coordination across SI Cut-off (截单), CY/Port Cut-off (截港/截重柜), and Customs Cut-off (截关)

## §12.1 Cut-off Sequence & Internal Buffer Policy
- **SI Cut-off (截单 / 补料截止时间)**: Deadline to submit complete Shipping Instructions (and advance manifest data) to the carrier before B/L draft lock. ChainCopilot enforces an internal buffer of **>= 12 hours** ahead of carrier SI Cut-off (and **>= 6 hours** ahead of VGM Cut-off, see SOP-10).
- **CY Cut-off / Port Cut-off (截港 / 截重柜时间)**: Deadline for laden FCL containers to complete physical gate-in at the designated port container yard (CY). Internal trucking buffer requires container arrival at least **6–8 hours** before carrier CY Cut-off.
- **Customs Cut-off (截关 / 放行条截止时间)**: Deadline for export customs clearance release (放行条 / EDI customs release message) to be received by the terminal/carrier so the container is included on the vessel loading list. Internal customs filing buffer is **>= 12 hours** prior to Customs Cut-off.
中文要点（截单、截港、截关节点与内部缓冲）：截单（SI Cut-off）为提交补料与舱单截止时间，内部提前至少 12 小时锁定（VGM 提前至少 6 小时，见 SOP-10）；截港/截重柜（CY Cut-off）为重柜进码头堆场截止时间，拖车须至少提前 6–8 小时进港；截关（Customs Cut-off）为出口报关放行信息传抵码头截止时间，须提前至少 12 小时申报放行。

## §12.2 Milestone Coordination Across SI, CY & Customs
- **Order of Execution**: Typical port sequence requires booking release -> empty pickup & stuffing -> VGM weighing -> CY gate-in (before CY Cut-off) -> export customs declaration & release (before Customs Cut-off), while SI submission runs in parallel ahead of SI Cut-off (often earliest for 24-hour advance manifest lanes like US AMS / EU ENS).
- **Single-Failure Cascade**: Missing ANY single cut-off (SI, VGM, CY, or Customs) disqualifies the container from the vessel loading list and triggers a vessel rollover (SOP-13) plus extra port storage/demurrage at origin.
- **LCL Pre-Cut-off**: For LCL cargo, the CFS Warehouse Cut-off occurs **24–48 hours earlier** than FCL CY Cut-off to allow consolidation stuffing and export customs filing (SOP-07).
中文要点（三截节点衔接与连锁风险）：正常出口衔接为订舱提空箱 → 装箱称重申报 VGM → 截港前进重柜 → 截关前完成报关放行，同时按航线预申报要求在截单前完成 SI 补料（美线 AMS/欧线 ENS 往往截单最早）。任一节点延误均会导致无法上船并触发甩柜（SOP-13）及起运港堆存费；LCL 拼箱截仓通常早于整箱截港 24–48 小时（SOP-07）。

## §12.3 Missed Cut-off & Late Gate-In Exception Escalation
- **Late Gate-In Request (晚进港/申请延迟截港)**: If drayage delay threatens CY Cut-off, operations must notify the carrier desk at least **4 hours before CY Cut-off** to request a formal Late Gate-In (LGI) approval; verbal trucker promises without written carrier LGI confirmation are invalid.
- **Customs Inspection Hold at Cut-off**: If export customs flags a physical inspection that will breach Customs Cut-off, immediately inform the shipper, request next-vessel transfer (改配下水船), and confirm revised ETD/ETA (SOP-11) and storage fee responsibility per Incoterms (SOP-06).
- **Approval Requirement**: Late gate-in surcharges, overtime terminal fees, or urgent vessel-transfer costs exceeding **USD $100** require **Shift Supervisor** sign-off and written shipper cost confirmation.
中文要点（误截节点与晚进港异常处理）：拖车延误危及截港时，须至少提前 4 小时向船公司正式书面申请晚进港（Late Gate-In），禁止无书面批复盲目冲港；若出口海关查验导致必然错过截关，立即通知客户办理改配下水船并同步更新船期（SOP-11）及按贸易术语明确堆存费归属（SOP-06）。涉及晚进港附加费或加急改配费用超过 100 美元须经值班主管及客户书面确认。
