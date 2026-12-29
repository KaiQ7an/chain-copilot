# SOP-06: Incoterms 2020 Responsibility Quick Reference
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP; aligned with ICC Incoterms 2020)
- **Version**: 3.3.0
- **Scope**: International trade term risk transfer, freight cost allocation, and export/import customs clearance boundaries (EXW, FCA, FOB, CIF, DAP, DDP)

## §6.1 DDP (Delivered Duty Paid)
- **Seller Responsibility**: Maximum obligation. Seller/logistics provider covers all transport costs, export & import customs clearance, duties, taxes, and risk until delivery at the named destination.
- **Operational Impact**: Highest delay liability for the fulfillment operator; requires proactive customs pre-clearance (SOP-04) and carrier SLA protection (SOP-02).
中文要点（DDP 完税后交货）：卖方义务最大，承担全程运费、出口与进口报关清关、关税税费及至指定目的地交付前的全部风险；运营方延误责任最高，须提前执行清关预审（SOP-04）。

## §6.2 DAP (Delivered at Place)
- **Seller Responsibility**: Covers transport and risk up to the named destination place, ready for unloading.
- **Buyer Responsibility**: Import customs clearance, duties, and taxes.
中文要点（DAP 目的地交货）：卖方承担运至指定目的地（待卸货状态）前的运费与风险；买方负责目的国进口清关、关税及税费。

## §6.3 CIF (Cost, Insurance, and Freight) & FOB (Free on Board)
- **FOB**: Risk transfers to the buyer once goods are loaded on board the vessel at the port of shipment. Seller handles export clearance; buyer arranges and pays main ocean carriage and import clearance. Applies to sea and inland waterway transport only.
- **CIF**: Seller pays cost, main ocean freight, and minimum marine insurance (Clause C) to the named destination port, handles export clearance, but risk STILL transfers to the buyer upon loading on board the vessel at the origin port. Buyer handles destination port unloading, import customs, and duties.
中文要点（FOB 船上交货/离岸价 与 CIF 成本加保险费加运费/到岸价）：两者仅适用海运与内河运输。FOB 下卖方负责出口报关并将货物装上起运港指定船舶，货物装船后风险即转移给买方，由买方承担主程海运费与进口清关；CIF 下卖方额外支付至目的港海运费及最低海运保险，但风险仍在起运港装船时转移给买方，目的港进口清关与税费由买方负责。

## §6.4 EXW (Ex Works)
- **Seller Responsibility**: Minimum obligation — make goods available at seller's premises/warehouse (not loaded onto collecting vehicle). Buyer handles loading, export clearance, main carriage, insurance, and import clearance.
- **Export Clearance Warning**: Under EXW, the buyer bears export customs risk; if the foreign buyer cannot register as exporter of record, switch to FCA instead of informal workarounds.
中文要点（EXW 工厂交货）：卖方义务最小，仅需在卖方工厂或仓库备妥货物（不负责装车与出口报关）；买方承担装货、出口报关、主程运输及进口清关全部费用与风险。若境外买方无法办理出口报关，建议改用 FCA。

## §6.5 FCA (Free Carrier)
- **Seller Responsibility**: Seller completes export customs clearance and delivers goods to the buyer-nominated carrier at the named place (either loaded on buyer's vehicle at seller's premises, or placed at carrier's disposal at another named terminal/CFS ready for unloading).
- **Risk & Cost Transfer**: Risk and all subsequent freight costs transfer to the buyer once goods are handed over to the nominated carrier. Recommended over FOB for containerized ocean cargo (FCL/LCL) and air freight.
中文要点（FCA 货交承运人）：卖方负责出口报关并将货物交付给买方指定的承运人（在卖方场地则负责装车，在其他指定场地/拼箱仓则送达待卸）；货交承运人后风险与后续运费转移给买方。集装箱海运（FCL/LCL）及空运推荐优先采用 FCA 而非 FOB。
