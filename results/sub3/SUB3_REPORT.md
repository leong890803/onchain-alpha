# Sub 3 — Cross-metric derived factors

## Setup
- 30 derived factors (term-structure / disagreement / stress composite / capital flow / holder velocity / cycle / stablecoin)
- Daily bars: 2259

## Top 10 derived factors by |IC|
| Factor | IC | t-stat | Decile spread |
|---|---|---|---|
| rr_x_lth_change | -0.222 | -10.05 | -0.1674
| lth_supply_velocity_z180 | -0.165 | -7.44 | -0.1495
| ssr_change_30d_z180 | +0.163 | +7.34 | +0.1553
| lth_supply_velocity_z90 | -0.162 | -7.48 | -0.1284
| rr_x_cycle_age | +0.142 | +6.44 | +0.0292
| sopr_minus_nupl_z180 | -0.124 | -5.61 | -0.1527
| mvrv_minus_nupl_z180 | +0.105 | +4.75 | +0.0425
| netflow_to_oi_z90 | -0.104 | -4.79 | -0.0794
| sopr_minus_nupl_z365 | -0.087 | -3.76 | -0.1070
| ssr_pctl_365 | +0.085 | +3.90 | -0.0101

## Top 10 strategy variants
| Variant | Sharpe | Total% | MDD% | N_long | N_short |
|---|---|---|---|---|---|
| lth_supply_velocity_z180_z0.5 | +1.030 | +894.4 | -61.72 | 655 | 771 |
| ssr_pctl_365_z0.5 | +1.022 | +1062.0 | -56.65 | 821 | 850 |
| ssr_pctl_365_z1.0 | +0.966 | +636.3 | -37.31 | 567 | 522 |
| rr_x_cycle_age_z1.0 | +0.794 | +373.8 | -50.13 | 524 | 651 |
| sopr_minus_nupl_z180_z0.5 | +0.692 | +256.9 | -46.87 | 630 | 554 |
| ssr_pctl_365_z1.5 | +0.683 | +184.8 | -31.59 | 324 | 338 |
| sopr_minus_nupl_z180_z1.0 | +0.583 | +136.6 | -35.01 | 348 | 293 |
| sopr_minus_nupl_z365_z1.5 | +0.529 | +71.5 | -39.18 | 100 | 147 |
| rr_x_cycle_age_z0.5 | +0.526 | +133.8 | -68.47 | 727 | 840 |
| rr_x_lth_change_z1.5 | +0.509 | +82.3 | -31.54 | 229 | 132 |

## Gate B on BEST (lth_supply_velocity_z180_z0.5)
- Random Sharpe: -0.043 ± 0.391
- z-score: **+2.74**
- **PASS**