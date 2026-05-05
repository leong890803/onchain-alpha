"""C3 — Vol window sweep on Sub 4 winner. Default was 30d vol / 180d rank."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned

OUT_DIR = ROOT / "results" / "c3_vol_window"
OUT_DIR.mkdir(parents=True, exist_ok=True)
INITIAL = 10_000.0


def _z(s, win):
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def vol_regime(prices, vol_win, rank_win):
    rets = prices.pct_change()
    vol = rets.rolling(vol_win).std() * np.sqrt(365)
    pct = vol.rolling(rank_win, min_periods=int(rank_win * 0.3)).rank(pct=True)
    regime = pd.Series("MID", index=prices.index)
    regime[pct < 0.33] = "LOW"
    regime[pct > 0.67] = "HIGH"
    return regime


def strategy(onc, btc, vol_win, rank_win, lth_z_thr=1.0, lth_z_win=90):
    """Sub 4 mechanism: vol regime + LTH z."""
    regime = vol_regime(btc["close"], vol_win, rank_win)
    lth_z = _z(onc["btc_lth_supply"], lth_z_win)
    target = pd.Series(0, index=btc.index, dtype=int)
    target[(regime != "HIGH") & (lth_z > lth_z_thr)] = 1
    target[(regime != "HIGH") & (lth_z < -lth_z_thr)] = -1
    target[(regime == "HIGH") & (lth_z > lth_z_thr)] = -1
    target[(regime == "HIGH") & (lth_z < -lth_z_thr)] = 1
    target = target.shift(1).fillna(0).astype(int)
    rets = btc["close"].pct_change().fillna(0)
    cost = pd.Series(target, dtype=float).diff().abs().fillna(target.abs()) * 0.0006
    sret = target * rets - cost
    eq = INITIAL * (1 + sret).cumprod()
    sr = sret.dropna()
    sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(365) if sr.std() > 0 else 0
    total = (eq.iloc[-1] / INITIAL - 1) * 100
    rm = eq.cummax()
    mdd = ((eq - rm) / rm).min() * 100
    return {"sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd),
            "n_long": int((target == 1).sum()), "n_short": int((target == -1).sum())}


def main():
    print("=" * 70)
    print("C3 — Vol window sweep on Sub 4 mechanism")
    print("=" * 70)
    btc, onc = load_aligned("1D")
    rows = []
    for vol_win in [7, 14, 30, 60, 90]:
        for rank_win in [90, 180, 365]:
            for lth_z_thr in [0.5, 1.0, 1.5]:
                for lth_z_win in [60, 90, 180]:
                    r = strategy(onc, btc, vol_win, rank_win, lth_z_thr, lth_z_win)
                    rows.append({
                        "vol_win": vol_win, "rank_win": rank_win,
                        "lth_z_thr": lth_z_thr, "lth_z_win": lth_z_win,
                        **r,
                    })
    df = pd.DataFrame(rows).sort_values("sharpe", ascending=False)
    df.to_csv(OUT_DIR / "c3_grid.csv", index=False)
    print(f"\nTotal grid: {len(df)} variants")
    print("\nTop 10 by Sharpe:")
    print(df.head(10)[["vol_win", "rank_win", "lth_z_thr", "lth_z_win",
                       "sharpe", "total_pct", "mdd_pct"]].to_string(index=False))
    print("\nBottom 5 (sanity check):")
    print(df.tail(5)[["vol_win", "rank_win", "lth_z_thr", "lth_z_win",
                      "sharpe", "total_pct"]].to_string(index=False))

    # Random control on top variant
    print("\n[Random control]")
    best = df.iloc[0]
    rng = np.random.default_rng(42)
    rand_sh = []
    for seed in range(20):
        rng2 = np.random.default_rng(seed)
        rand_metric = pd.Series(rng2.standard_normal(len(btc)).cumsum(), index=btc.index)
        # Same regime, but random metric
        regime = vol_regime(btc["close"], int(best["vol_win"]), int(best["rank_win"]))
        z = _z(rand_metric, int(best["lth_z_win"]))
        target = pd.Series(0, index=btc.index, dtype=int)
        target[z > best["lth_z_thr"]] = rng2.choice([-1, 1])
        target[z < -best["lth_z_thr"]] = rng2.choice([-1, 1])
        target = target.shift(1).fillna(0).astype(int)
        rets = btc["close"].pct_change().fillna(0)
        cost = pd.Series(target, dtype=float).diff().abs().fillna(target.abs()) * 0.0006
        sret = target * rets - cost
        sr = sret.dropna()
        sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(365) if sr.std() > 0 else 0
        rand_sh.append(sh)
    rand_arr = np.array(rand_sh)
    z = (best["sharpe"] - rand_arr.mean()) / (rand_arr.std() + 1e-12)
    print(f"  Best: vol={best['vol_win']}d rank={best['rank_win']}d lth_thr={best['lth_z_thr']} "
          f"lth_win={best['lth_z_win']}d  Sharpe {best['sharpe']:+.3f}")
    print(f"  Random: {rand_arr.mean():+.3f} ± {rand_arr.std():.3f}")
    print(f"  z-score: {z:+.2f}  ({'PASS' if z >= 1.96 else 'FAIL'})")

    # Save report
    rep = OUT_DIR / "C3_REPORT.md"
    lines = ["# C3 — Vol window sweep on Sub 4 mechanism",
             f"\n## Setup",
             f"- Daily bars: {len(btc)}",
             f"- Grid: vol_win × rank_win × lth_z_thr × lth_z_win = {len(df)} variants",
             f"\n## Top 10 by Sharpe",
             "| vol_win | rank_win | lth_z_thr | lth_z_win | Sharpe | Total% | MDD% |",
             "|---|---|---|---|---|---|---|"]
    for _, r in df.head(10).iterrows():
        lines.append(f"| {r['vol_win']} | {r['rank_win']} | {r['lth_z_thr']} | "
                     f"{r['lth_z_win']} | {r['sharpe']:+.3f} | {r['total_pct']:+.1f} | "
                     f"{r['mdd_pct']:+.2f} |")
    lines += [f"\n## Best variant Gate B",
              f"- Best Sharpe: **{best['sharpe']:+.3f}**",
              f"- Random: {rand_arr.mean():+.3f} ± {rand_arr.std():.3f}",
              f"- z = **{z:+.2f}**  {'**PASS**' if z >= 1.96 else '**FAIL**'}"]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
