"""Sub 1 — Weekly / Monthly cycle-extreme timing.

Hypothesis: at extreme regimes (top decile / bottom decile of MVRV / NUPL /
Reserve_Risk), forward 12-52 week returns differ significantly from middle.

Test:
  - Weekly bars (avoids daily-fill leak entirely)
  - For each of 5 candidate metrics, IC at 12w / 26w / 52w forward returns
  - Decile spreads (top vs bottom)
  - Build "extreme regime" signal: only trade when in extreme percentile
  - Compare vs random-extremes (random equal-rate flagging)

Mechanism: position-flag strategy
  - When metric in extreme bottom 10%: long signal (1)
  - When metric in extreme top 10%: short signal (-1)
  - Hold for 12 / 26 / 52 weeks
  - Compare equity vs random-flag-at-same-rate baseline.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned, load_onchain
from v2.common.benchmarks import buy_and_hold_metrics

OUT_DIR = ROOT / "results" / "sub1"
OUT_DIR.mkdir(parents=True, exist_ok=True)

INITIAL = 10_000.0
COMMISSION = 0.0004
SLIPPAGE = 0.0002


def fwd_return(close: pd.Series, weeks: int) -> pd.Series:
    return close.shift(-weeks) / close - 1


def spearman_ic(x: pd.Series, y: pd.Series) -> float:
    valid = x.notna() & y.notna()
    if valid.sum() < 30:
        return np.nan
    return x[valid].corr(y[valid], method="spearman")


def decile_spread(x: pd.Series, y: pd.Series, q=10) -> dict:
    valid = x.notna() & y.notna()
    if valid.sum() < 50:
        return {}
    xv, yv = x[valid], y[valid]
    try:
        bins = pd.qcut(xv, q, labels=False, duplicates="drop")
    except Exception:
        return {}
    df = pd.DataFrame({"b": bins, "y": yv})
    g = df.groupby("b")["y"].mean()
    if len(g) < 5:
        return {}
    return {
        "top_dec_mean": float(g.iloc[-1]),
        "bot_dec_mean": float(g.iloc[0]),
        "spread": float(g.iloc[-1] - g.iloc[0]),
        "mid_mean": float(g.iloc[3:7].mean()),
    }


def diagnose_metric(metric: pd.Series, prices: pd.Series,
                    horizons_w=(12, 26, 52)) -> list:
    rows = []
    for h in horizons_w:
        y = fwd_return(prices, h)
        ic = spearman_ic(metric, y)
        n = (metric.notna() & y.notna()).sum()
        t = ic * np.sqrt(n) if pd.notna(ic) else np.nan
        ds = decile_spread(metric, y)
        rows.append({
            "horizon_w": h, "ic": ic, "n": int(n), "t_stat": t,
            **ds,
        })
    return rows


def regime_strategy_backtest(metric: pd.Series, prices: pd.Series,
                              top_q=0.90, bot_q=0.10,
                              hold_w=26, allow_short=True) -> dict:
    """When metric > top_q percentile: short for hold_w weeks.
    When metric < bot_q percentile: long for hold_w weeks.
    Position-based weekly returns."""
    pct = metric.rolling(52, min_periods=20).rank(pct=True)
    long_sig = (pct < bot_q).astype(int)
    short_sig = (pct > top_q).astype(int) if allow_short else pd.Series(0, index=metric.index)

    # Forward-extend signals for hold_w weeks
    target = pd.Series(0, index=metric.index, dtype=int)
    for i, idx in enumerate(metric.index):
        # Look back hold_w weeks for any signal that hasn't expired
        start = max(0, i - hold_w + 1)
        window_long = long_sig.iloc[start:i + 1].max()
        window_short = short_sig.iloc[start:i + 1].max()
        if window_long > 0:
            target.iloc[i] = 1
        elif window_short > 0:
            target.iloc[i] = -1

    target = target.shift(1).fillna(0).astype(int)
    rets = prices.pct_change().fillna(0)
    strategy_ret = target * rets

    eq = INITIAL * (1 + strategy_ret).cumprod()
    rets_clean = strategy_ret.dropna()
    sh = rets_clean.mean() / (rets_clean.std() + 1e-12) * np.sqrt(52) if rets_clean.std() > 0 else 0
    total = (eq.iloc[-1] / INITIAL - 1) * 100
    rm = eq.cummax()
    mdd = ((eq - rm) / rm).min() * 100
    n_long = int((target == 1).sum())
    n_short = int((target == -1).sum())
    return {"sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd),
            "n_long_w": n_long, "n_short_w": n_short, "equity": eq, "target": target}


def random_regime_baseline(prices: pd.Series, target_long_pct: float,
                            target_short_pct: float, hold_w=26, n_seeds=20):
    """Random regime flags at same rate."""
    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        # Generate random extreme flags
        u = rng.random(len(prices))
        long_flag = (u < target_long_pct).astype(int)
        short_flag = ((u > 1 - target_short_pct) & (~long_flag.astype(bool))).astype(int)
        target = pd.Series(0, index=prices.index, dtype=int)
        for i in range(len(prices)):
            start = max(0, i - hold_w + 1)
            wl = long_flag[start:i + 1].max()
            ws = short_flag[start:i + 1].max()
            if wl > 0:
                target.iloc[i] = 1
            elif ws > 0:
                target.iloc[i] = -1
        target = target.shift(1).fillna(0).astype(int)
        rets = prices.pct_change().fillna(0)
        sr = target * rets
        sr_c = sr.dropna()
        sh = sr_c.mean() / (sr_c.std() + 1e-12) * np.sqrt(52) if sr_c.std() > 0 else 0
        sharpes.append(sh)
    return np.array(sharpes)


def main():
    print("=" * 70)
    print("v2 SUB 1 — Weekly cycle-extreme timing")
    print("=" * 70)

    # Use weekly resampled data
    btc, onc = load_aligned("1W")
    print(f"  Weekly bars: {len(btc)}  ({btc.index[0].date()} -> {btc.index[-1].date()})")

    # Diagnostic: 5 candidate metrics
    print("\n[STEP 1] IC + decile spread diagnostic at 12/26/52w horizon")
    metrics_to_test = [
        ("btc_mvrv_z_score", "raw"),
        ("btc_nupl_account_based", "raw"),
        ("btc_reserve_risk", "raw"),
        ("btc_perp_open_interest_usd", "log"),
        ("btc_lth_supply", "raw"),
        ("btc_sopr_adjusted", "raw"),
    ]
    diag_rows = []
    for name, transform in metrics_to_test:
        if name not in onc.columns:
            continue
        s = onc[name]
        if transform == "log":
            s = np.log(s.where(s > 0))
        rows = diagnose_metric(s, btc["close"])
        for r in rows:
            r["metric"] = name
            diag_rows.append(r)
            spread = r.get("spread", np.nan)
            print(f"  {name:35s}  h={r['horizon_w']:>3}w  IC {r['ic']:+.3f}  "
                  f"t {r['t_stat']:+5.1f}  spread={spread:+.3f}" if not pd.isna(spread)
                  else f"  {name:35s}  h={r['horizon_w']:>3}w  IC {r['ic']:+.3f}  "
                       f"t {r['t_stat']:+5.1f}")
    pd.DataFrame(diag_rows).to_csv(OUT_DIR / "sub1_diagnostic.csv", index=False)

    # Strategy: extreme regime → position
    print("\n[STEP 2] Extreme-regime position strategy (test best metrics)")
    print("  When metric in bottom 10% of trailing 52w: LONG for hold_w weeks")
    print("  When metric in top 10%: SHORT for hold_w weeks (or no-pos if disabled)")
    bh = buy_and_hold_metrics(btc["close"], bars_per_year=52)
    print(f"\n  Buy-and-hold (weekly): Sharpe {bh['sharpe']:+.3f}  "
          f"Total {bh['total_pct']:+.1f}%  MDD {bh['mdd_pct']:+.2f}%")

    rows = []
    for name, transform in metrics_to_test:
        if name not in onc.columns:
            continue
        s = onc[name]
        if transform == "log":
            s = np.log(s.where(s > 0))
        for hold_w in [12, 26, 52]:
            for allow_short in [True, False]:
                r = regime_strategy_backtest(s, btc["close"], hold_w=hold_w, allow_short=allow_short)
                tag = f"{name[:25]}_h{hold_w}{'_LS' if allow_short else '_LO'}"
                rows.append({"variant": tag, "metric": name, "hold_w": hold_w,
                             "allow_short": allow_short, **{k: v for k, v in r.items()
                                                             if k not in ("equity", "target")}})

    df = pd.DataFrame(rows).sort_values("sharpe", ascending=False)
    df.to_csv(OUT_DIR / "sub1_strategy_results.csv", index=False)

    print("\n  Top 10 by Sharpe:")
    print(df.head(10)[["variant", "sharpe", "total_pct", "mdd_pct",
                       "n_long_w", "n_short_w"]].to_string(index=False))

    # Gate B for best variant
    best = df.iloc[0]
    print(f"\n[STEP 3] Gate B random control on BEST variant: {best['variant']}")
    # Estimate random pct = (n_long_w + n_short_w) / total_weeks
    total_weeks = len(btc)
    long_pct = best["n_long_w"] / total_weeks if total_weeks > 0 else 0.05
    short_pct = best["n_short_w"] / total_weeks if total_weeks > 0 else 0.05
    rand_sh = random_regime_baseline(btc["close"], long_pct, short_pct,
                                      hold_w=int(best["hold_w"]))
    z = (best["sharpe"] - rand_sh.mean()) / (rand_sh.std() + 1e-12)
    print(f"  Random control: mean Sharpe {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}")
    print(f"  Best z-score: {z:+.2f}  ({'PASS' if z >= 1.96 else 'ONE-TAIL' if z >= 1.65 else 'FAIL'} 95%)")

    # Save report
    rep = OUT_DIR / "SUB1_REPORT.md"
    sig_count = 0
    lines = ["# Sub 1 — Weekly cycle-extreme timing",
             "",
             f"## Setup",
             f"- Weekly bars: {len(btc)}",
             f"- Period: {btc.index[0].date()} -> {btc.index[-1].date()}",
             f"- Forward horizons tested: 12/26/52 weeks",
             "",
             f"## Buy-and-hold reference",
             f"- Weekly Sharpe **{bh['sharpe']:+.3f}**, Total {bh['total_pct']:+.1f}%, "
             f"MDD {bh['mdd_pct']:+.2f}%",
             "",
             "## Top 10 strategy variants (by Sharpe)",
             "| Variant | Sharpe | Total% | MDD% | N_long_w | N_short_w |",
             "|---|---|---|---|---|---|"]
    for _, r in df.head(10).iterrows():
        lines.append(f"| {r['variant']} | {r['sharpe']:+.3f} | {r['total_pct']:+.1f} | "
                     f"{r['mdd_pct']:+.2f} | {int(r['n_long_w'])} | {int(r['n_short_w'])} |")
    lines += ["",
              f"## Gate B on BEST variant ({best['variant']})",
              f"- Random control: {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}",
              f"- z-score: **{z:+.2f}**",
              f"- {'**PASS**' if z >= 1.96 else '**FAIL**'}"]
    if z >= 1.96:
        sig_count = 1
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")
    print(f"\nVERDICT: Sub 1 {'PASS' if sig_count >= 1 else 'FAIL'} Gate B")


if __name__ == "__main__":
    main()
