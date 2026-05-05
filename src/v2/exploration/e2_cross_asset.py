"""E2 — Cross-asset test: apply BTC on-chain LTH signal to ETH/SOL prices.

Hypothesis: BTC on-chain LTH supply dynamics drive ALT prices too (BTC leads alt cycle).

Test:
  - Use BTC on-chain (LTH supply + 60d vol on BTC) as signal
  - Trade ETH and SOL price separately
  - Compare to ETH/SOL buy-and-hold + random control
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned, load_eth_ohlcv, load_sol_ohlcv
from v2.common.benchmarks import buy_and_hold_metrics
from v2.production.live_signal import compute_c3_signal, C3_PARAMS
from v2.production.combined_strategy import backtest_position_driven, _z

OUT_DIR = ROOT / "results" / "e2_cross_asset"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def random_baseline_for(prices, n_seeds=20, long_pct=0.5, short_pct=0.1):
    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        rand_metric = pd.Series(rng.standard_normal(len(prices)).cumsum(), index=prices.index)
        z = _z(rand_metric, 90)
        target = pd.Series(0, index=prices.index, dtype=int)
        target[z > z.quantile(1 - long_pct)] = 1
        target[z < z.quantile(short_pct)] = -1
        target = target.shift(1).fillna(0).astype(int)
        r = backtest_position_driven(target, prices)
        sharpes.append(r["sharpe"])
    return np.array(sharpes)


def test_asset(name, prices, btc_signal_target, label_for_random=""):
    print(f"\n[{name}]")
    bh = buy_and_hold_metrics(prices)
    print(f"  Buy-and-hold: Sharpe {bh['sharpe']:+.3f}  Total {bh['total_pct']:+.1f}%  "
          f"MDD {bh['mdd_pct']:+.2f}%")

    # Apply BTC signal to this asset
    common = prices.index.intersection(btc_signal_target.index)
    p = prices.reindex(common)
    t = btc_signal_target.reindex(common).fillna(0).astype(int)
    r = backtest_position_driven(t, p)
    print(f"  C3 Tuned signal: Sharpe {r['sharpe']:+.3f}  Total {r['total_pct']:+.1f}%  "
          f"MDD {r['mdd_pct']:+.2f}%  L {r['n_long_bars']} S {r['n_short_bars']}")

    # Random baseline
    long_pct = (t > 0).sum() / len(t)
    short_pct = (t < 0).sum() / len(t)
    rand = random_baseline_for(p, long_pct=long_pct, short_pct=short_pct)
    z = (r["sharpe"] - rand.mean()) / (rand.std() + 1e-12)
    print(f"  Random baseline: {rand.mean():+.3f} ± {rand.std():.3f}")
    print(f"  z-score: {z:+.2f}  ({'PASS' if z >= 1.96 else 'FAIL'} 95%)")
    print(f"  vs B&H: {r['sharpe'] - bh['sharpe']:+.3f}")
    return {
        "asset": name,
        "bh_sharpe": bh["sharpe"], "bh_total": bh["total_pct"],
        "strat_sharpe": r["sharpe"], "strat_total": r["total_pct"],
        "strat_mdd": r["mdd_pct"],
        "n_long": r["n_long_bars"], "n_short": r["n_short_bars"],
        "rand_mean": float(rand.mean()), "rand_std": float(rand.std()),
        "z_score": float(z), "pass_b": bool(z >= 1.96),
        "delta_bh": r["sharpe"] - bh["sharpe"],
    }


def main():
    print("=" * 70)
    print("E2 — Cross-asset test of C3 Tuned signal on ETH/SOL")
    print("=" * 70)
    btc, onc = load_aligned("1D")
    sig = compute_c3_signal(onc, btc)

    eth = load_eth_ohlcv("1D")
    sol = load_sol_ohlcv("1D")

    rows = []
    rows.append(test_asset("BTC", btc["close"], sig["target_executable"]))
    rows.append(test_asset("ETH", eth["close"], sig["target_executable"]))
    rows.append(test_asset("SOL", sol["close"], sig["target_executable"]))

    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "e2_cross_asset_results.csv", index=False)

    print("\n" + "=" * 70)
    print("CROSS-ASSET SUMMARY")
    print("=" * 70)
    print(df[["asset", "strat_sharpe", "bh_sharpe", "delta_bh", "z_score", "pass_b"]].to_string(index=False))

    rep = OUT_DIR / "E2_REPORT.md"
    lines = ["# E2 — Cross-asset test: C3 Tuned BTC signal applied to ETH/SOL", "",
             "## Hypothesis",
             "BTC on-chain LTH supply dynamics + BTC vol regime should also predict",
             "ETH and SOL prices, since BTC tends to lead crypto cycle.",
             "",
             "## Results",
             "| Asset | Sharpe | B&H Sharpe | Δ vs B&H | z vs random | Gate B |",
             "|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        lines.append(f"| {r['asset']} | {r['strat_sharpe']:+.3f} | {r['bh_sharpe']:+.3f} | "
                     f"{r['delta_bh']:+.3f} | {r['z_score']:+.2f} | "
                     f"{'PASS' if r['pass_b'] else 'FAIL'} |")
    lines += ["", "## Interpretation",
              "If ETH/SOL also pass Gate B with similar z-score, the BTC LTH signal",
              "carries cross-asset alpha. If only BTC passes, the signal is BTC-specific."]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
