# SOP-05: Warehouse Stockout & Cross-Warehouse Reallocation

## §5.1 Dispatch Delay Thresholds
Target warehouse pick-pack-dispatch cycle is **<= 24 hours** from order confirmation. Any shipment remaining un-dispatched past **36 hours** triggers a Warehouse Exception Alert.

## §5.2 Cross-Warehouse Split & Reallocation Rules
- If primary origin warehouse (e.g., `WH-SHG-02` or `WH-SGP-01`) faces a stockout or severe labor backlog (> 48h queue), check secondary regional hub inventory.
- **Reallocation Condition**: Cross-warehouse transfer is approved when total incremental shipping cost is **<= 12% of order value** and reduces delivery ETA by at least **2 days**.
- **Cold Chain Goods**: Must only be reallocated to temperature-certified hubs (`WH-SGP-01`, `WH-RTM-03`) with continuous thermal logger validation.
