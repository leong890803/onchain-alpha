# A2 — Combined V3+V4 AVERAGE Full Validation

## Strategy
- Sub 4 (vol-regime LTH) signal × 0.5 + Sub 3 (LTH velocity) signal × 0.5
- BTC daily, position-driven (long/short/flat with half-position averaging)
- Costs: 0.04% commission + 0.02% slippage per side, applied on every position change

## Full period
- Sharpe **+1.019**, Total **+530.7%**, MDD **-48.74%**
- Long bars: 1116, Short bars: 410, Position changes: 318
- Buy-and-hold ref: Sharpe +0.900, Total +832.0%

## IS/OOS 70/30
- IS  Sharpe +1.227, Total +457.3%
- OOS Sharpe +0.345, Total +11.1%

## Walk-Forward 5-fold
| Fold | Period | Sharpe | Total | MDD |
|---|---|---|---|---|
| 1 | 2021-01-11 -> 2022-01-22 | +0.713 | +26.2% | -25.85% |
| 2 | 2022-01-22 -> 2023-02-02 | +0.279 | +3.9% | -43.67% |
| 3 | 2023-02-02 -> 2024-02-13 | +1.001 | +25.4% | -20.36% |
| 4 | 2024-02-13 -> 2025-02-23 | +1.738 | +67.8% | -15.24% |
| 5 | 2025-02-23 -> 2026-03-06 | -0.454 | -16.1% | -20.43% |
- Avg Sharpe: +0.656

## Gates
- Gate A look-ahead audit: **PASS**
- Gate B random control: **FAIL**
- IS/OOS: **FAIL**
- Walk-forward: **PASS**
- Bootstrap CI Sharpe lower > 0: **PASS**
- Monte Carlo PnL lower > 0: **PASS**
- Trade count >= 50: **PASS**
- Sharpe floor >= 1.0: **PASS**
- Beat buy-and-hold: **PASS**

### **REJECT — only 7/9 gates PASS**