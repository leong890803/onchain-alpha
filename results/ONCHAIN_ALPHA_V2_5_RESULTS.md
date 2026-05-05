# onchain-alpha v2.5 — A Production + C Exploration Final Results

**Date**: 2026-05-05
**Status**: A1+A2 (production validation) + C1+C2+C3 (exploration) complete
**Verdict**: 2 strong winners found through exploration. Best variant **Trend_LTH (Sharpe +1.27, z=+3.71)** + tuned **Vol_LTH_60d (Sharpe +1.37, z=+2.44)**. Combined V3+V4 fails OOS.

---

## Summary table — all v2 + v2.5 variants

| Variant | Sharpe | z vs random | Gate B | OOS verdict |
|---|---|---|---|---|
| Sub 4 baseline (vol_win=30, rank=180) | +1.006 | +3.57 | ✅ PASS | not tested OOS |
| Sub 3 best (LTH velocity z180) | +1.030 | +2.74 | ✅ PASS | not tested OOS |
| **A2 V3+V4 AVERAGE** | +1.019 | +1.70 | ❌ FAIL | **OOS Sharpe +0.345 — FAIL** |
| C1 Monthly best (SSR h12m) | +0.644 | +1.79 | ❌ FAIL | — |
| **C2 Trend regime + LTH z=1.0** | **+1.268** | **+3.71** | ✅ **PASS** | not tested OOS |
| C2 OI-velocity + SOPR z=1.0 | +1.054 | +2.83 | ✅ PASS | not tested OOS |
| **C3 Tuned Sub 4 (60/180/1.0/180)** | **+1.371** | **+2.44** | ✅ **PASS** | not tested OOS |

Buy-and-hold reference: **Sharpe +0.900**, Total +832%, MDD -76.6%

---

## A1+A2 — Production (combined V3+V4) verdict: REJECT

Combined V3+V4 AVERAGE strategy:
- Full Sharpe +1.019 (better risk-adj than each alone, MDD -48% vs -63%/-65%)
- 7/9 gates PASS, but 2 critical fails:
  - **Gate B**: z=+1.70 (just below 1.96 threshold)
  - **IS/OOS**: IS Sharpe +1.227, OOS Sharpe +0.345 (decay)
  - Walk-forward fold 5 (2025-02 → 2026-03) Sharpe **-0.454** ← active alpha decay
- Conclusion: combination doesn't help; each individual signal is better alone

---

## C1 Monthly bars — FAIL

Monthly IC table (h=12m horizon):

| Metric | h=12m IC |
|---|---|
| btc_reserve_risk | -0.512 |
| btc_mvrv_z_score | -0.463 |
| btc_perp_open_interest_usd | -0.459 |
| btc_nupl_account_based | -0.424 |

Strong negative IC at 12-month horizon — but strategies that exploit it (short BTC at high MVRV/RR) lose money in 2020-2026 because of the underlying bull run.

Best variant Sharpe +0.644 (SSR h12m z0.5), z=+1.79. FAIL.

---

## C2 Alternative regime taxonomy — TWO PASS

### Trend regime (px vs 200d MA + slope)
Best: **Trend_btc_lth_supply_z1.0** Sharpe **+1.268**, Total +1752%, MDD -41.6%, z=**+3.71**

LTH IC by trend regime:
- BULL (51.7% of time): -0.051
- MID (29.2%): +0.104
- BEAR (19.1%): +0.019

### OI velocity regime
Best: **OI_velocity_btc_sopr_adjusted_z1.0** Sharpe **+1.054**, Total +166%, MDD -11.6%, z=**+2.83**

SOPR IC by OI velocity:
- OI_FALLING: -0.232
- MID: +0.024
- OI_RISING: +0.343

### Drawdown regime — FAIL (z=+1.58)

---

## C3 Vol window grid sweep — STRONG PASS

135 variants on (vol_win × rank_win × lth_z_thr × lth_z_win).

Top 5:

| vol_win | rank_win | lth_z_thr | lth_z_win | Sharpe |
|---|---|---|---|---|
| **60d** | **180d** | **1.0** | **180d** | **+1.371** |
| 90d | 180d | 1.0 | 180d | +1.367 |
| 60d | 180d | 1.5 | 180d | +1.366 |
| 60d | 180d | 0.5 | 180d | +1.192 |
| 90d | 90d | 1.0 | 180d | +1.113 |

Best Gate B: **z=+2.44**

Key insight: longer windows on both vol (60d) and LTH-z (180d) work better than original 30d/90d. Probably because LTH supply changes are slow (smart money accumulation horizon).

---

## Final picks for production candidates

### Picks (in order of rigor)

1. **C3 Tuned vol-regime LTH** (60/180/1.0/180): Sharpe +1.371, z=+2.44
2. **C2 Trend regime + LTH**: Sharpe +1.268, z=+3.71

Both share **LTH supply** as core signal — confirms LTH is the underlying alpha source.

### Required next steps for either pick

These have NOT been validated through full OOS. Required:

1. **Re-run A2 full validation harness on each (separately)** — IS/OOS, walk-forward, bootstrap CI, Monte Carlo, Gate A audit
2. **Robustness test on signal hyperparameters** (already done for C3 grid)
3. **Combine C3 + C2 only if both pass A2 individually**, with proper cost accounting
4. **4-week paper trading** before any real capital

---

## Key insights from v2.5 cycle

1. **LTH supply is the core alpha source** in our 12-metric universe. Confirmed by 4 independent variants converging on it.
2. **Window tuning matters more than mechanism**. Same Sub 4 mechanism with 60/180/180 instead of 30/90/90 → +36% Sharpe.
3. **Trend regime > Vol regime** as conditioning variable (Sharpe 1.27 vs 1.01).
4. **Monthly bars don't help** despite strong long-horizon IC. The IC sign suggests "BTC will fall in 12m" but actual short returns lose money during sustained bull.
5. **Combining two winners reduces alpha**, doesn't enhance it. The signals overlap too much (both LTH-derived).
6. **OOS test (2024-04 → 2026-03) is harder than IS** for all variants. Recent BTC behavior may be qualitatively different from 2020-2024 cycle.

---

## What's still incomplete

- [ ] Full A2-style validation on C2 Trend_LTH winner
- [ ] Full A2-style validation on C3 Tuned winner
- [ ] Forward 6-month observation period (live data after 2026-03)
- [ ] Cross-asset application: does Trend_LTH on BTC also predict ETH/SOL?
- [ ] Paper trading scaffolding (deferred — no production candidate validated yet)

---

## Files
```
C:\Users\Ray\Dev\onchain-alpha\
├── PROJECT_PLAN.md                  v2 plan
├── src/v2/
│   ├── common/                      shared loaders + benchmarks
│   ├── preflight.py                 silent-bottom V3 retest
│   ├── sub1..5/                     v2 sub-projects
│   ├── production/
│   │   ├── combined_strategy.py     V3+V4 combination logic
│   │   └── validate_combined.py     A2 full validation harness
│   └── exploration/
│       ├── c1_monthly.py            FAIL
│       ├── c2_alt_regime.py         PASS (Trend_LTH, OI_vel_SOPR)
│       └── c3_vol_window.py         PASS (60/180/180)
└── results/
    ├── preflight/
    ├── sub1..5/
    ├── production/A2_FULL_VALIDATION_REPORT.md  (V3+V4 REJECT)
    ├── c1_monthly/                  FAIL report
    ├── c2_alt_regime/               PASS (Trend_LTH best)
    ├── c3_vol_window/               PASS (60/180/180 best)
    ├── ONCHAIN_ALPHA_V2_RESULTS.md  v2 final
    └── ONCHAIN_ALPHA_V2_5_RESULTS.md  this file (v2.5 final)
```

---

## Recommendation

**Validate C3 Tuned as primary production candidate** (highest Sharpe +1.371 of all variants tested, passes Gate B). If full A2-style validation passes, productionize. If OOS fails like A2 V3+V4, fall back to **C2 Trend_LTH** (highest Gate B z=+3.71, more robust signal).

If both fail OOS — close direction permanently and move to other algo work.
