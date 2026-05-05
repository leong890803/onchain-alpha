"""C2 — Alternative regime taxonomies for conditional alpha.

Sub 4 used realized vol regime. Test:
  - OI velocity regime (OI rising fast vs falling fast)
  - Drawdown regime (currently in deep DD vs near ATH)
  - Trend regime (above/below 200d MA + slope)
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned

OUT_DIR = ROOT / "results" / "c2_alt_regime"
OUT_DIR.mkdir(parents=True, exist_ok=True)
INITIAL = 10_000.0


def _z(s, win):
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def fwd_return(close, h):
    return close.shift(-h) / close - 1


def spearman_ic(x, y):
    valid = x.notna() & y.notna()
    if valid.sum() < 50:
        return np.nan
    return x[valid].corr(y[valid], method="spearman")


def regime_oi_velocity(onc, btc):
    """OI velocity regime: 30d change in OI z-scored."""
    oi = onc["btc_perp_open_interest_usd"]
    oi_vel_z = _z(oi.diff(30), 180)
    regime = pd.Series("MID", index=btc.index)
    regime[oi_vel_z < -1.0] = "OI_FALLING"
    regime[oi_vel_z > +1.0] = "OI_RISING"
    return regime


def regime_drawdown(btc):
    """Drawdown regime: how far below ATH."""
    px = btc["close"]
    ath = px.cummax()
    dd = (px - ath) / ath
    regime = pd.Series("MID", index=btc.index)
    regime[dd < -0.40] = "DEEP_DD"     # > 40% drawdown
    regime[dd > -0.10] = "NEAR_ATH"    # within 10% of ATH
    return regime


def regime_trend(btc):
    """Trend regime: vs 200d MA + slope."""
    px = btc["close"]
    ma200 = px.rolling(200).mean()
    slope_30 = ma200.pct_change(30)
    regime = pd.Series("MID", index=btc.index)
    regime[(px > ma200) & (slope_30 > 0)] = "BULL"
    regime[(px < ma200) & (slope_30 < 0)] = "BEAR"
    return regime


def conditional_ic_by_regime(metric, prices, regime, h=30):
    y = fwd_return(prices, h)
    out = {}
    for r in regime.unique():
        if pd.isna(r):
            continue
        mask = regime == r
        ic = spearman_ic(metric[mask], y[mask])
        out[r] = float(ic) if pd.notna(ic) else np.nan
    return out


def regime_strategy(metric, prices, regime, regime_signs, z_thr=1.0, z_win=90):
    """For each regime, sign of IC determines direction."""
    z = _z(metric, z_win)
    target = pd.Series(0, index=metric.index, dtype=int)
    for r, sign in regime_signs.items():
        mask = regime == r
        if sign > 0:
            target[mask & (z > z_thr)] = 1
            target[mask & (z < -z_thr)] = -1
        elif sign < 0:
            target[mask & (z > z_thr)] = -1
            target[mask & (z < -z_thr)] = 1
    target = target.shift(1).fillna(0).astype(int)
    rets = prices.pct_change().fillna(0)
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


def random_baseline(prices, regime, z_thr=1.0, n_seeds=20):
    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        signs = {r: rng.choice([-1, 1]) for r in regime.unique() if pd.notna(r)}
        rand_metric = pd.Series(rng.standard_normal(len(prices)).cumsum(), index=prices.index)
        z = _z(rand_metric, 90)
        target = pd.Series(0, index=prices.index, dtype=int)
        for r, sign in signs.items():
            mask = regime == r
            if sign > 0:
                target[mask & (z > z_thr)] = 1
                target[mask & (z < -z_thr)] = -1
            else:
                target[mask & (z > z_thr)] = -1
                target[mask & (z < -z_thr)] = 1
        target = target.shift(1).fillna(0).astype(int)
        rets = prices.pct_change().fillna(0)
        cost = pd.Series(target, dtype=float).diff().abs().fillna(target.abs()) * 0.0006
        sret = target * rets - cost
        sr = sret.dropna()
        sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(365) if sr.std() > 0 else 0
        sharpes.append(sh)
    return np.array(sharpes)


def main():
    print("=" * 70)
    print("C2 — Alternative regime taxonomies")
    print("=" * 70)
    btc, onc = load_aligned("1D")

    regimes = {
        "OI_velocity": regime_oi_velocity(onc, btc),
        "Drawdown": regime_drawdown(btc),
        "Trend": regime_trend(btc),
    }

    metrics_to_test = ["btc_lth_supply", "btc_perp_open_interest_usd",
                       "btc_mvrv_z_score", "btc_nupl_account_based",
                       "btc_reserve_risk", "btc_sopr_adjusted", "btc_ssr"]

    rows = []
    for reg_name, regime in regimes.items():
        print(f"\n[{reg_name} regime]")
        # Distribution
        for r in regime.unique():
            if pd.isna(r):
                continue
            n = (regime == r).sum()
            print(f"  {r}: {n} bars ({n/len(regime)*100:.1f}%)")

        # IC by regime per metric
        print(f"  IC by regime (h=30 days):")
        ic_per_metric = {}
        for m in metrics_to_test:
            if m not in onc.columns:
                continue
            ic = conditional_ic_by_regime(onc[m], btc["close"], regime)
            ic_per_metric[m] = ic
            ic_str = "  ".join([f"{k}={v:+.3f}" for k, v in ic.items()])
            print(f"    {m:30s}  {ic_str}")

        # Strategy: best metric → use IC sign per regime
        for m in metrics_to_test:
            if m not in onc.columns:
                continue
            ic_sub = ic_per_metric[m]
            signs = {r: int(np.sign(v)) for r, v in ic_sub.items() if pd.notna(v) and abs(v) > 0.05}
            if not signs:
                continue
            for z_thr in [0.5, 1.0]:
                r = regime_strategy(onc[m], btc["close"], regime, signs, z_thr=z_thr)
                tag = f"{reg_name}_{m[:25]}_z{z_thr}"
                rows.append({"variant": tag, "regime_type": reg_name, "metric": m,
                             "z_thr": z_thr, **r})

    df = pd.DataFrame(rows).sort_values("sharpe", ascending=False)
    df.to_csv(OUT_DIR / "c2_strategy_results.csv", index=False)
    print("\n[Top 10 across all regime types]")
    print(df.head(10)[["variant", "sharpe", "total_pct", "mdd_pct",
                       "n_long", "n_short"]].to_string(index=False))

    # Gate B random for best of each regime type
    print("\n[Gate B random control for best of each regime type]")
    for reg_name in regimes:
        sub = df[df["regime_type"] == reg_name]
        if sub.empty:
            continue
        best = sub.iloc[0]
        rand_sh = random_baseline(btc["close"], regimes[reg_name], z_thr=float(best["z_thr"]))
        z = (best["sharpe"] - rand_sh.mean()) / (rand_sh.std() + 1e-12)
        verdict = "PASS" if z >= 1.96 else "FAIL"
        print(f"  {reg_name:15s}  best={best['variant']:<50s}  Sharpe {best['sharpe']:+.3f}  "
              f"z={z:+.2f}  [{verdict}]")

    # Save report
    rep = OUT_DIR / "C2_REPORT.md"
    lines = ["# C2 — Alternative regime taxonomies",
             "",
             "## Setup",
             f"- Daily bars: {len(btc)}",
             f"- Tested regime types: OI_velocity, Drawdown, Trend",
             f"- Forward horizon: 30 days",
             "",
             "## Top 10 strategies across all regimes",
             "| Variant | Sharpe | Total% | MDD% |",
             "|---|---|---|---|"]
    for _, r in df.head(10).iterrows():
        lines.append(f"| {r['variant']} | {r['sharpe']:+.3f} | {r['total_pct']:+.1f} | {r['mdd_pct']:+.2f} |")
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
