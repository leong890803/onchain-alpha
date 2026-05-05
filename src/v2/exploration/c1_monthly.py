"""C1 — Monthly bars exploration.
Re-test Sub 3 + Sub 4 mechanisms on 1M bars."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned
from v2.common.benchmarks import buy_and_hold_metrics

OUT_DIR = ROOT / "results" / "c1_monthly"
OUT_DIR.mkdir(parents=True, exist_ok=True)
INITIAL = 10_000.0


def _z(s, win):
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def fwd_return(close, h):
    return close.shift(-h) / close - 1


def spearman_ic(x, y):
    valid = x.notna() & y.notna()
    if valid.sum() < 20:
        return np.nan
    return x[valid].corr(y[valid], method="spearman")


def backtest_target(target, prices):
    rets = prices.pct_change().fillna(0)
    target = target.astype(float).fillna(0)
    cost = target.diff().abs().fillna(target.abs()) * 0.0006
    sret = target * rets - cost
    eq = INITIAL * (1 + sret).cumprod()
    sr = sret.dropna()
    sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(12) if sr.std() > 0 else 0
    total = (eq.iloc[-1] / INITIAL - 1) * 100
    rm = eq.cummax()
    mdd = ((eq - rm) / rm).min() * 100
    n_long = int((target > 0).sum())
    n_short = int((target < 0).sum())
    return {"sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd),
            "n_long": n_long, "n_short": n_short}


def main():
    print("=" * 70)
    print("C1 — Monthly bars exploration")
    print("=" * 70)
    btc, onc = load_aligned("1ME")
    print(f"  Monthly bars: {len(btc)}  ({btc.index[0].date()} -> {btc.index[-1].date()})")

    # IC for each metric at h=1, 3, 6, 12 months
    print("\n[STEP 1] Monthly IC for raw on-chain metrics")
    metrics_to_test = ["btc_mvrv_z_score", "btc_nupl_account_based",
                       "btc_reserve_risk", "btc_perp_open_interest_usd",
                       "btc_lth_supply", "btc_sopr_adjusted", "btc_ssr"]
    ic_table = {}
    for m in metrics_to_test:
        if m not in onc.columns:
            continue
        s = onc[m]
        row = {}
        for h in [1, 3, 6, 12]:
            ic = spearman_ic(s, fwd_return(btc["close"], h))
            row[f"h{h}m"] = float(ic) if pd.notna(ic) else np.nan
        ic_table[m] = row
        print(f"  {m:35s}  h1m {row.get('h1m', 0):+.3f}  h3m {row.get('h3m', 0):+.3f}  "
              f"h6m {row.get('h6m', 0):+.3f}  h12m {row.get('h12m', 0):+.3f}")

    pd.DataFrame(ic_table).T.to_csv(OUT_DIR / "c1_monthly_ic.csv")

    # Strategy tests at monthly frequency
    print("\n[STEP 2] Strategy variants on monthly bars")
    bh = buy_and_hold_metrics(btc["close"], bars_per_year=12)
    print(f"  Buy-and-hold (monthly): Sharpe {bh['sharpe']:+.3f}  Total {bh['total_pct']:+.1f}%")

    rows = []
    for m in metrics_to_test:
        if m not in onc.columns:
            continue
        s = onc[m]
        # find best horizon
        best_h = max([1, 3, 6, 12], key=lambda h: abs(ic_table[m].get(f"h{h}m", 0) or 0))
        ic_at_best = ic_table[m].get(f"h{best_h}m", 0)
        sign = int(np.sign(ic_at_best)) if pd.notna(ic_at_best) else 0
        if sign == 0:
            continue
        # Strategy: hold for best_h months in direction of -sign × z (for negative IC, high z = short)
        for z_thr in [0.5, 1.0]:
            z_window = 12  # 12-month rolling z
            z = _z(s, z_window)
            target = pd.Series(0.0, index=btc.index)
            if sign > 0:
                target[z > z_thr] = 1
                target[z < -z_thr] = -1
            else:
                target[z > z_thr] = -1
                target[z < -z_thr] = 1
            # Persist for best_h months
            target = target.shift(1).fillna(0)
            r = backtest_target(target, btc["close"])
            tag = f"{m[:25]}_h{best_h}m_z{z_thr}"
            rows.append({"variant": tag, "metric": m, "best_h": best_h, "ic": ic_at_best,
                         "sign": sign, "z_thr": z_thr, **r})

    df = pd.DataFrame(rows).sort_values("sharpe", ascending=False)
    df.to_csv(OUT_DIR / "c1_strategy_results.csv", index=False)
    print("\n  Top 10 monthly strategies:")
    print(df.head(10)[["variant", "sharpe", "total_pct", "mdd_pct",
                       "n_long", "n_short"]].to_string(index=False))

    # Random baseline
    print("\n[STEP 3] Random baseline (random metric, same threshold)")
    rng = np.random.default_rng(42)
    rand_sh = []
    for seed in range(20):
        rng2 = np.random.default_rng(seed)
        rand_metric = pd.Series(rng2.standard_normal(len(btc)).cumsum(), index=btc.index)
        z = _z(rand_metric, 12)
        target = pd.Series(0.0, index=btc.index)
        target[z > 1.0] = rng2.choice([-1, 1])
        target[z < -1.0] = rng2.choice([-1, 1])
        target = target.shift(1).fillna(0)
        r = backtest_target(target, btc["close"])
        rand_sh.append(r["sharpe"])
    rand_arr = np.array(rand_sh)
    print(f"  Random monthly Sharpe: {rand_arr.mean():+.3f} ± {rand_arr.std():.3f}")

    if len(df) > 0:
        best = df.iloc[0]
        z = (best["sharpe"] - rand_arr.mean()) / (rand_arr.std() + 1e-12)
        print(f"  Best variant ({best['variant']}): Sharpe {best['sharpe']:+.3f}  z={z:+.2f}  "
              f"({'PASS' if z >= 1.96 else 'FAIL'})")

    # Save report
    rep = OUT_DIR / "C1_REPORT.md"
    lines = ["# C1 — Monthly bars exploration",
             f"\n## Setup",
             f"- Monthly bars: {len(btc)}",
             f"- Period: {btc.index[0].date()} -> {btc.index[-1].date()}",
             f"\n## Monthly IC table",
             "| Metric | h1m | h3m | h6m | h12m |",
             "|---|---|---|---|---|"]
    for m, row in ic_table.items():
        lines.append(f"| {m} | {row.get('h1m', 0):+.3f} | {row.get('h3m', 0):+.3f} | "
                     f"{row.get('h6m', 0):+.3f} | {row.get('h12m', 0):+.3f} |")
    lines += [f"\n## Top strategies",
              "| Variant | Sharpe | Total% | MDD% |",
              "|---|---|---|---|"]
    for _, r in df.head(10).iterrows():
        lines.append(f"| {r['variant']} | {r['sharpe']:+.3f} | {r['total_pct']:+.1f} | {r['mdd_pct']:+.2f} |")
    lines += [f"\n## Buy-and-hold (monthly): Sharpe {bh['sharpe']:+.3f}",
              f"## Random baseline: {rand_arr.mean():+.3f} ± {rand_arr.std():.3f}"]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
