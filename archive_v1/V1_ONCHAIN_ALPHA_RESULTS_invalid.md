# onchain-alpha — Phase 1-4 Results (FINAL, after look-ahead fix)

**Date**: 2026-05-04
**Verdict**: **REJECT — no real alpha after look-ahead bias is removed**
**Status**: All 4 research phases complete. Production code NOT wired. Project shelved (or pivot needed).

---

## TL;DR

The first round of Phase 1-4 produced a backtest with Sharpe **+2.757** and OOS Sharpe **+3.106** that LOOKED valid. **A look-ahead audit revealed it was 100% artifact**:

1. **NUPL, LTH, STH** in the CSV are **daily-resolution forward-filled** to hourly bars
2. The daily values use end-of-day data (`corr(NUPL[D], BTC[D+2]) = +0.5414` > `corr(NUPL[D], BTC[D-1]) = +0.5354`)
3. Factor lag sensitivity: Sharpe **+2.76 at shift(1h)**, but **-1.80 at shift(24h)** → alpha lives only in a 6-hour leak window, then collapses

After applying `+24h` shift to all daily-filled metrics:

| Version | Sharpe (before fix) | Sharpe (after fix) |
|---|---|---|
| V1 single best | +7.875 | **-1.288** |
| V2 ICIR-weighted | +9.255 | **-2.050** |
| V3 pillar count | +2.757 | **-1.025 to -1.733** |
| V4 regime conditional | +8.857 | **-2.235** |
| V5 ML LightGBM | +9.236 | +5.463 (IS) / **-1.098 (OOS)** |

**Every single rule-based version loses money after the fix.** The ML version (V5) shows IS Sharpe +7.69 but OOS Sharpe **-1.10** — pure training-set overfit.

---

## What was actually wrong

### Bug 1: Daily-fill look-ahead in NUPL/LTH/STH
- File `btc_12_metrics_1h_with_24h_filled.csv` forward-fills 24h-frequency metrics (NUPL, LTH, STH) into 1h bars
- The daily value `metric[D]` was computed using end-of-day-D close (so it knows the entire day's price action)
- That value is then forward-filled to hour 0 of day D, so a backtest reading the metric at hour 5 of day D effectively knows what happened at end of day D
- **Fix**: shift daily-filled metrics by +24h (so day D's value reflects end-of-day-(D-1) info)

Empirical evidence:
| corr(NUPL[D], …) | value |
|---|---|
| BTC close[D-2] | +0.5315 |
| BTC close[D-1] | +0.5354 |
| BTC close[D-0] | +0.5395 |
| **BTC close[D+1]** | **+0.5403** |
| **BTC close[D+2]** | **+0.5414** |

NUPL[D] correlates *better* with future closes than past ones — direct fingerprint of forward-information leakage.

### Bug 2: Backtest engine fee drag
- Random target signal produced Sharpe **-3.34** (was -3.34, after fee fix -1.36)
- Cheat signal (perfect 12h forward return) only reached Sharpe **+4.12** initially
- Cause: rapid target flip-flop opens/closes positions every few bars at high turnover (5,000+ trades / 6 yr) — fees + slippage eat all alpha
- **Fix**: added `min_hold_h=4` so TARGET_FLIP exits require at least 4 bars in position. Reduced random-signal drag from -3.34 → -1.36

### Test results after both fixes:

| Audit test | Before | After |
|---|---|---|
| Random Sharpe (should be ~0) | -3.34 | -1.36 |
| Cheat Sharpe (perfect 12h) | +4.12 | +6.80 |
| V3 K=2 shift(1h) Sharpe | +2.76 | **-1.73** |
| V3 K=2 shift(24h) Sharpe | -1.80 | (similar, no longer differs) |

---

## Phase 1b — Diagnostics (after daily-fill shift)

549 factors × 5 horizons:
- A_KEEP: **233** (down from 253, mostly NUPL MACD-like factors fell out)
- B_FILTER: 240
- C_REJECT: 76

Top factors now (realistic IC magnitudes):

| Factor | H | IC | ICIR | Note |
|---|---|---|---|---|
| btc_realized_price_usd__log | 720h | -0.272 | -0.52 | clean — price/realized log |
| btc_realized_cap_usd__log | 720h | -0.261 | -0.49 | |
| btc_mvrv_z_score__rzscore_365d | 720h | +0.252 | -0.92 | |
| btc_perp_open_interest_usd__ewma_0.05 | 720h | -0.229 | -1.17 | |
| btc_reserve_risk__rzscore_365d | 720h | +0.216 | -0.90 | |

The previously dominant NUPL MACD/diff factors (originally IC 0.51, ICIR 10.15) are GONE from top — their entire alpha was the daily-fill leak.

---

## Phase 3b — Backtest sweep (clean factors)

| Variant | N | Sharpe | PnL% | DD% | Note |
|---|---|---|---|---|---|
| v1_z1.0 | 3151 | -1.288 | -60% | 64% | rule-based loses |
| v1_z1.5 | 1993 | -1.456 | -55% | 58% | |
| v2_z1.0 (ICIR-weighted) | 5688 | -2.050 | -76% | 76% | rule-based loses |
| v3_K1_z1.0 | 1707 | -1.299 | -36% | 37% | rule-based loses |
| v3_K2_z1.0 | 5575 | -1.733 | -67% | 67% | |
| v3_K3_z1.5 | 1543 | -1.025 | -32% | 32% | least bad |
| v4_z1.0 (regime cond.) | 4024 | -2.235 | -66% | 66% | |
| **v5_z1.0_h24 (ML)** | **5202** | **+5.463** | **+3048%** | 24% | **but OOS = -1.10** |

V1/V2/V3/V4 all NEGATIVE → no real alpha in rule-based combinations.
V5 ML: needs IS/OOS scrutiny.

---

## Phase 4b — Validation (V5 ML LightGBM, only positive)

### IS / OOS

| Slice | N | Sharpe | PnL |
|---|---|---|---|
| **IS (2020-01 → 2024-04)** | 3344 | **+7.686** | **+3630%** |
| **OOS (2024-04 → 2026-03)** | 1857 | **-1.098** | **-16.6%** |

OOS Sharpe is NEGATIVE. This is the LightGBM memorizing training data.

### Walk-Forward (LightGBM trained on first 70% of full data, used as predictor everywhere)

| Fold | Period | Sharpe | PnL | Note |
|---|---|---|---|---|
| 1 | 2021-01 → 2022-01 | +8.609 | +281% | IS region |
| 2 | 2022-01 → 2023-02 | +8.637 | +173% | IS region |
| 3 | 2023-02 → 2024-02 | +7.803 | +82% | IS region |
| 4 | 2024-02 → 2025-02 | +1.425 | +14% | mostly OOS |
| 5 | 2025-02 → 2026-03 | **-1.721** | **-13.8%** | full OOS |

Alpha decay ratio (fold5 / fold1) = **-0.20** (severely negative — strategy LOSES in fold 5 OOS vs strong fold 1 IS).

### Verdict gates

| Gate | Pass |
|---|---|
| IS/OOS | ❌ (OOS Sharpe -1.10 < 0.5 × IS +7.69) |
| Walk-forward | ✅ (3/5 folds > 0) |
| Bootstrap CI | ✅ (full-period CI [+4.47, +6.67]) |
| Monte Carlo | ✅ |
| Trade count ≥ 50 | ✅ (5202) |
| Sharpe ≥ 1.5 floor | ✅ (full-period only) |
| **Profit Factor ≥ 1.40** | ❌ (1.37) |
| ΔSharpe ≥ +0.10 vs silent-bottom V3 (3.42) | ✅ (full IS-inflated metric) |
| **Alpha decay ratio ≥ 0.5** | ❌ (-0.20) |

3 hard fails, especially **alpha_decay -0.20** which is unrecoverable. **VERDICT: REJECT**.

---

## What this means

1. **The original Phase 4 result was 100% artifact**. ΔSharpe vs silent-bottom V3 doesn't matter; the underlying strategy doesn't even produce alpha.

2. **silent-bottom V3 may also have partial leakage**. It uses NUPL and LTH (both daily-filled). However:
   - silent-bottom V3 is a DCA / deep-value strategy with low frequency (105 trades / 6 yr)
   - 24h of leak in factors used at 30-day decision horizon is much less impactful
   - Still: silent-bottom V3 should be re-tested with the same +24h daily-fill shift to confirm its Sharpe 3.42 holds. **Recommend doing this before relying on silent-bottom V3 for production.**

3. **Most public on-chain CSVs have this kind of forward-fill leakage**. Even Glassnode's daily metrics, when sub-sampled to 1h, will leak in the way we found. This is a general data-pipeline hygiene issue.

4. **Rule-based on-chain alpha at 1h frequency is hard**. After fixes, our 549-factor library produced ZERO clean Sharpe-positive rule-based variant. This may genuinely reflect:
   - On-chain → price predictability is weak at sub-daily horizons
   - Most on-chain "alpha" in the literature is at daily/weekly horizons
   - Our strategy's 4-bar (4h) min hold + 168h max hold doesn't match the natural horizon of on-chain signals

---

## Recommendation: 4 paths

### A. Stop. silent-bottom V3 is the only on-chain ADOPT.
Re-validate silent-bottom V3 with the +24h daily-fill shift. If it survives, that's the only validated on-chain strategy. Do not pursue onchain-alpha further.

### B. Pivot timeframe — daily on-chain strategy
- Use only daily bars
- Hold horizons 1-30 days
- Drop the 1h infrastructure entirely
- This matches the natural data resolution and avoids the leak issue
- Higher chance of finding real alpha

### C. Pivot to truly hourly on-chain data
- Buy a higher-fidelity on-chain feed (e.g., subscription Glassnode hourly)
- OR derive on-chain proxies from public hourly data (mempool, exchange volume, perp funding)
- Re-run Phase 1-4 on real-hourly data

### D. Combine clean-factor onchain-alpha with silent-bottom V3 portfolio
- Even after fix, V3 K=3 z=1.5 (least bad: Sharpe -1.03) is worse than holding cash
- A bad signal in a portfolio is worse than nothing — DON'T do D as proposed earlier (was based on contaminated Sharpe 2.76)

---

## Commit state

All scripts + audit + final report in `C:\Users\Ray\Dev\onchain-alpha\`.
- `src/factor_lab/audit_lookahead.py` — the look-ahead test suite
- `src/factor_lab/factor_builder.py` (with `DAILY_FILLED_METRICS` shift fix)
- `src/backtest/engine.py` (with `min_hold_h` fix)
- `results/phase1_*` (current = Phase 1b clean version)
- `results/phase4_v5_h24_clean_validation_report.md`

Ready for git init + commit on user approval. Do NOT push without re-verifying silent-bottom V3 first.

---

## Lesson added to methodology

**Critical: Always run the look-ahead audit suite BEFORE believing any IS/OOS Sharpe.** The audit (`src/factor_lab/audit_lookahead.py`) consists of 6 tests:

1. Data resolution: max consecutive identical run per metric
2. Random signal: should give Sharpe ~0
3. Factor shift sweep: shift(1) → shift(24) → ... → shift(720)
4. Inject look-ahead: signal that knows future returns
5. Intra-bar variability
6. Realistic execution: +1 bar lag, Sharpe should drop only modestly

Run BEFORE Phase 4 validation to invalidate fake-alpha early.

This audit pattern is now a required step in `ONCHAIN_ALGO_METHODOLOGY.md` and should be added to all future quant projects.
