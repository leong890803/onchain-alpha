# D1+D2 — Full validation on v2.5 winners

Period: 2020-01-01 -> 2026-03-08
Buy-and-hold: Sharpe +0.900, Total +832.0%

## C2 Trend_LTH (z=1.0)

### Full period
- Sharpe **+1.268**, Total +1751.9%, MDD -41.61%
- L 838, S 446

### IS/OOS
- IS  Sharpe +1.684, Total +2077.1%
- OOS Sharpe -0.098, Total -14.9%

### Walk-Forward
| Fold | Period | Sharpe | Total | MDD |
|---|---|---|---|---|
| 1 | 2021-01-11 -> 2022-01-22 | +2.607 | +405.5% | -26.47% |
| 2 | 2022-01-22 -> 2023-02-02 | +0.929 | +25.4% | -16.92% |
| 3 | 2023-02-02 -> 2024-02-13 | -0.339 | -16.7% | -41.61% |
| 4 | 2024-02-13 -> 2025-02-23 | +0.962 | +40.1% | -25.58% |
| 5 | 2025-02-23 -> 2026-03-06 | -0.837 | -26.0% | -37.34% |
- Avg Sharpe +0.664
- Positive folds: 3/5

### Bootstrap CI Sharpe 95% [+0.50, +2.03]
P(>0)=99.9%

### Gate B z-score: **+3.33**

### Gates (8/9)
- Gate A look-ahead: **PASS**
- Gate B random control: **PASS**
- IS/OOS: **FAIL**
- Walk-forward: **PASS**
- Bootstrap CI Sharpe lower > 0: **PASS**
- Monte Carlo PnL lower > 0: **PASS**
- Trade count >= 50: **PASS**
- Sharpe floor >= 1.0: **PASS**
- Beat buy-and-hold: **PASS**

### **PROVISIONAL (1 fail)**

---

## C3 Tuned (60/180/1.0/180)

### Full period
- Sharpe **+1.371**, Total +2299.5%, MDD -65.16%
- L 1150, S 245

### IS/OOS
- IS  Sharpe +1.182, Total +612.5%
- OOS Sharpe +2.077, Total +249.9%

### Walk-Forward
| Fold | Period | Sharpe | Total | MDD |
|---|---|---|---|---|
| 1 | 2021-01-11 -> 2022-01-22 | +2.008 | +203.2% | -25.34% |
| 2 | 2022-01-22 -> 2023-02-02 | -1.036 | -41.7% | -60.80% |
| 3 | 2023-02-02 -> 2024-02-13 | +0.711 | +23.9% | -29.25% |
| 4 | 2024-02-13 -> 2025-02-23 | +1.671 | +88.6% | -20.13% |
| 5 | 2025-02-23 -> 2026-03-06 | +1.981 | +98.3% | -18.45% |
- Avg Sharpe +1.067
- Positive folds: 4/5

### Bootstrap CI Sharpe 95% [+0.57, +2.20]
P(>0)=99.9%

### Gate B z-score: **+2.41**

### Gates (9/9)
- Gate A look-ahead: **PASS**
- Gate B random control: **PASS**
- IS/OOS: **PASS**
- Walk-forward: **PASS**
- Bootstrap CI Sharpe lower > 0: **PASS**
- Monte Carlo PnL lower > 0: **PASS**
- Trade count >= 50: **PASS**
- Sharpe floor >= 1.0: **PASS**
- Beat buy-and-hold: **PASS**

### **ADOPT**

---
