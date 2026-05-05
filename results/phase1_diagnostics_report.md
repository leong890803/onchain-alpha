# Phase 1 Diagnostics — onchain-alpha

- Total factors: 549
- Horizons tested: ['12h', '24h', '72h', '168h', '720h']
- Period: 2020-01-01 00:00:00 -> 2026-03-08 00:00:00
- A_KEEP: 233 | B_FILTER: 240 | C_REJECT: 76

## Top 30 A_KEEP factors

| Factor | H | IC | ICIR | t | Regime |
|---|---|---|---|---|---|
| btc_realized_price_usd__log | 720h | -0.272 | -0.524 | -62.9 | STABLE |
| btc_realized_price_usd__level | 720h | -0.272 | -0.524 | -62.9 | STABLE |
| btc_realized_price_usd__ewma_0.3 | 720h | -0.272 | -0.521 | -62.9 | STABLE |
| btc_realized_price_usd__ewma_0.1 | 720h | -0.272 | -0.513 | -62.8 | STABLE |
| btc_realized_price_usd__ewma_0.05 | 720h | -0.272 | -0.503 | -62.8 | STABLE |
| btc_realized_cap_usd__log | 720h | -0.261 | -0.492 | -60.4 | STABLE |
| btc_realized_cap_usd__level | 720h | -0.261 | -0.492 | -60.4 | STABLE |
| btc_realized_cap_usd__ewma_0.3 | 720h | -0.261 | -0.490 | -60.4 | STABLE |
| btc_realized_cap_usd__ewma_0.1 | 720h | -0.261 | -0.483 | -60.4 | STABLE |
| btc_realized_cap_usd__ewma_0.05 | 720h | -0.261 | -0.474 | -60.3 | STABLE |
| btc_mvrv_z_score__rzscore_365d | 720h | +0.252 | -0.925 | +55.4 | STABLE |
| btc_nupl_account_based__rzscore_365d | 720h | +0.243 | -0.917 | +53.4 | STABLE |
| btc_mvrv_z_score__zscore_365d | 720h | +0.236 | -1.108 | +53.3 | STABLE |
| rr_x_lth_change_z180d | 720h | -0.232 | -0.337 | -53.0 | STABLE |
| btc_perp_open_interest_usd__ewma_0.05 | 720h | -0.229 | -1.169 | -53.0 | STABLE |
| btc_perp_open_interest_usd__ewma_0.1 | 720h | -0.229 | -1.174 | -52.9 | STABLE |
| btc_perp_open_interest_usd__ewma_0.3 | 720h | -0.229 | -1.180 | -52.8 | STABLE |
| btc_perp_open_interest_usd__level | 720h | -0.228 | -1.184 | -52.8 | STABLE |
| btc_perp_open_interest_usd__log | 720h | -0.228 | -1.184 | -52.8 | STABLE |
| btc_mvrv_z_score__rzscore_180d | 720h | +0.227 | -0.915 | +51.1 | STABLE |
| btc_mvrv_z_score__pctl_365d | 720h | +0.217 | -1.110 | +48.9 | STABLE |
| btc_reserve_risk__rzscore_365d | 720h | +0.216 | -0.902 | +47.3 | STABLE |
| btc_nupl_account_based__rzscore_180d | 720h | +0.213 | -0.850 | +48.0 | UNSTABLE |
| btc_perp_open_interest_usd__fdiff_d0.3 | 720h | -0.212 | -1.186 | -48.9 | STABLE |
| btc_nupl_account_based__pctl_365d | 720h | +0.205 | -1.112 | +46.1 | STABLE |
| btc_nupl_account_based__zscore_365d | 720h | +0.198 | -1.183 | +44.7 | STABLE |
| btc_mvrv_z_score__rzscore_90d | 720h | +0.197 | -0.571 | +45.0 | STABLE |
| btc_reserve_risk__zscore_365d | 720h | +0.195 | -1.124 | +44.1 | STABLE |
| btc_perp_open_interest_usd__fdiff_d0.5 | 720h | -0.191 | -1.179 | -44.0 | STABLE |
| btc_mvrv_z_score__revert_90d | 720h | +0.186 | -0.808 | +42.7 | UNSTABLE |

... 203 more A_KEEP factors in CSV.
