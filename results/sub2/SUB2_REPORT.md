# Sub 2 — Position Sizing Modulator Results

## Baselines (period 2020-01-01 -> 2026-03-08)
- CONST DCA (n=49): Sharpe **+0.658**, Total +227.2%, MDD -64.65%
- BUY-AND-HOLD: Sharpe +0.900, Total +832.0%, MDD -76.63%
- RANDOM size modulator (n=20 seeds): Sharpe +0.656 ± 0.013

## Variants
| Variant | Sharpe | Total% | MDD% | dConst | z vs random | Gate B |
|---|---|---|---|---|---|---|
| v2a_alpha0.3 | +0.662 | +230.4 | -64.89 | +0.003 | +0.41 | FAIL |
| v2a_alpha0.5 | +0.663 | +231.9 | -65.05 | +0.004 | +0.51 | FAIL |
| v2a_alpha0.7 | +0.664 | +233.3 | -65.21 | +0.006 | +0.62 | FAIL |
| v2b_aggressive | +0.641 | +199.7 | -60.27 | -0.018 | -1.22 | FAIL |
| v2b_moderate | +0.647 | +209.0 | -61.88 | -0.012 | -0.76 | FAIL |
| v2b_conservative | +0.655 | +221.1 | -63.69 | -0.004 | -0.12 | FAIL |
| v2c_tv0.4 | +0.611 | +161.2 | -50.83 | -0.047 | -3.54 | FAIL |
| v2c_tv0.6 | +0.669 | +227.8 | -60.69 | +0.011 | +1.01 | FAIL |
| v2c_tv0.8 | +0.675 | +250.9 | -67.16 | +0.017 | +1.50 | FAIL |

## Best variant: **v2c_tv0.8**
- Sharpe **+0.675**, z = **+1.50**

## Verdict

**No variant passes Gate B.** Sizing modulation does not add factor alpha vs random size jitter.