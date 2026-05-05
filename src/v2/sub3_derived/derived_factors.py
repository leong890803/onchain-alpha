"""Sub 3 — Cross-metric derived factors.

Hypothesis: 1st-order metrics (raw NUPL/MVRV) are weak alone, but
disagreements / term-structures / stress composites between metrics
capture 2nd-order info.

Tests on DAILY bars (avoids most leakage; +24h shift on daily-filled metrics).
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

OUT_DIR = ROOT / "results" / "sub3"
OUT_DIR.mkdir(parents=True, exist_ok=True)

INITIAL = 10_000.0


def _z(s: pd.Series, win: int) -> pd.Series:
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def _pctl(s, win):
    return s.rolling(win, min_periods=int(win * 0.3)).rank(pct=True)


def fwd_return(close, h):
    return close.shift(-h) / close - 1


def spearman_ic(x, y):
    valid = x.notna() & y.notna()
    if valid.sum() < 50:
        return np.nan
    return x[valid].corr(y[valid], method="spearman")


def build_derived_factor_lib(onc, btc):
    """~30 derived factors, each focused on cross-metric / term-structure / stress."""
    F = {}

    # 1. Term-structure spreads (short-vs-long horizon disagreement)
    for col in ["btc_mvrv_z_score", "btc_nupl_account_based", "btc_reserve_risk",
                "btc_perp_open_interest_usd"]:
        if col not in onc.columns:
            continue
        s = onc[col]
        F[f"{col}__zspread_30d_180d"] = _z(s, 30) - _z(s, 180)
        F[f"{col}__zspread_30d_365d"] = _z(s, 30) - _z(s, 365)
        F[f"{col}__pspread_30d_180d"] = _pctl(s, 30) - _pctl(s, 180)

    # 2. Disagreement factors (different metrics measuring same thing)
    if "btc_sopr_adjusted" in onc and "btc_nupl_account_based" in onc:
        F["sopr_minus_nupl_z180"] = _z(onc["btc_sopr_adjusted"], 180) - _z(onc["btc_nupl_account_based"], 180)
        F["sopr_minus_nupl_z365"] = _z(onc["btc_sopr_adjusted"], 365) - _z(onc["btc_nupl_account_based"], 365)
    if "btc_mvrv_z_score" in onc and "btc_nupl_account_based" in onc:
        F["mvrv_minus_nupl_z180"] = _z(onc["btc_mvrv_z_score"], 180) - _z(onc["btc_nupl_account_based"], 180)

    # 3. Stress composites (multiplicative)
    if "btc_perp_open_interest_usd" in onc and "btc_nupl_account_based" in onc:
        F["oi_x_nupl_stress_z180"] = _z(onc["btc_perp_open_interest_usd"], 180) * _z(onc["btc_nupl_account_based"], 180)
    if "btc_reserve_risk" in onc and "btc_lth_supply" in onc:
        F["rr_x_lth_change"] = _z(onc["btc_reserve_risk"], 180) * onc["btc_lth_supply"].diff(7)
    if "btc_perp_open_interest_usd" in onc and "btc_mvrv_z_score" in onc:
        F["oi_x_mvrv_z_stress"] = _z(onc["btc_perp_open_interest_usd"], 180) * _z(onc["btc_mvrv_z_score"], 180)

    # 4. Capital flow ratios
    if "btc_exchange_netflow" in onc and "btc_perp_open_interest_usd" in onc:
        F["netflow_to_oi_z90"] = _z(onc["btc_exchange_netflow"].rolling(7).sum(), 90)
    if "btc_ssr" in onc and "btc_realized_cap_usd" in onc:
        F["ssr_to_realized_z180"] = _z(onc["btc_ssr"] / (onc["btc_realized_cap_usd"] + 1e-9), 180)

    # 5. Holder dynamics (LTH supply velocity vs CDD)
    if "btc_lth_supply" in onc:
        F["lth_supply_velocity_z90"] = _z(onc["btc_lth_supply"].diff(7), 90)
        F["lth_supply_velocity_z180"] = _z(onc["btc_lth_supply"].diff(7), 180)
    if "btc_cdd" in onc:
        F["cdd_z90"] = _z(onc["btc_cdd"], 90)
        F["cdd_z365"] = _z(onc["btc_cdd"], 365)
    if "btc_lth_supply" in onc and "btc_cdd" in onc:
        F["lth_dist_speed"] = onc["btc_lth_supply"].diff(7) * _z(onc["btc_cdd"], 90)

    # 6. Cycle position (RR × cycle age proxy via 4-yr cycle index)
    cycle_day = (btc.index - pd.Timestamp("2020-05-11")).days % (365 * 4)  # halving-anchored
    cycle_age = pd.Series(cycle_day / (365 * 4), index=btc.index)
    if "btc_reserve_risk" in onc:
        F["rr_x_cycle_age"] = _z(onc["btc_reserve_risk"], 180) * cycle_age

    # 7. Velocity of derived ratios
    if "btc_perp_open_interest_usd" in onc and "btc_realized_cap_usd" in onc:
        oi_to_rc = onc["btc_perp_open_interest_usd"] / (onc["btc_realized_cap_usd"] + 1e-9)
        F["oi_rc_ratio_z90"] = _z(oi_to_rc, 90)
        F["oi_rc_ratio_velocity"] = _z(oi_to_rc.diff(7), 90)

    # 8. Stablecoin cycle — SSR percentile + change
    if "btc_ssr" in onc:
        F["ssr_pctl_365"] = _pctl(onc["btc_ssr"], 365)
        F["ssr_change_30d_z180"] = _z(onc["btc_ssr"].pct_change(30), 180)

    return pd.DataFrame(F, index=onc.index)


def diagnose_factors(F, prices):
    """IC + ICIR + decile spread per factor at h=30d."""
    rows = []
    h = 30
    y = fwd_return(prices, h)
    for fac in F.columns:
        x = F[fac]
        ic = spearman_ic(x, y)
        n = (x.notna() & y.notna()).sum()
        t = ic * np.sqrt(n) if pd.notna(ic) else np.nan

        # Decile spread
        ds = np.nan
        valid = x.notna() & y.notna()
        if valid.sum() > 200:
            try:
                bins = pd.qcut(x[valid], 10, labels=False, duplicates="drop")
                if len(np.unique(bins)) >= 5:
                    g = pd.DataFrame({"b": bins, "y": y[valid]}).groupby("b")["y"].mean()
                    ds = float(g.iloc[-1] - g.iloc[0])
            except Exception:
                pass
        rows.append({"factor": fac, "ic": ic, "n": int(n), "t_stat": t,
                     "decile_spread": ds})
    return pd.DataFrame(rows).sort_values("ic", key=lambda x: x.abs(), ascending=False)


def factor_strategy(factor, prices, sign, z_thr=1.0):
    """Long/short on z-score thresholds; sign by IC direction."""
    z = _z(factor, 90)
    target = pd.Series(0, index=factor.index, dtype=int)
    if sign > 0:
        target[z > z_thr] = 1
        target[z < -z_thr] = -1
    else:
        target[z > z_thr] = -1
        target[z < -z_thr] = 1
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


def random_baseline_factor_strat(prices, z_thr, n_seeds=20):
    """Random factor (random walk z-score) to z-thresholded long/short."""
    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        rand_metric = pd.Series(rng.standard_normal(len(prices)).cumsum(), index=prices.index)
        z = _z(rand_metric, 90)
        sign = rng.choice([-1, 1])
        target = pd.Series(0, index=prices.index, dtype=int)
        if sign > 0:
            target[z > z_thr] = 1
            target[z < -z_thr] = -1
        else:
            target[z > z_thr] = -1
            target[z < -z_thr] = 1
        target = target.shift(1).fillna(0).astype(int)
        rets = prices.pct_change().fillna(0)
        sret = target * rets
        sr = sret.dropna()
        sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(365) if sr.std() > 0 else 0
        sharpes.append(sh)
    return np.array(sharpes)


def main():
    print("=" * 70)
    print("v2 SUB 3 — Cross-metric derived factors")
    print("=" * 70)
    btc, onc = load_aligned("1D")
    print(f"  Daily bars: {len(btc)}")
    F = build_derived_factor_lib(onc, btc)
    print(f"  Built {F.shape[1]} derived factors")

    diag = diagnose_factors(F, btc["close"])
    diag.to_csv(OUT_DIR / "sub3_diagnostic.csv", index=False)

    print(f"\n[STEP 1] Top 10 derived factors by |IC| at h=30d")
    print(diag.head(10)[["factor", "ic", "t_stat", "decile_spread"]].to_string(index=False))

    # Backtest top 10
    print(f"\n[STEP 2] Strategy backtest on top 10 factors")
    bh = buy_and_hold_metrics(btc["close"])
    print(f"  Buy-and-hold: Sharpe {bh['sharpe']:+.3f}")
    print()
    rows = []
    for _, r in diag.head(10).iterrows():
        fac = r["factor"]
        sign = int(np.sign(r["ic"])) if pd.notna(r["ic"]) else 0
        if sign == 0:
            continue
        for z_thr in [0.5, 1.0, 1.5]:
            res = factor_strategy(F[fac], btc["close"], sign, z_thr=z_thr)
            tag = f"{fac[:30]}_z{z_thr}"
            rows.append({"variant": tag, "factor": fac, "sign": sign, "z_thr": z_thr,
                         "ic": r["ic"], **res})

    df = pd.DataFrame(rows).sort_values("sharpe", ascending=False)
    df.to_csv(OUT_DIR / "sub3_strategy_results.csv", index=False)
    print(df.head(10)[["variant", "sharpe", "total_pct", "mdd_pct",
                       "n_long", "n_short"]].to_string(index=False))

    # Gate B
    best = df.iloc[0]
    print(f"\n[STEP 3] Gate B random baseline on best ({best['variant']})")
    rand_sh = random_baseline_factor_strat(btc["close"], z_thr=float(best["z_thr"]))
    z = (best["sharpe"] - rand_sh.mean()) / (rand_sh.std() + 1e-12)
    print(f"  Random: mean {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}")
    print(f"  z-score: {z:+.2f}  ({'PASS' if z >= 1.96 else 'FAIL'} 95%)")

    # Top 3 z-scores for completeness
    print(f"\n[STEP 4] Gate B z-scores for top 5 variants")
    for _, r in df.head(5).iterrows():
        rand_sh = random_baseline_factor_strat(btc["close"], z_thr=float(r["z_thr"]),
                                                n_seeds=20)
        z2 = (r["sharpe"] - rand_sh.mean()) / (rand_sh.std() + 1e-12)
        print(f"  {r['variant']:<40}  Sharpe {r['sharpe']:+.3f}  z={z2:+.2f}")

    # Save report
    rep = OUT_DIR / "SUB3_REPORT.md"
    sig_count = sum(1 for _ in df.head(5).itertuples() if _.sharpe > 1.0)
    lines = ["# Sub 3 — Cross-metric derived factors",
             f"\n## Setup",
             f"- {F.shape[1]} derived factors (term-structure / disagreement / stress composite / "
             f"capital flow / holder velocity / cycle / stablecoin)",
             f"- Daily bars: {len(btc)}",
             f"\n## Top 10 derived factors by |IC|",
             "| Factor | IC | t-stat | Decile spread |",
             "|---|---|---|---|"]
    for _, r in diag.head(10).iterrows():
        ds = r['decile_spread']
        lines.append(f"| {r['factor']} | {r['ic']:+.3f} | {r['t_stat']:+.2f} | "
                     f"{ds:+.4f}" if pd.notna(ds) else f"| {r['factor']} | {r['ic']:+.3f} | "
                     f"{r['t_stat']:+.2f} | n/a")
    lines += [f"",
              f"## Top 10 strategy variants",
              "| Variant | Sharpe | Total% | MDD% | N_long | N_short |",
              "|---|---|---|---|---|---|"]
    for _, r in df.head(10).iterrows():
        lines.append(f"| {r['variant']} | {r['sharpe']:+.3f} | {r['total_pct']:+.1f} | "
                     f"{r['mdd_pct']:+.2f} | {int(r['n_long'])} | {int(r['n_short'])} |")
    lines += [f"\n## Gate B on BEST ({best['variant']})",
              f"- Random Sharpe: {rand_sh.mean():+.3f} ± {rand_sh.std():.3f}",
              f"- z-score: **{z:+.2f}**",
              f"- {'**PASS**' if z >= 1.96 else '**FAIL**'}"]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
