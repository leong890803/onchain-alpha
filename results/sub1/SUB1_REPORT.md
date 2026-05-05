# Sub 1 — Weekly cycle-extreme timing

## Setup
- Weekly bars: 323
- Period: 2020-01-05 -> 2026-03-08
- Forward horizons tested: 12/26/52 weeks

## Buy-and-hold reference
- Weekly Sharpe **+0.908**, Total +812.0%, MDD -75.15%

## Top 10 strategy variants (by Sharpe)
| Variant | Sharpe | Total% | MDD% | N_long_w | N_short_w |
|---|---|---|---|---|---|
| btc_perp_open_interest_us_h52_LO | +0.819 | +227.2 | -33.02 | 93 | 0 |
| btc_lth_supply_h52_LO | +0.527 | +122.9 | -47.04 | 128 | 0 |
| btc_lth_supply_h26_LO | +0.512 | +103.3 | -47.04 | 76 | 0 |
| btc_perp_open_interest_us_h12_LO | +0.437 | +53.2 | -22.62 | 48 | 0 |
| btc_sopr_adjusted_h12_LO | +0.308 | +30.1 | -60.77 | 144 | 0 |
| btc_perp_open_interest_us_h26_LO | +0.254 | +22.6 | -33.02 | 67 | 0 |
| btc_sopr_adjusted_h52_LO | +0.244 | +5.4 | -75.15 | 226 | 0 |
| btc_sopr_adjusted_h26_LO | +0.223 | +2.1 | -75.15 | 192 | 0 |
| btc_mvrv_z_score_h52_LO | +0.099 | -13.5 | -65.23 | 151 | 0 |
| btc_lth_supply_h12_LO | +0.077 | -11.9 | -51.56 | 48 | 0 |

## Gate B on BEST variant (btc_perp_open_interest_us_h52_LO)
- Random control: +0.882 ± 0.029
- z-score: **-2.16**
- **FAIL**