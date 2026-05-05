# onchain-alpha v2 — ICIR-Driven Standalone On-Chain Quant Strategy

**Created**: 2026-05-04 (v1) → 2026-05-05 (v2 rewrite)
**Status**: v2 active. v1 archived in `archive_v1/`.
**Methodology**: 4-phase pipeline + Gate A (look-ahead audit) + Gate B (random-control z≥1.96) from `C:\Users\Ray\Documents\Python\ONCHAIN_ALGO_METHODOLOGY.md`.

---

## v1 retrospective (what went wrong)

v1 produced V3 K=2 with claimed Sharpe +2.76 / OOS +3.10. After audit:
- NUPL/LTH/STH in source CSV are daily-resolution forward-filled to hourly → end-of-day price leak
- Factor shift sweep: Sharpe +2.76 at shift(1h) collapses to -1.80 at shift(24h) — alpha lived in 6-hour leak window
- After +24h fix: V1-V4 all Sharpe negative; V5 ML IS +7.69 / OOS -1.10

silent-bottom V3 (which v1 used as baseline) was also separately demoted: random-DCA at same 17/yr frequency gave Sharpe +3.29; V3 z = +1.37 (NOT statistically significant). Real alpha came from the DCA + cooldown + MVRV-exit structure, not the pillar factors.

**Conclusion**: v1's mechanism × timeframe combo (hourly entry trigger from daily-fill on-chain factors) was structurally wrong. v2 changes the framework, not the data.

---

## v2 core hypothesis

On-chain data's natural alpha lives in **long horizon (week / month) × non-entry-trigger roles** (regime, position sizing, asset rotation). v2 systematically tests 5 untested mechanism × timeframe combinations.

---

## v2 — 5 Sub-Projects

### Sub 1 — Weekly / Monthly Cycle Timing
- Resample to weekly (avoids daily-fill leak by definition)
- 12 / 26 / 52-week forward returns
- IC at extreme regimes only (top decile / bottom decile vs middle)
- Output: cycle-timing position-sizing rule

### Sub 2 — Position Sizing Modulator (NOT entry trigger)
- Base = buy-and-hold OR random-DCA
- On-chain modulates SIZE only (e.g., quintile sizing on MVRV-Z)
- V2a linear, V2b quintile, V2c volatility-targeted with on-chain override

### Sub 3 — Cross-Metric Derived Factors
- New factor library: term structure, disagreement (SOPR-NUPL), stress composites (OI×NUPL), velocity
- Gate A + Gate B on every candidate before approval

### Sub 4 — Volatility Regime + On-Chain Conditional
- Vol regime classifier (low / mid / high)
- Within each regime, find best on-chain factor
- Strategy = regime-conditional factor selection

### Sub 5 — Cycle-Phase Asset Rotation
- BTC on-chain → phase (bull-early/late, bear-early/late, chop)
- Each phase has historical optimal BTC / ETH / SOL allocation
- Rotation strategy

---

## Mandatory gates (every sub-project)

| Gate | Threshold |
|---|---|
| **Gate A** — Look-ahead audit suite | All 5 tests pass |
| **Gate B** — Random control significance | z ≥ 1.96 vs same-frequency same-mechanism random |
| **Gate C** — Beat buy-and-hold | Strategy Sharpe > B&H Sharpe |
| Standard 5-gate | IS/OOS, WF, Bootstrap CI, Monte Carlo, trade count ≥ 50 |

If Gate B fails → STOP this sub, document, move to next.

---

## Execution order

1. **Pre-flight** (0.5 day): re-test silent-bottom V3 with +24h NUPL/LTH/STH shift; check ETH/SOL data; define cycle anchor dates
2. **Sub 2** (1 day): sizing modulator — lowest effort, highest expected value
3. **Sub 1** (1-2 days): cycle timing — tests weekly/monthly horizon
4. **Sub 4** (1-2 days): vol regime — well-understood quant tech
5. **Sub 3** (2-3 days): derived factors — most experimental
6. **Sub 5** (1-2 days): rotation — requires ETH/SOL data alignment
7. **Final consolidation** (0.5 day)

**Total: 7-12 working days**

---

## Decision criteria

| Outcome | Definition |
|---|---|
| **Win** | ≥ 1 sub-project passes Gate A+B+5-gate → production candidate |
| **Partial** | One shows alpha but only with new data investment (Glassnode subscription) |
| **Closed** | All 5 fail Gate B → permanent archive |

---

## v2 directory structure

```
C:\Users\Ray\Dev\onchain-alpha\
├── PROJECT_PLAN.md           (this file — v2)
├── CLAUDE.md
├── README.md
├── archive_v1\               (all v1 invalid code)
│   ├── alpha\
│   ├── strategy\
│   ├── live\
│   ├── selection.py
│   ├── run_alpha.py
│   ├── run_validation.py
│   ├── results\
│   └── V1_ONCHAIN_ALPHA_RESULTS_invalid.md
├── src\
│   ├── factor_lab\           (kept: data_loader, factor_builder, diagnostics, audit_lookahead)
│   ├── backtest\             (kept: engine.py)
│   ├── validation\           (kept: framework.py)
│   └── v2\
│       ├── common\           (shared random control, B&H benchmarks)
│       ├── sub1_cycle\
│       ├── sub2_sizing\
│       ├── sub3_derived\
│       ├── sub4_volregime\
│       └── sub5_rotation\
├── results\
│   ├── preflight\
│   ├── sub1\
│   ├── sub2\
│   ├── sub3\
│   ├── sub4\
│   ├── sub5\
│   └── ONCHAIN_ALPHA_V2_RESULTS.md     (final, written after all 5 done)
├── data\
├── notebooks\
└── tests\
```

---

## What we KEEP from v1 (still useful)

- `src/factor_lab/data_loader.py` — clean
- `src/factor_lab/factor_builder.py` — has +24h fix for daily metrics
- `src/factor_lab/diagnostics.py` — clean
- `src/factor_lab/audit_lookahead.py` — Gate A audit suite
- `src/backtest/engine.py` — has min_hold fix, but only used as REFERENCE; v2 sub-projects build their own backtester appropriate to their mechanism
- `src/validation/framework.py` — Gate B + bootstrap + MC

## What we DELETE / ARCHIVE

- `src/alpha/signals.py` — v1 entry trigger logic (fundamentally wrong mechanism)
- `src/strategy/` — v1 strategy
- `src/live/` — v1 paper/live
- `src/factor_lab/selection.py` — v1 selection (used wrong factor library)
- `src/backtest/run_alpha.py` — v1 backtest sweep
- `src/validation/run_validation.py` — v1 validation harness

All moved to `archive_v1/` for reference but NOT used in v2.

---

## Cardinal Rules (v2-specific)

1. **NEVER** use NUPL / LTH / STH at hourly frequency without +24h shift
2. **NEVER** declare alpha without Gate B random-control z ≥ 1.96
3. **NEVER** declare alpha without Gate C beat-buy-and-hold
4. **EVERY** new factor must pass Gate A look-ahead audit
5. **NEVER** delete v1 archive (it documents what doesn't work)
6. Keep 1 sub-project's code in 1 directory; don't cross-contaminate
7. Each sub-project produces 1 markdown report in `results/subN/`
8. Reproducibility: seed=42 in all stochastic methods
