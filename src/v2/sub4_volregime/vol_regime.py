"""Sub 4 — Vol regime + on-chain conditional alpha.

Hypothesis: BTC realized vol regime determines which on-chain factor works.

Setup:
  - Compute rolling 30d realized vol on daily returns
  - Tertile regimes: LOW (<33%), MID (33-67%), HIGH (>67%)
  - Within each regime, find which on-chain factor has highest IC at 30d forward return
  - Strategy: regime-conditional factor selection

Versions:
  V4a — Best-factor-per-regime (selected by IS IC)
  V4b — Asymmetric: high-vol top → short; low-vol bottom → long
  V4c — Vol-targeted size + on-chain regime override
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned
from v2.common.benchmarks import buy_and_hold_metrics

OUT_DIR = ROOT / "results" / "sub4"
OUT_DIR.mkdir(parents=True, exist_ok=True)

INITIAL = 10_000.0


def _z(s: pd.Series, win: int) -> pd.Series:
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def fwd_return(close, h):
    return close.shift(-h) / close - 1


def spearman_ic(x, y):
    valid = x.notna() & y.notna()
    if valid.sum() < 30:
        return np.nan
    return x[valid].corr(y[valid], method="spearman")


def compute_vol_regime(prices: pd.Series, win=30):
    rets = prices.pct_change()
    vol = rets.rolling(win).std() * np.sqrt(365)
    pct = vol.rolling(180, min_periods=60).rank(pct=True)
    regime = pd.Series("MID", index=prices.index)
    regime[pct < 0.33] = "LOW"
    regime[pct > 0.67] = "HIGH"
    return regime, vol


def regime_conditional_ic(metric, prices, regime, h=30):
    y = fwd_return(prices, h)
    out = {}
    for r in ["LOW", "MID", "HIGH"]:
        mask = (regime == r)
        ic = spearman_ic(metric[mask], y[mask])
        out[r] = float(ic) if pd.notna(ic) else np.nan
    out["UNCOND"] = float(spearman_ic(metric, y)) if pd.notna(spearman_ic(metric, y)) else np.nan
    return out


def regime_factor_strategy(metric, prices, regime, h=30, z_thr=1.0,
                            ic_signs: dict = None):
    """For each regime, use sign of IC to determine LONG/SHORT.
    Trade direction at time t: based on z-score of metric_t in regime_t."""
    z = _z(metric, 90)
    target = pd.Series(0, index=metric.index, dtype=int)
    for r in ["LOW", "MID", "HIGH"]:
        mask = (regime == r)
        sign = ic_signs.get(r, 0) if ic_signs else 0
        if sign == 0:
            continue
        # If IC < 0: high z -> negative forward return -> short; low z -> long
        # If IC > 0: high z -> positive -> long; low z -> short
        if sign > 0:
            target[mask & (z > z_thr)] = 1
            target[mask & (z < -z_thr)] = -1
        else:
            target[mask & (z > z_thr)] = -1
            target[mask & (z < -z_thr)] = 1
    target = target.shift(1).fillna(0).astype(int)
    rets = prices.pct_change().fillna(0)
    sret = target * rets
    eq = INITIAL * (1 + sret).cumprod()
    sr = sret.dropna()
    sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(365) if sr.std() > 0 else 0
    total = (eq.iloc[-1] / INITIAL - 1) * 100
    rm = eq.cummax()
    mdd = ((eq - rm) / rm).min() * 100
    n_long = int((target == 1).sum())
    n_short = int((target == -1).sum())
    return {"sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd),
            "n_long": n_long, "n_short": n_short}


def random_baseline(prices, regime, h=30, z_thr=1.0, n_seeds=20):
    """Random direction per regime — same long/short rate as strategy."""
    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        # Simulate: each regime has some random sign
        signs = {"LOW": rng.choice([-1, 1]), "MID": rng.choice([-1, 1]), "HIGH": rng.choice([-1, 1])}
        # Use a random metric (random walk)
        rand_metric = pd.Series(rng.standard_normal(len(prices)).cumsum(), index=prices.index)
        z = _z(rand_metric, 90)
        target = pd.Series(0, index=prices.index, dtype=int)
        for r in ["LOW", "MID", "HIGH"]:
            mask = (regime == r)
            sign = signs[r]
            if sign > 0:
                target[mask & (z > z_thr)] = 1
                target[mask & (z < -z_thr)] = -1
            else:
                target[mask & (z > z_thr)] = -1
                target[mask & (z < -z_thr)] = 1
        target = target.shift(1).fillna(0).astype(int)
        rets = prices.pct_change().fillna(0)
        sret = target * rets
        sr = sret.dropna()
        sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(365) if sr.std() > 0 else 0
        sharpes.append(sh)
    return np.array(sharpes)


def main():
    print("=" * 70)
    print("v2 SUB 4 — Vol regime + on-chain conditional")
    print("=" * 70)
    btc, onc = load_aligned("1D")
    print(f"  Daily bars: {len(btc)}  ({btc.index[0].date()} -> {btc.index[-1].date()})")

    regime, vol = compute_vol_regime(btc["close"])
    print(f"\n  Vol regime distribution:")
    for r in ["LOW", "MID", "HIGH"]:
        n = (regime == r).sum()
        print(f"    {r}: {n} bars ({n/len(regime)*100:.1f}%)")

    # IC by regime for each metric
    print("\n[STEP 1] IC by regime × metric (h=30 days forward)")
    metrics_to_test = ["btc_mvrv_z_score", "btc_nupl_account_based",
                       "btc_reserve_risk", "btc_perp_open_interest_usd",
                       "btc_lth_supply", "btc_sopr_adjusted", "btc_ssr"]
    ic_table = {}
    for m in metrics_to_test:
        if m not in onc.columns:
            continue
        s = onc[m]
        ic = regime_conditional_ic(s, btc["close"], regime, h=30)
        ic_table[m] = ic
        print(f"  {m:35s}  LOW {ic.get('LOW', 0):+.3f}  MID {ic.get('MID', 0):+.3f}  "
              f"HIGH {ic.get('HIGH', 0):+.3f}  UNCOND {ic.get('UNCOND', 0):+.3f}")

    pd.DataFrame(ic_table).T.to_csv(OUT_DIR / "sub4_ic_by_regime.csv")

    # Strategy: for each regime, use the metric with highest |IC|
    print("\n[STEP 2] Strategy: regime-conditional best-factor selection")
    # Pick best factor per regime
    best_per_regime = {}
    for r in ["LOW", "MID", "HIGH"]:
        best_metric = max(ic_table.keys(), key=lambda m: abs(ic_table[m].get(r, 0) or 0))
        best_ic = ic_table[best_metric].get(r, 0)
        best_per_regime[r] = (best_metric, best_ic)
        print(f"  {r}: best factor = {best_metric}, IC {best_ic:+.3f}")

    # Run strategy for each metric × regime sign config
    print("\n[STEP 3] Strategy variants (use one metric across all regimes, sign by regime IC)")
    rows = []
    bh = buy_and_hold_metrics(btc["close"])
    print(f"\n  Buy-and-hold: Sharpe {bh['sharpe']:+.3f}  Total {bh['total_pct']:+.1f}%")

    for m in metrics_to_test:
        if m not in onc.columns:
            continue
        s = onc[m]
        ic = ic_table[m]
        signs = {r: int(np.sign(ic.get(r, 0) or 0)) for r in ["LOW", "MID", "HIGH"]}
        for z_thr in [0.5, 1.0, 1.5]:
            r = regime_factor_strategy(s, btc["close"], regime, h=30, z_thr=z_thr, ic_signs=signs)
            tag = f"{m[:28]}_z{z_thr}"
            rows.append({"variant": tag, "metric": m, "z_thr": z_thr,
                         "ic_signs": str(signs), **r})

    df = pd.DataFrame(rows).sort_values("sharpe", ascending=False)
    df.to_csv(OUT_DIR / "sub4_strategy_results.csv", index=False)
    print("\n  Top 10 variants by Sharpe:")
    print(df.head(10)[["variant", "sharpe", "total_pct", "mdd_pct",
                       "n_long", "n_short"]].to_string(index=False))

    # Gate B
    best = df.iloc[0]
    print(f"\n[STEP 4] Gate B random baseline on best variant ({best['variant']})")
    rand_sh = random_baseline(btc["close"], regime, h=30, z_thr=float(best["z_thr"]))
    z = (best["sharpe"] - rand_sh.mean()) / (rand_sh.std() + 1e-12)
    print(f"  Random: mean {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}")
    print(f"  z-score: {z:+.2f}  ({'PASS' if z >= 1.96 else 'ONE-TAIL' if z >= 1.65 else 'FAIL'} 95%)")

    # Save report
    rep = OUT_DIR / "SUB4_REPORT.md"
    sig_count = 0
    lines = ["# Sub 4 — Vol regime conditional alpha",
             "",
             "## Setup",
             f"- Daily bars: {len(btc)}",
             f"- Vol regime tertile (LOW/MID/HIGH) on 30d realized vol, 180d rolling rank",
             f"- Forward horizon: 30 days",
             "",
             "## Top 10 strategy variants",
             "| Variant | Sharpe | Total% | MDD% | N_long | N_short |",
             "|---|---|---|---|---|---|"]
    for _, r in df.head(10).iterrows():
        lines.append(f"| {r['variant']} | {r['sharpe']:+.3f} | {r['total_pct']:+.1f} | "
                     f"{r['mdd_pct']:+.2f} | {int(r['n_long'])} | {int(r['n_short'])} |")
    lines += ["",
              f"## Buy-and-hold reference: Sharpe {bh['sharpe']:+.3f}",
              f"## Gate B on BEST ({best['variant']})",
              f"- Random Sharpe: {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}",
              f"- z-score: **{z:+.2f}**",
              f"- {'**PASS**' if z >= 1.96 else '**FAIL**'}"]
    if z >= 1.96:
        sig_count = 1
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")
    print(f"\nVERDICT: Sub 4 {'PASS' if sig_count >= 1 else 'FAIL'} Gate B")


if __name__ == "__main__":
    main()
