"""Sub 5 — Cycle-phase asset rotation across BTC / ETH / SOL.

Hypothesis: BTC on-chain regime predicts which crypto outperforms.

Phase classification (BTC on-chain):
  - BULL_EARLY: NUPL low + RR low (post-bear bottom)
  - BULL_LATE:  NUPL high + RR high (cycle late)
  - BEAR_EARLY: NUPL falling from high
  - BEAR_LATE:  NUPL low after fall
  - CHOP:       middle states

Each phase has a target allocation across [BTC, ETH, SOL].
Test: rotation strategy vs equal-weight + buy-hold-BTC + random-rotation.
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

OUT_DIR = ROOT / "results" / "sub5"
OUT_DIR.mkdir(parents=True, exist_ok=True)

INITIAL = 10_000.0


def _z(s, win):
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def classify_phase(onc, btc):
    """Classify cycle phase using NUPL + RR + 30d momentum."""
    nupl = onc["btc_nupl_account_based"]
    rr = onc["btc_reserve_risk"]
    mom_30d = btc["close"].pct_change(30)

    nupl_pct = nupl.rolling(365, min_periods=180).rank(pct=True)
    rr_pct = rr.rolling(365, min_periods=180).rank(pct=True)

    phase = pd.Series("CHOP", index=btc.index)
    # BULL_EARLY: NUPL bottom 30%, RR bottom 30%, momentum > 0
    phase[(nupl_pct < 0.30) & (rr_pct < 0.30) & (mom_30d > 0)] = "BULL_EARLY"
    # BULL_LATE: NUPL top 30%, RR top 30%
    phase[(nupl_pct > 0.70) & (rr_pct > 0.70)] = "BULL_LATE"
    # BEAR_EARLY: NUPL falling but still above median
    phase[(nupl_pct > 0.50) & (mom_30d < -0.10)] = "BEAR_EARLY"
    # BEAR_LATE: low NUPL after sustained fall
    phase[(nupl_pct < 0.30) & (mom_30d < 0)] = "BEAR_LATE"
    return phase.shift(1).fillna("CHOP")


def backtest_rotation(prices_df, allocations: dict, phases: pd.Series,
                       capital=INITIAL):
    """prices_df: dict of {asset: price_series}. allocations: phase -> [w_btc, w_eth, w_sol]."""
    common_idx = sorted(set.intersection(*[set(p.index) for p in prices_df.values()]))
    common_idx = pd.Index(common_idx).intersection(phases.index)
    px = pd.DataFrame({a: prices_df[a].reindex(common_idx) for a in prices_df}).dropna()
    phases = phases.reindex(px.index, method="ffill").fillna("CHOP")

    rets = px.pct_change().fillna(0)
    weights = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    for ph, w in allocations.items():
        mask = phases == ph
        for i, a in enumerate(px.columns):
            weights.loc[mask, a] = w[i] if i < len(w) else 0
    portfolio_ret = (rets * weights).sum(axis=1)

    # Apply turnover cost
    turnover = weights.diff().abs().sum(axis=1)
    cost = turnover * 0.0006  # 0.06% one-side
    portfolio_ret = portfolio_ret - cost

    eq = capital * (1 + portfolio_ret).cumprod()
    sr = portfolio_ret.dropna()
    sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(365) if sr.std() > 0 else 0
    total = (eq.iloc[-1] / capital - 1) * 100
    rm = eq.cummax()
    mdd = ((eq - rm) / rm).min() * 100
    return {"sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd),
            "final_eq": float(eq.iloc[-1]), "equity": eq, "weights": weights}


def random_rotation_baseline(prices_df, phases, n_seeds=20):
    """Random allocation per phase."""
    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        # Random alloc per phase that sums to 1
        alloc = {}
        for ph in ["BULL_EARLY", "BULL_LATE", "BEAR_EARLY", "BEAR_LATE", "CHOP"]:
            w = rng.random(3)
            alloc[ph] = list(w / w.sum())
        r = backtest_rotation(prices_df, alloc, phases)
        sharpes.append(r["sharpe"])
    return np.array(sharpes)


def main():
    print("=" * 70)
    print("v2 SUB 5 — Cycle-phase asset rotation (BTC / ETH / SOL)")
    print("=" * 70)
    btc, onc = load_aligned("1D")
    eth = load_eth_ohlcv("1D")
    sol = load_sol_ohlcv("1D")

    # Common period
    common = btc.index.intersection(eth.index).intersection(sol.index)
    btc = btc.reindex(common)
    eth = eth.reindex(common)
    sol = sol.reindex(common)
    onc = onc.reindex(common, method="ffill")
    print(f"  Common period: {common[0].date()} -> {common[-1].date()}  ({len(common)} bars)")

    phases = classify_phase(onc, btc)
    print(f"\n  Phase distribution:")
    for ph in ["BULL_EARLY", "BULL_LATE", "BEAR_EARLY", "BEAR_LATE", "CHOP"]:
        n = (phases == ph).sum()
        print(f"    {ph:12s}: {n} bars ({n/len(phases)*100:.1f}%)")

    prices_df = {"BTC": btc["close"], "ETH": eth["close"], "SOL": sol["close"]}

    # Baselines
    print("\n[STEP 1] Baselines")
    bh_btc = buy_and_hold_metrics(btc["close"])
    bh_eth = buy_and_hold_metrics(eth["close"])
    bh_sol = buy_and_hold_metrics(sol["close"])
    print(f"  BTC B&H: Sharpe {bh_btc['sharpe']:+.3f}  Total {bh_btc['total_pct']:+.1f}%")
    print(f"  ETH B&H: Sharpe {bh_eth['sharpe']:+.3f}  Total {bh_eth['total_pct']:+.1f}%")
    print(f"  SOL B&H: Sharpe {bh_sol['sharpe']:+.3f}  Total {bh_sol['total_pct']:+.1f}%")
    eq_alloc = {ph: [1/3, 1/3, 1/3] for ph in ["BULL_EARLY", "BULL_LATE",
                                                "BEAR_EARLY", "BEAR_LATE", "CHOP"]}
    eq_res = backtest_rotation(prices_df, eq_alloc, phases)
    print(f"  Equal-weight: Sharpe {eq_res['sharpe']:+.3f}  Total {eq_res['total_pct']:+.1f}%  "
          f"MDD {eq_res['mdd_pct']:+.2f}%")

    # Different rotation hypotheses
    print("\n[STEP 2] Rotation strategies")
    rotations = {
        "Conservative (cash-equiv via BTC bias in bear, alts in bull)": {
            "BULL_EARLY": [0.40, 0.30, 0.30],
            "BULL_LATE":  [0.50, 0.30, 0.20],
            "BEAR_EARLY": [0.70, 0.20, 0.10],
            "BEAR_LATE":  [0.80, 0.15, 0.05],
            "CHOP":       [0.50, 0.30, 0.20],
        },
        "Alt-season (heavy alts in bull, BTC in bear)": {
            "BULL_EARLY": [0.30, 0.40, 0.30],
            "BULL_LATE":  [0.20, 0.40, 0.40],
            "BEAR_EARLY": [0.80, 0.15, 0.05],
            "BEAR_LATE":  [0.90, 0.10, 0.00],
            "CHOP":       [0.50, 0.30, 0.20],
        },
        "Defensive (BTC + cash; cash modeled as no-position)": {
            "BULL_EARLY": [0.60, 0.20, 0.20],
            "BULL_LATE":  [0.40, 0.30, 0.30],
            "BEAR_EARLY": [0.30, 0.00, 0.00],  # 70% cash
            "BEAR_LATE":  [0.40, 0.10, 0.00],
            "CHOP":       [0.50, 0.20, 0.10],
        },
        "Aggressive growth (high alts in early bull)": {
            "BULL_EARLY": [0.20, 0.40, 0.40],
            "BULL_LATE":  [0.50, 0.30, 0.20],
            "BEAR_EARLY": [0.70, 0.20, 0.10],
            "BEAR_LATE":  [0.30, 0.20, 0.20],
            "CHOP":       [0.40, 0.30, 0.20],
        },
    }

    rows = []
    for name, alloc in rotations.items():
        r = backtest_rotation(prices_df, alloc, phases)
        rows.append({"variant": name, **{k: v for k, v in r.items()
                                         if k not in ("equity", "weights")}})
        print(f"  {name[:50]:<50}  Sharpe {r['sharpe']:+.3f}  Total {r['total_pct']:+.1f}%  "
              f"MDD {r['mdd_pct']:+.2f}%")

    df = pd.DataFrame(rows).sort_values("sharpe", ascending=False)
    df.to_csv(OUT_DIR / "sub5_rotation_results.csv", index=False)

    # Gate B
    print("\n[STEP 3] Gate B random rotation baseline")
    rand_sh = random_rotation_baseline(prices_df, phases, n_seeds=20)
    best = df.iloc[0]
    z = (best["sharpe"] - rand_sh.mean()) / (rand_sh.std() + 1e-12)
    print(f"  Random rotation Sharpe: {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}")
    print(f"  Best ({best['variant'][:40]}) Sharpe {best['sharpe']:+.3f}  z={z:+.2f}  "
          f"({'PASS' if z >= 1.96 else 'FAIL'} 95%)")

    # Save report
    rep = OUT_DIR / "SUB5_REPORT.md"
    lines = ["# Sub 5 — Cycle-phase asset rotation",
             "",
             f"## Setup",
             f"- Common period: {common[0].date()} -> {common[-1].date()}  ({len(common)} bars)",
             f"- Universe: BTC, ETH, SOL",
             f"\n## Phase distribution",
             "| Phase | Bars | Pct |",
             "|---|---|---|"]
    for ph in ["BULL_EARLY", "BULL_LATE", "BEAR_EARLY", "BEAR_LATE", "CHOP"]:
        n = (phases == ph).sum()
        lines.append(f"| {ph} | {n} | {n/len(phases)*100:.1f}% |")
    lines += [f"\n## Baselines",
              f"- BTC B&H: Sharpe {bh_btc['sharpe']:+.3f}",
              f"- ETH B&H: Sharpe {bh_eth['sharpe']:+.3f}",
              f"- SOL B&H: Sharpe {bh_sol['sharpe']:+.3f}",
              f"- Equal-weight: Sharpe {eq_res['sharpe']:+.3f}",
              f"\n## Rotation strategies",
              "| Variant | Sharpe | Total% | MDD% |",
              "|---|---|---|---|"]
    for _, r in df.iterrows():
        lines.append(f"| {r['variant'][:50]} | {r['sharpe']:+.3f} | {r['total_pct']:+.1f} | "
                     f"{r['mdd_pct']:+.2f} |")
    lines += [f"\n## Gate B on BEST",
              f"- Random rotation: {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}",
              f"- z-score: **{z:+.2f}**",
              f"- {'**PASS**' if z >= 1.96 else '**FAIL**'}"]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
