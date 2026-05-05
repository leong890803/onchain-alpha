# onchain-alpha Validation — v5_h24_clean

## Setup
- Version: v5, K=2, z_thr=1.0
- Selected factors: 12
- Period: 2020-01-01 -> 2026-03-08

## Full-period
- Sharpe **+5.463**  PnL **+3047.87%**  DD **24.43%**  N **5202**  PF **1.37**
- Baseline (silent-bottom V3 reference): Sharpe +3.420
- Delta Sharpe: **+2.043**

## IS/OOS
| Slice | N | Sharpe | PnL | DD |
|---|---|---|---|---|
| IS | 3344 | +7.686 | +3630.3% | 2.73% |
| OOS | 1857 | -1.098 | -16.6% | 24.43% |

## Walk-Forward
| Fold | Period | N | Sharpe | PnL | DD |
|---|---|---|---|---|---|
| 1 | 2021-01-11 -> 2022-01-23 | 919 | +8.609 | +281.1% | 2.73% |
| 2 | 2022-01-23 -> 2023-02-03 | 925 | +8.637 | +173.2% | 2.30% |
| 3 | 2023-02-03 -> 2024-02-14 | 936 | +7.803 | +81.8% | 1.37% |
| 4 | 2024-02-14 -> 2025-02-24 | 1049 | +1.425 | +14.4% | 13.07% |
| 5 | 2025-02-24 -> 2026-03-07 | 998 | -1.721 | -13.8% | 19.59% |

## Bootstrap CI 1000x
| Metric | Mean | 95% CI |
|---|---|---|
| Sharpe | +5.564 | [+4.47, +6.67] |
| PnL % | +3771.53 | [+1302.51, +8937.55] |
| MDD % | -8.52 | [-13.68, -5.13] |
- P(Sharpe > 0): **100.0%**

## Monte Carlo 1000x
| Metric | Mean | 95% CI |
|---|---|---|
| MDD shuffle % | 133.61 | [90.35, 211.53] |
| PnL shuffle % | 3047.87 | [3047.87, 3047.87] |

## Gates
- is_oos: **False**
- walk_forward: **True**
- bootstrap_ci: **True**
- monte_carlo: **True**
- trade_count: **True**
- sharpe_floor: **True**
- pf_floor: **False**
- delta_sharpe: **True**
- alpha_decay: **False**
- alpha decay ratio: **-0.20**

### **REJECT**