# CLAUDE.md — onchain-alpha v2

## Language
- 繁體中文 chat with user; English for code/docs.

## Mission (v2)
Test 5 untested mechanism × timeframe combinations for on-chain alpha.
v1 (hourly entry trigger) failed; v2 explores cycle timing / sizing / derived factors / vol regime / rotation.

See `PROJECT_PLAN.md` for full plan.

## Cardinal Rules (NEVER violate)
1. Never use NUPL/LTH/STH at hourly frequency without +24h shift
2. Never declare alpha without Gate B random-control z ≥ 1.96
3. Never declare alpha without Gate C beat-buy-and-hold
4. Every new factor must pass Gate A look-ahead audit (`src/factor_lab/audit_lookahead.py`)
5. Never delete `archive_v1/` (records what doesn't work)
6. seed=42 for all stochastic methods
7. No look-ahead bias (.shift(1) on all signals)
8. Realistic costs: 0.04% commission + 0.02% slippage per side

## Data
`C:\Users\Ray\Documents\Python\Historical data\btc_12_metrics_1h_with_24h_filled.csv` + `btc_ssr_1h.csv`.
**Daily-filled metrics (NUPL, LTH, STH) require +24h shift before use.**

## Phase Status (v2)
- [ ] Pre-flight
- [ ] Sub 2 — Sizing modulator
- [ ] Sub 1 — Weekly/monthly cycle timing
- [ ] Sub 4 — Vol regime conditional
- [ ] Sub 3 — Cross-metric derived factors
- [ ] Sub 5 — Cycle-phase rotation
- [ ] Final consolidation

## Reference (always run before believing any backtest)
- Gate A audit: `src/factor_lab/audit_lookahead.py`
- Gate B random control: pattern from `C:\Users\Ray\Dev\silent-bottom\antigravity_silent_bottom\src\audit_v3_alpha_proof.py`
