# E2 — Cross-asset test: C3 Tuned BTC signal applied to ETH/SOL

## Hypothesis
BTC on-chain LTH supply dynamics + BTC vol regime should also predict
ETH and SOL prices, since BTC tends to lead crypto cycle.

## Results
| Asset | Sharpe | B&H Sharpe | Δ vs B&H | z vs random | Gate B |
|---|---|---|---|---|---|
| BTC | +1.371 | +0.900 | +0.472 | +2.41 | PASS |
| ETH | +1.165 | +0.950 | +0.215 | +1.89 | FAIL |
| SOL | +1.210 | +1.075 | +0.136 | +1.43 | FAIL |

## Interpretation
If ETH/SOL also pass Gate B with similar z-score, the BTC LTH signal
carries cross-asset alpha. If only BTC passes, the signal is BTC-specific.