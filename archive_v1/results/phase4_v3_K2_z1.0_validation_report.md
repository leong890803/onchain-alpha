# onchain-alpha Validation — v3_K2_z1.0

## Setup
- Version: v3, K=2, z_thr=1.0
- Selected factors: 12
- Period: 2020-01-01 -> 2026-03-08

## Full-period
- Sharpe **+2.757**  PnL **+452.16%**  DD **5.56%**  N **6677**  PF **1.34**
- Baseline (silent-bottom V3 reference): Sharpe +3.420
- Delta Sharpe: **-0.663**

## IS/OOS
| Slice | N | Sharpe | PnL | DD |
|---|---|---|---|---|
| IS | 4709 | +2.666 | +249.0% | 5.56% |
| OOS | 1966 | +3.106 | +56.4% | 3.53% |

## Walk-Forward
| Fold | Period | N | Sharpe | PnL | DD |
|---|---|---|---|---|---|
| 1 | 2021-01-11 -> 2022-01-23 | 1096 | +3.917 | +76.2% | 4.84% |
| 2 | 2022-01-23 -> 2023-02-03 | 1194 | +2.343 | +25.8% | 4.70% |
| 3 | 2023-02-03 -> 2024-02-14 | 1186 | +0.868 | +6.1% | 3.85% |
| 4 | 2024-02-14 -> 2025-02-24 | 1136 | +3.503 | +36.0% | 3.53% |
| 5 | 2025-02-24 -> 2026-03-07 | 1069 | +3.081 | +25.9% | 2.47% |

## Bootstrap CI 1000x
| Metric | Mean | 95% CI |
|---|---|---|
| Sharpe | +2.789 | [+2.25, +3.37] |
| PnL % | +487.63 | [+264.53, +838.41] |
| MDD % | -5.94 | [-8.19, -4.68] |
- P(Sharpe > 0): **100.0%**

## Monte Carlo 1000x
| Metric | Mean | 95% CI |
|---|---|---|
| MDD shuffle % | 17.16 | [11.80, 26.61] |
| PnL shuffle % | 452.16 | [452.16, 452.16] |

## Gates
- is_oos: **True**
- walk_forward: **True**
- bootstrap_ci: **True**
- monte_carlo: **True**
- trade_count: **True**
- sharpe_floor: **True**
- pf_floor: **False**
- delta_sharpe: **False**
- alpha_decay: **True**
- alpha decay ratio: **0.79**

### **REJECT (no Sharpe lift)**