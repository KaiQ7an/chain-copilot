# Ocean Freight Forwarding Practitioner Validation Guide (Anonymous · 5–10 Min)
# 海运出口货代从业者匿名验证访谈问卷（5–10 分钟）

> **Confidentiality & Compliance Notice / 匿名与合规声明**
> - This questionnaire is for **portfolio & academic/engineering validation** of ChainCopilot's freight disruption decision framework.
> - **Do NOT enter** any company name, customer/shipper name, real Bill of Lading (B/L) number, internal URL, or confidential carrier contract rate card.
> - All responses are recorded **anonymously by role & lane category only** (e.g., *Ocean Export OP · North China → Europe*, *Operations Supervisor*).
> - **严格保密**：请勿填写公司名称、真实客户名、真实提单号/订舱号、内部系统链接或保密合约运价表；仅以匿名岗位与航线大类记录。

---

## 0. Participant Profile (Anonymous) / 受访者匿名画像

| Field / 字段 | Response / 填写内容 |
|---|---|
| Role / 岗位角色 | [ ] Ocean Export OP (操作) / [ ] CS (客服) / [ ] Pricing (商务/定价) / [ ] Supervisor (主管) / [ ] Manager (经理) |
| Years in Freight Forwarding / 从业年限 | [ ] < 1 yr / [ ] 1–3 yrs / [ ] 3–5 yrs / [ ] 5+ yrs |
| Primary Trade Lane / 主营航线 | e.g., North China → Europe (CNTXG/CNTAO → DEHAM/NLRTM) / Trans-Pacific / Intra-Asia |
| Primary Mode / 业务形态 | [ ] LCL 拼箱 / [ ] FCL 整箱 / [ ] Both 拼箱+整箱 |
| Interview Date & Format / 日期与方式 | YYYY-MM-DD · [ ] In-person / [ ] Voice / [ ] Async Written |

---

## 1. Capacity Shortage & Rollover Handling / 爆舱与甩柜实操处理（2 分钟）

**Q1.1 (EN):** When your primary carrier drops to sold-out or rolls over bookings 48–72 hours before CY cut-off, what is your real-world triage order?
**Q1.1 (中文):** 截港前 48–72 小时遇到主船司突然爆舱或甩柜时，您实际工作中的首选排查顺序是什么？（可排序 1–5）
- `[ ]` Wait for original carrier slot release / 盯原船司二次放舱（Standby / Waitlist）
- `[ ]` Switch to an alternate contract carrier / 换至备选合约船司
- `[ ]` Purchase spot / FAK ocean slots / 采购现货舱位
- `[ ]` Defer to next weekly sailing / 顺延下一周船期
- `[ ]` Split urgent cargo (partial express or sea-to-air) / 拆票分流（紧急货走快船或空运）

**Q1.2 (EN):** How often do you manually refresh carrier portals to catch sudden slot releases, and would a read-only release alert (zero auto-booking) save time?
**Q1.2 (中文):** 平时抢舱/盯放舱时，您一天大约手动刷新船司官网几次？一个**只读监控 + 放舱弹窗/群提醒（绝不自动下单）**的工具是否真正减负？
- Refresh frequency / 刷新频率: ___________________________
- Usefulness score / 实用性评分 (1–5): `[ ] 1  [ ] 2  [ ] 3  [ ] 4  [ ] 5`
- Key concern / 最大顾虑（如登录态、误报、截港时效）: ___________________________

---

## 2. Mandatory Supervisor / Manager Approval Boundaries / 必须主管审批的异常与门槛（2 分钟）

**Q2.1 (EN):** Which operational exceptions **always** require Supervisor or Branch Manager sign-off before execution? (Check all that apply)
**Q2.1 (中文):** 以下哪些异常在您团队中**必须**经过主管或经理签批，操作/客服绝不能自行执行？（可多选）
- `[ ]` Switching carrier after Booking Confirmation / 确认订舱后更换船公司
- `[ ]` Purchasing Spot ocean slots above contract rate / 高于合约价采购现货舱位
- `[ ]` Splitting an LCL shipment or stripping a stuffed container / 拼箱拆票或掏箱分流
- `[ ]` Sea-to-Air conversion / 海运转空运
- `[ ]` Waiving / absorbing extra freight cost internally (negative margin on shipment) / 内部承担亏本附加费
- `[ ]` Post-gate rollover / customs manifest un-linking / 集港后甩柜改配或删改舱单

**Q2.2 (EN):** In our prototype, we adapted illustrative per-order approval tiers (`<= $35 Auto`, `$35–$150 Supervisor`, `> $150 Manager`). How close are these bands to your lane's reality?
**Q2.2 (中文):** 原型中暂用示例审批门槛（单票附加成本 `≤ $35` 自动/操作、` $35–$150` 主管、`> $150` 经理）。在您负责的航线（LCL/FCL）中，更贴合实际的审批金额分界线大约是多少？
- Suggested LCL thresholds / 建议拼箱门槛: Auto ≤ `$____` | Supervisor ≤ `$____` | Manager > `$____`
- Suggested FCL thresholds (per TEU/FEU) / 建议整箱门槛: Auto ≤ `$____` | Supervisor ≤ `$____` | Manager > `$____`

---

## 3. Carrier Switching & Blank-Sailing Judgment Criteria / 换船与停航判断标准（2 分钟）

**Q3.1 (EN):** When choosing an alternate carrier under tight cut-off, rank the top 3 factors that decide the switch:
**Q3.1 (中文):** 紧急换船时，决定您选哪家备选船司的 **前 3 个核心因素** 是什么？（请标 1、2、3）
- `[ ]` Confirmed remaining TEU/CBM availability / 剩余舱位确定性
- `[ ]` All-in buying rate delta vs original quote / 运价差额（是否亏损）
- `[ ]` ETD & transit-time gap vs customer promise / 开船日与航程延误天数
- `[ ]` Carrier schedule reliability & transshipment risk / 船司准班率与中转甩柜风险
- `[ ]` CFS/CY cut-off feasibility & customs manifest re-linking time / 仓库集港与主分舱单重新 Link 的时间窗口

**Q3.2 (EN):** When a carrier announces a **Blank Sailing (Sailing Cancellation)** 48 hours pre-cutoff, what typically breaks first?
**Q3.2 (中文):** 遇到截港前 48 小时船期取消（Blank Sailing）时，现场最先卡壳的环节通常是什么？（例如：预留原船舱位作废、已装拼箱柜需掏箱、客户信用证 L/C 装运期违约、空运重量/预算超限等）
- Notes / 简述: ________________________________________________________________________

---

## 4. Conditions for Customer Surcharge Acceptance / 客户承担额外费用的条件（1.5 分钟）

**Q4.1 (EN):** Under what conditions will a shipper realistically agree to pay a **Spot Ocean Surcharge** or **Sea-to-Air Conversion** fee?
**Q4.1 (中文):** 在实际业务中，客户在什么条件下才愿意书面同意承担 **现货加价** 或 **海运转空运** 费用？（可多选）
- `[ ]` Production line shutdown penalty or retail stockout penalty exceeds freight premium / 工厂停线罚金或旺季断货损失远大于运费加价
- `[ ]` Carrier issues an official blank-sailing / force-majeure notice / 船公司出具正式停航或不可抗力通知
- `[ ]` Forwarder presents transparent side-by-side options (cost + ETA + risk) in writing / 货代提供清晰透明的多方案对比（成本 + 时效 + 风险）
- `[ ]` Partial split is offered (only urgent 10–20% goes Air, rest stays Ocean) / 支持拆票（仅 10–20% 急货走空运，其余走海运）
- `[ ]` Almost never—forwarder must absorb or defer unless VIP contract specifies / 几乎不愿承担，除非大客户合同约定

---

## 5. ChainCopilot 5-Part Decision Card Fit Evaluation / 系统建议贴合度评估（1.5 分钟）

Show the practitioner one 30-second demo scenario (Capacity Shortage, Demand Surge, or Sailing Cancellation) displaying the 5-part card:
*(1) What Happened → (2) Options Table → (3) Why Recommended → (4) Risks & Negative Findings → (5) Human Approvals Checklist.*

| Evaluation Dimension / 评估维度 | Score (1=Poor, 5=Excellent) | Specific Feedback / 具体意见 |
|---|---|---|
| **1. Realism of the 10-step workflow & LCL manifest gate** / 10 步流程与拼箱主分单节点真实度 | `[ ] 1  [ ] 2  [ ] 3  [ ] 4  [ ] 5` | |
| **2. Clarity of the 5-part decision card for Supervisor handoff** / 5 段式决策卡给主管审批的清晰度 | `[ ] 1  [ ] 2  [ ] 3  [ ] 4  [ ] 5` | |
| **3. Trustworthiness of explicit risk / negative-margin disclosures** / 主动揭示负毛利与停航失效局限是否增加信任 | `[ ] 1  [ ] 2  [ ] 3  [ ] 4  [ ] 5` | |
| **4. Practicality of read-only Slot Radar + Alternate Carrier Ranking** / 只读放舱雷达与备选排序实用性 | `[ ] 1  [ ] 2  [ ] 3  [ ] 4  [ ] 5` | |
| **5. Biggest missing operational constraint to add in V2.7+** / 最值得补充的真实业务约束（如 L/C 截期、危险品、滞箱费 D&D） | *(Free text)* | |

---

## 6. Anonymized Interview Summary Log / 匿名访谈汇总记录表

Use this table to aggregate multiple anonymized practitioner interviews before updating `docs/audit/` or V2.7 optimization constraints.

| ID | Role & Lane (Anonymized) | Top Triage Action | Suggested Approval Tiers (Auto / Sup / Mgr) | Card Clarity (1–5) | Radar Fit (1–5) | Key Missing Constraint / Actionable Insight |
|---|---|---|---|---:|---:|---|
| P01 | *Example: Ocean OP · North China → EU* | *Switch Carrier → Split* | *LCL: $40 / $180 / >$180* | *—* | *—* | *Add L/C latest shipment date & D&D free-time check* |
| P02 | | | | | | |
| P03 | | | | | | |
| P04 | | | | | | |
| P05 | | | | | | |

---

### How Findings Feed Back into ChainCopilot / 访谈结论如何反哺系统迭代
1. **Approval Threshold Calibration:** Replace illustrative `$35 / $150` SOP-02 tiers with anonymized practitioner median ranges (kept explicitly labeled as *practitioner-calibrated synthetic ranges* unless backed by an authorized company rate card).
2. **Constraint Discovery:** Convert top recurring field constraints (e.g., L/C latest-shipment-date hard lock, CFS cut-off buffer hours, post-gate un-linking fee) into deterministic CP-SAT constraints in V2.7+.
3. **Negative-Finding Validation:** Verify whether practitioners agree that primary-carrier standby buffers fail during blank sailings and confirm which cross-carrier or split-lot heuristics best match floor operations.
