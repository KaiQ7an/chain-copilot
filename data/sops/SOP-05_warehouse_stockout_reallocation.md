# SOP-05: Warehouse Stockout & Cross-Warehouse Reallocation
- **Source**: ChainCopilot Freight Operations Manual (Public Example SOP)
- **Version**: 3.3.0
- **Scope**: Origin fulfillment warehouse dispatch SLAs, stockout cross-hub reallocation, and temperature-controlled cold-chain transfers

## §5.1 Dispatch Delay Thresholds
Target warehouse pick-pack-dispatch cycle is **<= 24 hours** from order confirmation. Any shipment remaining un-dispatched past **36 hours** triggers a Warehouse Exception Alert.
中文要点（仓库发运延迟阈值）：仓库拣货打包发运目标周期为订单确认后 ≤ 24 小时；未发运超过 36 小时将触发仓储异常警报。

## §5.2 Cross-Warehouse Split & Reallocation Rules
- If primary origin warehouse (e.g., `WH-SHG-02` or `WH-SGP-01`) faces a stockout or severe labor backlog (> 48h queue), check secondary regional hub inventory.
- **Reallocation Condition**: Cross-warehouse transfer is approved when total incremental shipping cost is **<= 12% of order value** and reduces delivery ETA by at least **2 days**.
- **Cold Chain Goods**: Must only be reallocated to temperature-certified hubs (`WH-SGP-01`, `WH-RTM-03`) with continuous thermal logger validation.
中文要点（跨仓拆单与调拨规则）：主仓缺货或排队积压超过 48 小时时核查区域备仓；当新增运费 ≤ 订单货值 12% 且可提前至少 2 天送达时可批准跨仓调拨；冷链商品仅限调拨至温控认证枢纽仓（`WH-SGP-01`、`WH-RTM-03`）并全程启用温度记录仪校验。
