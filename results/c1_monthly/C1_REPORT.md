# C1 — Monthly bars exploration

## Setup
- Monthly bars: 75
- Period: 2020-01-31 -> 2026-03-31

## Monthly IC table
| Metric | h1m | h3m | h6m | h12m |
|---|---|---|---|---|
| btc_mvrv_z_score | +0.021 | -0.128 | -0.333 | -0.463 |
| btc_nupl_account_based | +0.022 | -0.111 | -0.321 | -0.424 |
| btc_reserve_risk | -0.048 | -0.170 | -0.397 | -0.512 |
| btc_perp_open_interest_usd | -0.230 | -0.356 | -0.395 | -0.459 |
| btc_lth_supply | -0.066 | -0.074 | -0.047 | +0.081 |
| btc_sopr_adjusted | +0.089 | +0.189 | +0.016 | +0.116 |
| btc_ssr | +0.079 | +0.088 | +0.100 | +0.148 |

## Top strategies
| Variant | Sharpe | Total% | MDD% |
|---|---|---|---|
| btc_ssr_h12m_z0.5 | +0.644 | +236.8 | -54.61 |
| btc_ssr_h12m_z1.0 | +0.244 | +15.2 | -62.87 |
| btc_lth_supply_h12m_z1.0 | +0.225 | +6.2 | -69.32 |
| btc_lth_supply_h12m_z0.5 | +0.124 | -31.2 | -78.03 |
| btc_sopr_adjusted_h3m_z1.0 | +0.061 | -1.5 | -42.77 |
| btc_sopr_adjusted_h3m_z0.5 | -0.115 | -45.0 | -74.21 |
| btc_nupl_account_based_h12m_z0.5 | -0.396 | -87.0 | -87.06 |
| btc_mvrv_z_score_h12m_z0.5 | -0.409 | -87.8 | -87.87 |
| btc_reserve_risk_h12m_z0.5 | -0.487 | -89.9 | -89.91 |
| btc_perp_open_interest_us_h12m_z1.0 | -0.546 | -87.0 | -87.64 |

## Buy-and-hold (monthly): Sharpe +0.807
## Random baseline: -0.090 ± 0.411