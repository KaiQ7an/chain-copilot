# Sensitivity audit at 95a77d0

Public DataCo retrospective reanalysis; all dollars are modeled illustrative costs.
Locked means fixed Stage-1 booking with daily recourse re-solved; reoptimized means train-only rebooking and nominal-validation selection before test access.
Cost and CVaR are USD per day; fulfillment is an order ratio; margin is percent of fixed contracted revenue.

| Factor | Low / medium / high | Mapping |
|---|---|---|
| budget | [0.5, 1.0, 1.5] | daily_remediation_budget_usd: $600/$1200/$1800; reservation fees excluded |
| capacity | [0.5, 1.0, 1.5] | primary slots/CBM and all unreserved remediation pools x .5/1/1.5; protected booked capacity unchanged; slots use native rounding |
| delay_penalty | [0.5, 1.0, 1.5] | SOP03 deterministic SLA dollars x .5/1/1.5 in ensemble and replay; unresolved and probabilistic breach penalties unchanged |
| prediction_error | [-0.1, 0.0, 0.1] | add -0.10/0/+0.10 to train-estimated base_delay_risk, clip [0,1]; scoring bias proxy, not measured forecast error or realized delay perturbation; aggregate Stage1 model ignores this field |
| risk_weight | [0.0, 0.5, 0.85] | fixed alpha 0/.5/.85; other factors retain nominal-validation selection over this same grid |
| temporary_procurement | [0.5, 1.0, 1.5] | unreserved C spot and F air rate multipliers x .5/1/1.5, stacked on five scenario shocks; contracted reserved execution and reservation fees unchanged |

## Rebooked decisions

| Factor | Level | Selected/fixed alpha | Buffers | Reservation USD/day |
|---|---|---:|---|---:|
| budget | low | 0.0 | {'standby': 20, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 160.00 |
| budget | medium | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| budget | high | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| capacity | low | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| capacity | medium | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| capacity | high | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| delay_penalty | low | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| delay_penalty | medium | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| delay_penalty | high | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| prediction_error | low | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| prediction_error | medium | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| prediction_error | high | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| risk_weight | low | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| risk_weight | medium | 0.5 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| risk_weight | high | 0.85 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| temporary_procurement | low | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| temporary_procurement | medium | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |
| temporary_procurement | high | 0.0 | {'standby': 24, 'alt': 0, 'spot': 0, 'air_slots': 0, 'air_kg': 0.0} | 192.00 |

## Full replay

Each row reports both policies against the same setting-specific heuristic. Negative cost deltas favor the policy; positive fulfillment and margin deltas favor it.

| Factor | Level | Scenario | Mode | Mean cost | CVaR95 | Fulfillment % | Margin % | Δ cost vs heuristic | Δ CVaR vs heuristic |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| budget | low (0.5) | nominal | locked | 19648.26 | 72585.37 | 93.1599 | 6.92 | -179.92 | -120.98 |
| budget | low (0.5) | nominal | reoptimized | 19647.24 | 72553.37 | 92.6172 | 6.93 | -180.94 | -152.98 |
| budget | low (0.5) | demand_surge | locked | 37221.18 | 154607.26 | 73.7415 | -4.63 | +299.01 | +2617.97 |
| budget | low (0.5) | demand_surge | reoptimized | 37261.10 | 154575.26 | 72.3984 | -4.74 | +338.93 | +2585.97 |
| budget | low (0.5) | slot_reduction | locked | 21619.34 | 80323.90 | 82.5312 | -2.41 | -355.72 | -494.34 |
| budget | low (0.5) | slot_reduction | reoptimized | 21697.00 | 80291.90 | 80.3297 | -2.78 | -278.06 | -526.34 |
| budget | low (0.5) | freight_rate_spike | locked | 19616.35 | 72585.37 | 93.3238 | 7.08 | -212.95 | -131.40 |
| budget | low (0.5) | freight_rate_spike | reoptimized | 19615.41 | 72553.37 | 92.7811 | 7.08 | -213.89 | -163.40 |
| budget | low (0.5) | sailing_cancellation | locked | 21367.15 | 81769.53 | 77.6879 | -1.22 | +206.12 | +2895.42 |
| budget | low (0.5) | sailing_cancellation | reoptimized | 21353.97 | 81737.53 | 77.3398 | -1.16 | +192.94 | +2863.42 |
| budget | medium (1.0) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| budget | medium (1.0) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| budget | medium (1.0) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| budget | medium (1.0) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| budget | medium (1.0) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| budget | medium (1.0) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| budget | medium (1.0) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| budget | medium (1.0) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| budget | medium (1.0) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| budget | medium (1.0) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| budget | high (1.5) | nominal | locked | 19408.88 | 67449.78 | 98.9863 | 8.06 | -46.44 | -3144.21 |
| budget | high (1.5) | nominal | reoptimized | 19408.88 | 67449.78 | 98.9863 | 8.06 | -46.44 | -3144.21 |
| budget | high (1.5) | demand_surge | locked | 35504.83 | 146487.55 | 89.4664 | 0.20 | -900.13 | -2614.69 |
| budget | high (1.5) | demand_surge | reoptimized | 35504.83 | 146487.55 | 89.4664 | 0.20 | -900.13 | -2614.69 |
| budget | high (1.5) | slot_reduction | locked | 20421.73 | 73432.94 | 96.3957 | 3.26 | -1403.46 | -5543.05 |
| budget | high (1.5) | slot_reduction | reoptimized | 20421.73 | 73432.94 | 96.3957 | 3.26 | -1403.46 | -5543.05 |
| budget | high (1.5) | freight_rate_spike | locked | 19086.72 | 66794.81 | 98.2388 | 9.58 | -390.48 | -3963.55 |
| budget | high (1.5) | freight_rate_spike | reoptimized | 19086.72 | 66794.81 | 98.2388 | 9.58 | -390.48 | -3963.55 |
| budget | high (1.5) | sailing_cancellation | locked | 20949.66 | 76713.94 | 87.0264 | 0.76 | +170.31 | -119.45 |
| budget | high (1.5) | sailing_cancellation | reoptimized | 20949.66 | 76713.94 | 87.0264 | 0.76 | +170.31 | -119.45 |
| capacity | low (0.5) | nominal | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| capacity | low (0.5) | nominal | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| capacity | low (0.5) | demand_surge | locked | 39014.59 | 155983.85 | 62.5908 | -9.67 | -1205.57 | -1864.36 |
| capacity | low (0.5) | demand_surge | reoptimized | 39014.59 | 155983.85 | 62.5908 | -9.67 | -1205.57 | -1864.36 |
| capacity | low (0.5) | slot_reduction | locked | 22369.40 | 78515.88 | 74.7491 | -5.97 | -1528.64 | -5211.52 |
| capacity | low (0.5) | slot_reduction | reoptimized | 22369.40 | 78515.88 | 74.7491 | -5.97 | -1528.64 | -5211.52 |
| capacity | low (0.5) | freight_rate_spike | locked | 20599.94 | 74934.78 | 95.3103 | 2.42 | -1445.83 | -4946.41 |
| capacity | low (0.5) | freight_rate_spike | reoptimized | 20599.94 | 74934.78 | 95.3103 | 2.42 | -1445.83 | -4946.41 |
| capacity | low (0.5) | sailing_cancellation | locked | 22165.29 | 81801.59 | 75.1382 | -5.00 | -656.42 | +159.26 |
| capacity | low (0.5) | sailing_cancellation | reoptimized | 22165.29 | 81801.59 | 75.1382 | -5.00 | -656.42 | +159.26 |
| capacity | medium (1.0) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| capacity | medium (1.0) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| capacity | medium (1.0) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| capacity | medium (1.0) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| capacity | medium (1.0) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| capacity | medium (1.0) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| capacity | medium (1.0) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| capacity | medium (1.0) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| capacity | medium (1.0) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| capacity | medium (1.0) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| capacity | high (1.5) | nominal | locked | 19011.03 | 66065.29 | 98.7712 | 9.94 | +175.59 | -1409.66 |
| capacity | high (1.5) | nominal | reoptimized | 19011.03 | 66065.29 | 98.7712 | 9.94 | +175.59 | -1409.66 |
| capacity | high (1.5) | demand_surge | locked | 33783.01 | 140356.98 | 92.3463 | 5.04 | -495.89 | -2355.37 |
| capacity | high (1.5) | demand_surge | reoptimized | 33783.01 | 140356.98 | 92.3463 | 5.04 | -495.89 | -2355.37 |
| capacity | high (1.5) | slot_reduction | locked | 19782.87 | 71088.25 | 97.1636 | 6.29 | -593.80 | -4618.41 |
| capacity | high (1.5) | slot_reduction | reoptimized | 19782.87 | 71088.25 | 97.1636 | 6.29 | -593.80 | -4618.41 |
| capacity | high (1.5) | freight_rate_spike | locked | 18809.22 | 65926.73 | 98.2183 | 10.90 | -41.47 | -1579.05 |
| capacity | high (1.5) | freight_rate_spike | reoptimized | 18809.22 | 65926.73 | 98.2183 | 10.90 | -41.47 | -1579.05 |
| capacity | high (1.5) | sailing_cancellation | locked | 20401.28 | 76409.50 | 91.2451 | 3.36 | +365.59 | +758.00 |
| capacity | high (1.5) | sailing_cancellation | reoptimized | 20401.28 | 76409.50 | 91.2451 | 3.36 | +365.59 | +758.00 |
| delay_penalty | low (0.5) | nominal | locked | 18866.88 | 66194.13 | 98.4641 | 10.63 | -229.54 | -4421.50 |
| delay_penalty | low (0.5) | nominal | reoptimized | 18866.88 | 66194.13 | 98.4641 | 10.63 | -229.54 | -4421.50 |
| delay_penalty | low (0.5) | demand_surge | locked | 34923.85 | 146287.46 | 86.4654 | 1.83 | -916.84 | -3240.03 |
| delay_penalty | low (0.5) | demand_surge | reoptimized | 34923.85 | 146287.46 | 86.4654 | 1.83 | -916.84 | -3240.03 |
| delay_penalty | low (0.5) | slot_reduction | locked | 20028.56 | 73012.30 | 95.8939 | 5.12 | -1510.02 | -5781.11 |
| delay_penalty | low (0.5) | slot_reduction | reoptimized | 20028.56 | 73012.30 | 95.8939 | 5.12 | -1510.02 | -5781.11 |
| delay_penalty | low (0.5) | freight_rate_spike | locked | 18606.59 | 66109.77 | 98.2593 | 11.86 | -507.16 | -4719.97 |
| delay_penalty | low (0.5) | freight_rate_spike | reoptimized | 18606.59 | 66109.77 | 98.2593 | 11.86 | -507.16 | -4719.97 |
| delay_penalty | low (0.5) | sailing_cancellation | locked | 20495.25 | 77121.45 | 85.4802 | 2.91 | +127.36 | +303.00 |
| delay_penalty | low (0.5) | sailing_cancellation | reoptimized | 20495.25 | 77121.45 | 85.4802 | 2.91 | +127.36 | +303.00 |
| delay_penalty | medium (1.0) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| delay_penalty | medium (1.0) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| delay_penalty | medium (1.0) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| delay_penalty | medium (1.0) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| delay_penalty | medium (1.0) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| delay_penalty | medium (1.0) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| delay_penalty | medium (1.0) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| delay_penalty | medium (1.0) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| delay_penalty | medium (1.0) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| delay_penalty | medium (1.0) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| delay_penalty | high (1.5) | nominal | locked | 19686.05 | 69431.80 | 97.6858 | 6.75 | -315.72 | -2970.56 |
| delay_penalty | high (1.5) | nominal | reoptimized | 19686.05 | 69431.80 | 97.6858 | 6.75 | -315.72 | -2970.56 |
| delay_penalty | high (1.5) | demand_surge | locked | 36374.36 | 150276.31 | 84.6261 | -2.24 | -531.13 | -1021.35 |
| delay_penalty | high (1.5) | demand_surge | reoptimized | 36374.36 | 150276.31 | 84.6261 | -2.24 | -531.13 | -1021.35 |
| delay_penalty | high (1.5) | slot_reduction | locked | 21193.28 | 76710.78 | 94.0815 | -0.39 | -1058.11 | -3967.26 |
| delay_penalty | high (1.5) | slot_reduction | reoptimized | 21193.28 | 76710.78 | 94.0815 | -0.39 | -1058.11 | -3967.26 |
| delay_penalty | high (1.5) | freight_rate_spike | locked | 19521.05 | 69290.07 | 97.6347 | 7.53 | -498.32 | -3345.62 |
| delay_penalty | high (1.5) | freight_rate_spike | reoptimized | 19521.05 | 69290.07 | 97.6347 | 7.53 | -498.32 | -3345.62 |
| delay_penalty | high (1.5) | sailing_cancellation | locked | 21303.26 | 79288.11 | 84.7123 | -0.92 | +2.01 | +438.54 |
| delay_penalty | high (1.5) | sailing_cancellation | reoptimized | 21303.26 | 79288.11 | 84.7123 | -0.92 | +2.01 | +438.54 |
| prediction_error | low (-0.1) | nominal | locked | 19176.20 | 67348.20 | 98.6586 | 9.16 | -372.89 | -4158.83 |
| prediction_error | low (-0.1) | nominal | reoptimized | 19176.20 | 67348.20 | 98.6586 | 9.16 | -372.89 | -4158.83 |
| prediction_error | low (-0.1) | demand_surge | locked | 35334.18 | 145685.40 | 87.0462 | 0.68 | -1034.61 | -4727.18 |
| prediction_error | low (-0.1) | demand_surge | reoptimized | 35334.18 | 145685.40 | 87.0462 | 0.68 | -1034.61 | -4727.18 |
| prediction_error | low (-0.1) | slot_reduction | locked | 20460.95 | 74043.80 | 96.2216 | 3.07 | -1424.70 | -5691.92 |
| prediction_error | low (-0.1) | slot_reduction | reoptimized | 20460.95 | 74043.80 | 96.2216 | 3.07 | -1424.70 | -5691.92 |
| prediction_error | low (-0.1) | freight_rate_spike | locked | 18952.85 | 67305.69 | 98.3514 | 10.22 | -613.71 | -4425.06 |
| prediction_error | low (-0.1) | freight_rate_spike | reoptimized | 18952.85 | 67305.69 | 98.3514 | 10.22 | -613.71 | -4425.06 |
| prediction_error | low (-0.1) | sailing_cancellation | locked | 20799.74 | 77715.70 | 85.7874 | 1.47 | -31.95 | -118.31 |
| prediction_error | low (-0.1) | sailing_cancellation | reoptimized | 20799.74 | 77715.70 | 85.7874 | 1.47 | -31.95 | -118.31 |
| prediction_error | medium (0.0) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| prediction_error | medium (0.0) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| prediction_error | medium (0.0) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| prediction_error | medium (0.0) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| prediction_error | medium (0.0) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| prediction_error | medium (0.0) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| prediction_error | medium (0.0) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| prediction_error | medium (0.0) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| prediction_error | medium (0.0) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| prediction_error | medium (0.0) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| prediction_error | high (0.1) | nominal | locked | 19288.06 | 67956.94 | 97.9623 | 8.63 | -261.03 | -3550.09 |
| prediction_error | high (0.1) | nominal | reoptimized | 19288.06 | 67956.94 | 97.9623 | 8.63 | -261.03 | -3550.09 |
| prediction_error | high (0.1) | demand_surge | locked | 35656.38 | 147558.70 | 84.7834 | -0.23 | -717.43 | -2853.88 |
| prediction_error | high (0.1) | demand_surge | reoptimized | 35656.38 | 147558.70 | 84.7834 | -0.23 | -717.43 | -2853.88 |
| prediction_error | high (0.1) | slot_reduction | locked | 20703.45 | 75312.34 | 94.2249 | 1.93 | -1196.56 | -4423.38 |
| prediction_error | high (0.1) | slot_reduction | reoptimized | 20703.45 | 75312.34 | 94.2249 | 1.93 | -1196.56 | -4423.38 |
| prediction_error | high (0.1) | freight_rate_spike | locked | 19087.83 | 68000.84 | 97.9316 | 9.58 | -478.73 | -3729.91 |
| prediction_error | high (0.1) | freight_rate_spike | reoptimized | 19087.83 | 68000.84 | 97.9316 | 9.58 | -478.73 | -3729.91 |
| prediction_error | high (0.1) | sailing_cancellation | locked | 20902.27 | 78034.80 | 85.0809 | 0.98 | +66.75 | +200.79 |
| prediction_error | high (0.1) | sailing_cancellation | reoptimized | 20902.27 | 78034.80 | 85.0809 | 0.98 | +66.75 | +200.79 |
| risk_weight | low (0.0) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| risk_weight | low (0.0) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| risk_weight | low (0.0) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| risk_weight | low (0.0) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| risk_weight | low (0.0) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| risk_weight | low (0.0) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| risk_weight | low (0.0) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| risk_weight | low (0.0) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| risk_weight | low (0.0) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| risk_weight | low (0.0) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| risk_weight | medium (0.5) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| risk_weight | medium (0.5) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| risk_weight | medium (0.5) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| risk_weight | medium (0.5) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| risk_weight | medium (0.5) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| risk_weight | medium (0.5) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| risk_weight | medium (0.5) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| risk_weight | medium (0.5) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| risk_weight | medium (0.5) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| risk_weight | medium (0.5) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| risk_weight | high (0.85) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| risk_weight | high (0.85) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| risk_weight | high (0.85) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| risk_weight | high (0.85) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| risk_weight | high (0.85) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| risk_weight | high (0.85) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| risk_weight | high (0.85) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| risk_weight | high (0.85) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| risk_weight | high (0.85) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| risk_weight | high (0.85) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| temporary_procurement | low (0.5) | nominal | locked | 18888.25 | 67787.64 | 98.5767 | 10.52 | -583.69 | -3545.58 |
| temporary_procurement | low (0.5) | nominal | reoptimized | 18888.25 | 67787.64 | 98.5767 | 10.52 | -583.69 | -3545.58 |
| temporary_procurement | low (0.5) | demand_surge | locked | 35315.35 | 148370.28 | 86.6106 | 0.73 | -834.34 | -1318.49 |
| temporary_procurement | low (0.5) | demand_surge | reoptimized | 35315.35 | 148370.28 | 86.6106 | 0.73 | -834.34 | -1318.49 |
| temporary_procurement | low (0.5) | slot_reduction | locked | 20310.09 | 74841.61 | 95.2591 | 3.79 | -1271.36 | -4656.70 |
| temporary_procurement | low (0.5) | slot_reduction | reoptimized | 20310.09 | 74841.61 | 95.2591 | 3.79 | -1271.36 | -4656.70 |
| temporary_procurement | low (0.5) | freight_rate_spike | locked | 19258.05 | 67786.90 | 98.1262 | 8.77 | -295.36 | -3792.23 |
| temporary_procurement | low (0.5) | freight_rate_spike | reoptimized | 19258.05 | 67786.90 | 98.1262 | 8.77 | -295.36 | -3792.23 |
| temporary_procurement | low (0.5) | sailing_cancellation | locked | 20466.68 | 77727.46 | 86.5452 | 3.05 | -221.82 | +308.89 |
| temporary_procurement | low (0.5) | sailing_cancellation | reoptimized | 20466.68 | 77727.46 | 86.5452 | 3.05 | -221.82 | +308.89 |
| temporary_procurement | medium (1.0) | nominal | locked | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| temporary_procurement | medium (1.0) | nominal | reoptimized | 19277.59 | 67823.82 | 98.2695 | 8.68 | -271.50 | -3683.21 |
| temporary_procurement | medium (1.0) | demand_surge | locked | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| temporary_procurement | medium (1.0) | demand_surge | reoptimized | 35655.25 | 148231.19 | 85.7333 | -0.22 | -717.84 | -2181.39 |
| temporary_procurement | medium (1.0) | slot_reduction | locked | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| temporary_procurement | medium (1.0) | slot_reduction | reoptimized | 20615.72 | 74993.07 | 95.4229 | 2.34 | -1279.27 | -4742.65 |
| temporary_procurement | medium (1.0) | freight_rate_spike | locked | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| temporary_procurement | medium (1.0) | freight_rate_spike | reoptimized | 19076.37 | 67742.44 | 97.9418 | 9.63 | -490.19 | -3988.31 |
| temporary_procurement | medium (1.0) | sailing_cancellation | locked | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| temporary_procurement | medium (1.0) | sailing_cancellation | reoptimized | 20894.48 | 78364.18 | 85.2550 | 1.02 | +59.91 | +530.17 |
| temporary_procurement | high (1.5) | nominal | locked | 19139.19 | 67742.44 | 98.0750 | 9.34 | -413.94 | -3875.27 |
| temporary_procurement | high (1.5) | nominal | reoptimized | 19139.19 | 67742.44 | 98.0750 | 9.34 | -413.94 | -3875.27 |
| temporary_procurement | high (1.5) | demand_surge | locked | 35582.90 | 148231.19 | 86.4775 | -0.02 | -770.06 | -2181.39 |
| temporary_procurement | high (1.5) | demand_surge | reoptimized | 35582.90 | 148231.19 | 86.4775 | -0.02 | -770.06 | -2181.39 |
| temporary_procurement | high (1.5) | slot_reduction | locked | 20631.47 | 74934.78 | 95.0747 | 2.27 | -1294.11 | -4874.12 |
| temporary_procurement | high (1.5) | slot_reduction | reoptimized | 20631.47 | 74934.78 | 95.0747 | 2.27 | -1294.11 | -4874.12 |
| temporary_procurement | high (1.5) | freight_rate_spike | locked | 18978.28 | 67742.44 | 97.8497 | 10.10 | -590.46 | -4067.98 |
| temporary_procurement | high (1.5) | freight_rate_spike | reoptimized | 18978.28 | 67742.44 | 97.8497 | 10.10 | -590.46 | -4067.98 |
| temporary_procurement | high (1.5) | sailing_cancellation | locked | 20810.64 | 78259.97 | 85.0604 | 1.42 | -15.58 | +376.03 |
| temporary_procurement | high (1.5) | sailing_cancellation | reoptimized | 20810.64 | 78259.97 | 85.0604 | 1.42 | -15.58 | +376.03 |

## Observed sign reversals

Grid brackets only, not interpolated causal break-even estimates. Cost and CVaR signs are compared with the nominal-parameter setting in the same scenario and mode.

- budget low=0.5, demand_surge, locked, mean_cost_delta_usd: -717.84 → +299.01.
- budget low=0.5, demand_surge, locked, cvar95_delta_usd: -2181.39 → +2617.97.
- budget low=0.5, demand_surge, reoptimized, mean_cost_delta_usd: -717.84 → +338.93.
- budget low=0.5, demand_surge, reoptimized, cvar95_delta_usd: -2181.39 → +2585.97.
- budget high=1.5, sailing_cancellation, locked, cvar95_delta_usd: +530.17 → -119.45.
- budget high=1.5, sailing_cancellation, reoptimized, cvar95_delta_usd: +530.17 → -119.45.
- capacity low=0.5, sailing_cancellation, locked, mean_cost_delta_usd: +59.91 → -656.42.
- capacity low=0.5, sailing_cancellation, reoptimized, mean_cost_delta_usd: +59.91 → -656.42.
- capacity high=1.5, nominal, locked, mean_cost_delta_usd: -271.50 → +175.59.
- capacity high=1.5, nominal, reoptimized, mean_cost_delta_usd: -271.50 → +175.59.
- prediction_error low=-0.1, sailing_cancellation, locked, mean_cost_delta_usd: +59.91 → -31.95.
- prediction_error low=-0.1, sailing_cancellation, locked, cvar95_delta_usd: +530.17 → -118.31.
- prediction_error low=-0.1, sailing_cancellation, reoptimized, mean_cost_delta_usd: +59.91 → -31.95.
- prediction_error low=-0.1, sailing_cancellation, reoptimized, cvar95_delta_usd: +530.17 → -118.31.
- temporary_procurement low=0.5, sailing_cancellation, locked, mean_cost_delta_usd: +59.91 → -221.82.
- temporary_procurement low=0.5, sailing_cancellation, reoptimized, mean_cost_delta_usd: +59.91 → -221.82.
- temporary_procurement high=1.5, sailing_cancellation, locked, mean_cost_delta_usd: +59.91 → -15.58.
- temporary_procurement high=1.5, sailing_cancellation, reoptimized, mean_cost_delta_usd: +59.91 → -15.58.
