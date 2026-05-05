# Sub 4 — Vol regime conditional alpha

## Setup
- Daily bars: 2259
- Vol regime tertile (LOW/MID/HIGH) on 30d realized vol, 180d rolling rank
- Forward horizon: 30 days

## Top 10 strategy variants
| Variant | Sharpe | Total% | MDD% | N_long | N_short |
|---|---|---|---|---|---|
| btc_lth_supply_z1.0 | +1.006 | +954.1 | -62.10 | 1240 | 351 |
| btc_lth_supply_z0.5 | +0.893 | +706.7 | -80.88 | 1360 | 548 |
| btc_nupl_account_based_z0.5 | +0.673 | +278.7 | -68.70 | 795 | 860 |
| btc_lth_supply_z1.5 | +0.632 | +200.4 | -65.16 | 868 | 194 |
| btc_reserve_risk_z0.5 | +0.617 | +217.4 | -71.51 | 931 | 820 |
| btc_ssr_z0.5 | +0.614 | +212.3 | -81.74 | 874 | 859 |
| btc_reserve_risk_z1.0 | +0.549 | +149.9 | -72.81 | 672 | 613 |
| btc_ssr_z1.0 | +0.549 | +147.8 | -77.90 | 634 | 623 |
| btc_sopr_adjusted_z1.5 | +0.509 | +74.8 | -40.25 | 110 | 71 |
| btc_ssr_z1.5 | +0.460 | +86.5 | -68.37 | 356 | 388 |

## Buy-and-hold reference: Sharpe +0.900
## Gate B on BEST (btc_lth_supply_z1.0)
- Random Sharpe: -0.089 ± 0.307
- z-score: **+3.57**
- **PASS**