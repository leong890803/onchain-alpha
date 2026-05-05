# onchain-alpha

ICIR-driven standalone BTC on-chain quant strategy. No price-based alpha;
trades long/short based purely on validated on-chain factors.

## Status

Phase 0 — scaffolding. See `PROJECT_PLAN.md` for full roadmap.

## Quick Start

```bash
# Install
pip install -r requirements.txt

# Phase 1 diagnostics
python -m src.factor_lab.diagnostics

# Phase 3 backtest
python -m src.backtest.engine --version v3 --K 2

# Phase 4 validation
python -m src.validation.run_validation --version v3 --K 2
```

## Architecture

- `src/factor_lab/` — factor builder, ICIR diagnostics
- `src/alpha/` — alpha combination methods (ICIR-weighted, pillar, regime)
- `src/strategy/` — main strategy class
- `src/backtest/` — standalone backtester
- `src/validation/` — 5-gate validation framework
- `src/live/` — paper + live trading

## Inspiration

silent-bottom V3 (BTC on-chain DCA, Sharpe +3.42) proved BTC on-chain
alone has tradable alpha. This project extends that idea to a fully
independent strategy with long+short capability and proprietary
factor library.
