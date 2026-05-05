# Sub 5 — Cycle-phase asset rotation

## Setup
- Common period: 2020-08-11 -> 2026-03-08  (2036 bars)
- Universe: BTC, ETH, SOL

## Phase distribution
| Phase | Bars | Pct |
|---|---|---|
| BULL_EARLY | 145 | 7.1% |
| BULL_LATE | 537 | 26.4% |
| BEAR_EARLY | 48 | 2.4% |
| BEAR_LATE | 522 | 25.6% |
| CHOP | 784 | 38.5% |

## Baselines
- BTC B&H: Sharpe +0.836
- ETH B&H: Sharpe +0.769
- SOL B&H: Sharpe +1.075
- Equal-weight: Sharpe +1.050

## Rotation strategies
| Variant | Sharpe | Total% | MDD% |
|---|---|---|---|
| Alt-season (heavy alts in bull, BTC in bear) | +1.148 | +1994.8 | -79.89 |
| Defensive (BTC + cash; cash modeled as no-position | +1.138 | +1101.6 | -67.97 |
| Conservative (cash-equiv via BTC bias in bear, alt | +1.040 | +1243.4 | -80.84 |
| Aggressive growth (high alts in early bull) | +1.028 | +1056.3 | -79.04 |

## Gate B on BEST
- Random rotation: +1.069 ± 0.102
- z-score: **+0.78**
- **FAIL**