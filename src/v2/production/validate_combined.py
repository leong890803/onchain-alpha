"""A2 — Full validation on V3+V4 AVERAGE combined strategy.

Gates:
  Gate A — Look-ahead audit (data resolution, leak direction, factor shift sweep)
  Gate B — Random control z >= 1.96 vs random direction at same activity rate
  IS/OOS 70/30 split
  Walk-forward 5-fold
  Bootstrap CI 1000 × 30d block
  Monte Carlo 1000 trade shuffles
  Trade count >= 50
  Sharpe floor >= 1.0
  Beat buy-and-hold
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
from v2.production.combined_strategy import (
    signal_v3, signal_v4, combine_average,
    backtest_position_driven, _z, compute_vol_regime,
    INITIAL, COMMISSION, SLIPPAGE, BARS_PER_YEAR,
)

OUT_DIR = ROOT / "results" / "production"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(42)


def gate_a_lookahead_audit(onc, btc):
    """Look-ahead test: factor shift sweep and leak direction check."""
    print("\n[GATE A] Look-ahead audit")
    px = btc["close"]
    lth = onc["btc_lth_supply"]

    # Leak direction: corr(lth[t], price[t+k])
    print("  LTH supply leak direction (after +24h shift):")
    for k in [-3, -1, 0, 1, 3]:
        c = lth.corr(px.shift(-k))
        print(f"    corr(LTH[t], close[t{k:+d}]) = {c:+.4f}")

    # Factor shift sweep on combined target
    print("  Factor shift sweep on combined V3+V4 AVERAGE:")
    t_v3 = signal_v3(onc, btc)
    t_v4 = signal_v4(onc, btc)
    sharpes = {}
    for shift_d in [-1, 0, 1, 7, 30, 90]:
        t = combine_average(t_v3, t_v4).shift(shift_d).fillna(0)
        r = backtest_position_driven(t, px)
        sharpes[shift_d] = r["sharpe"]
        print(f"    shift({shift_d:+3d}): Sharpe {r['sharpe']:+.3f}")

    # Pass criteria: shift(1) > shift(0) is normal; shift(7..90) should not collapse
    base = sharpes[1]
    far = sharpes[30]
    pass_a = (abs(base - far) < 1.0) and (sharpes[1] > 0)
    print(f"  Gate A: {'PASS' if pass_a else 'WARN'}  (base+1d={base:+.2f}, +30d={far:+.2f})")
    return pass_a, sharpes


def gate_b_random_control(onc, btc, n_seeds=20):
    """Random direction at same activity rate (% non-flat) per regime."""
    print("\n[GATE B] Random control")
    t_v3 = signal_v3(onc, btc)
    t_v4 = signal_v4(onc, btc)
    t_combined = combine_average(t_v3, t_v4)
    actual_long_pct = float((t_combined > 0).sum()) / len(t_combined)
    actual_short_pct = float((t_combined < 0).sum()) / len(t_combined)
    print(f"  Combined target: long {actual_long_pct*100:.1f}%, short {actual_short_pct*100:.1f}%")

    real_r = backtest_position_driven(t_combined, btc["close"])
    real_sh = real_r["sharpe"]

    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        # Random metric, threshold-based long/short with same activity rate
        rand_metric = pd.Series(rng.standard_normal(len(btc)).cumsum(), index=btc.index)
        rand_z = _z(rand_metric, 90)
        target = pd.Series(0.0, index=btc.index)
        # Calibrate thresholds to match actual rates
        target[rand_z > rand_z.quantile(1 - actual_long_pct)] = 1
        target[rand_z < rand_z.quantile(actual_short_pct)] = -1
        target = target.shift(1).fillna(0)
        r = backtest_position_driven(target, btc["close"])
        sharpes.append(r["sharpe"])

    arr = np.array(sharpes)
    z = (real_sh - arr.mean()) / (arr.std() + 1e-12)
    print(f"  Real Sharpe: {real_sh:+.3f}")
    print(f"  Random Sharpe: {arr.mean():+.3f} ± {arr.std():.3f}")
    print(f"  z-score: {z:+.2f}  ({'PASS' if z >= 1.96 else 'FAIL'} 95%)")
    return float(z), bool(z >= 1.96), real_r, arr


def is_oos_split(onc, btc, split_pct=0.70):
    """IS/OOS at 70/30."""
    print("\n[IS/OOS 70/30]")
    n = len(btc)
    split_idx = int(n * split_pct)
    split = btc.index[split_idx]

    t_v3 = signal_v3(onc, btc)
    t_v4 = signal_v4(onc, btc)
    target = combine_average(t_v3, t_v4)

    is_target = target.loc[btc.index <= split]
    is_px = btc.loc[btc.index <= split, "close"]
    oos_target = target.loc[btc.index > split]
    oos_px = btc.loc[btc.index > split, "close"]

    is_r = backtest_position_driven(is_target, is_px)
    oos_r = backtest_position_driven(oos_target, oos_px)
    print(f"  IS  ({btc.index[0].date()} -> {split.date()}): "
          f"Sharpe {is_r['sharpe']:+.3f}  Total {is_r['total_pct']:+.1f}%  MDD {is_r['mdd_pct']:+.2f}%")
    print(f"  OOS ({split.date()} -> {btc.index[-1].date()}): "
          f"Sharpe {oos_r['sharpe']:+.3f}  Total {oos_r['total_pct']:+.1f}%  MDD {oos_r['mdd_pct']:+.2f}%")
    pass_oos = (oos_r["sharpe"] > 0
                and oos_r["sharpe"] >= 0.5 * is_r["sharpe"])
    print(f"  Gate: {'PASS' if pass_oos else 'FAIL'}")
    return is_r, oos_r, pass_oos


def walk_forward(onc, btc, n_folds=5):
    print(f"\n[Walk-Forward {n_folds}-fold]")
    n = len(btc)
    fold = n // (n_folds + 1)
    rows = []
    t_v3 = signal_v3(onc, btc)
    t_v4 = signal_v4(onc, btc)
    target = combine_average(t_v3, t_v4)
    for i in range(n_folds):
        s = btc.index[fold * (i + 1)]
        e = btc.index[min(fold * (i + 2), n - 1)]
        t = target.loc[(target.index >= s) & (target.index <= e)]
        p = btc.loc[(btc.index >= s) & (btc.index <= e), "close"]
        r = backtest_position_driven(t, p)
        rows.append({"fold": i + 1, "test_start": s.date(), "test_end": e.date(),
                     "sharpe": r["sharpe"], "total_pct": r["total_pct"],
                     "mdd_pct": r["mdd_pct"], "n_long": r["n_long_bars"],
                     "n_short": r["n_short_bars"]})
        print(f"  fold {i+1} {s.date()} -> {e.date()}: "
              f"Sharpe {r['sharpe']:+.3f}  Total {r['total_pct']:+.1f}%  MDD {r['mdd_pct']:+.2f}%  "
              f"L {r['n_long_bars']} S {r['n_short_bars']}")
    df = pd.DataFrame(rows)
    pass_wf = (df["sharpe"] > 0).sum() >= n_folds * 0.6 and df["sharpe"].mean() > 0
    print(f"  avg Sharpe: {df['sharpe'].mean():+.3f}  positive folds: {(df['sharpe']>0).sum()}/{n_folds}  "
          f"{'PASS' if pass_wf else 'FAIL'}")
    return df, pass_wf


def bootstrap_ci(rets, n_resamples=1000, block=30, alpha=0.05):
    print(f"\n[Bootstrap CI {n_resamples}x, {block}d block]")
    rets = rets.dropna().values
    n = len(rets)
    if n < block * 2:
        return None
    sh = np.empty(n_resamples)
    pn = np.empty(n_resamples)
    md = np.empty(n_resamples)
    s_yr = np.sqrt(BARS_PER_YEAR)
    for i in range(n_resamples):
        nb = int(np.ceil(n / block))
        starts = RNG.integers(0, n - block + 1, size=nb)
        idx = np.concatenate([np.arange(s, s + block) for s in starts])[:n]
        sample = rets[idx]
        sh[i] = sample.mean() / (sample.std() + 1e-12) * s_yr
        cum = np.cumprod(1.0 + sample)
        pn[i] = (cum[-1] - 1) * 100
        peak = np.maximum.accumulate(cum)
        md[i] = ((cum - peak) / peak).min() * 100
    print(f"  Sharpe: mean {sh.mean():+.3f}  95% CI [{np.percentile(sh, 2.5):+.2f}, {np.percentile(sh, 97.5):+.2f}]  "
          f"P(>0)={(sh>0).mean()*100:.1f}%")
    print(f"  PnL %:  mean {pn.mean():+.1f}  95% CI [{np.percentile(pn, 2.5):+.1f}, {np.percentile(pn, 97.5):+.1f}]")
    print(f"  MDD %:  mean {md.mean():+.1f}  95% CI [{np.percentile(md, 2.5):+.1f}, {np.percentile(md, 97.5):+.1f}]")
    pass_ci = np.percentile(sh, 2.5) > 0
    print(f"  Gate: {'PASS' if pass_ci else 'FAIL'} (lower 95% > 0)")
    return {"sharpe_lower": float(np.percentile(sh, 2.5)),
            "sharpe_upper": float(np.percentile(sh, 97.5)),
            "sharpe_mean": float(sh.mean()),
            "p_positive": float((sh > 0).mean()),
            "pass": pass_ci}


def monte_carlo_shuffle(rets, n_resamples=1000, capital=INITIAL):
    print(f"\n[Monte Carlo {n_resamples}x trade shuffle]")
    rets = rets.dropna().values
    n = len(rets)
    md = np.empty(n_resamples)
    final = np.empty(n_resamples)
    sh = np.empty(n_resamples)
    s_yr = np.sqrt(BARS_PER_YEAR)
    for i in range(n_resamples):
        sample = rets[RNG.permutation(n)]
        cum = np.cumprod(1.0 + sample)
        final[i] = (cum[-1] - 1) * 100
        peak = np.maximum.accumulate(cum)
        md[i] = ((cum - peak) / peak).min() * 100
        sh[i] = sample.mean() / (sample.std() + 1e-12) * s_yr
    print(f"  PnL shuffle: mean {final.mean():+.1f}%  95% CI [{np.percentile(final, 2.5):+.1f}, {np.percentile(final, 97.5):+.1f}]")
    print(f"  MDD shuffle: mean {md.mean():+.1f}%  95% CI [{np.percentile(md, 2.5):+.1f}, {np.percentile(md, 97.5):+.1f}]")
    pass_mc = np.percentile(final, 2.5) > 0
    print(f"  Gate: {'PASS' if pass_mc else 'FAIL'}")
    return {"pnl_lower": float(np.percentile(final, 2.5)),
            "mdd_mean": float(md.mean()), "pass": pass_mc}


def main():
    print("=" * 70)
    print("A2 — Full validation on V3+V4 AVERAGE combined strategy")
    print("=" * 70)
    btc, onc = load_aligned("1D")

    # Buy-and-hold reference
    bh = buy_and_hold_metrics(btc["close"])
    print(f"\nBuy-and-hold reference: Sharpe {bh['sharpe']:+.3f}  Total {bh['total_pct']:+.1f}%  "
          f"MDD {bh['mdd_pct']:+.2f}%")

    # Full-period combined
    t_v3 = signal_v3(onc, btc)
    t_v4 = signal_v4(onc, btc)
    target = combine_average(t_v3, t_v4)
    full_r = backtest_position_driven(target, btc["close"])
    print(f"\nFull-period combined: Sharpe {full_r['sharpe']:+.3f}  Total {full_r['total_pct']:+.1f}%  "
          f"MDD {full_r['mdd_pct']:+.2f}%  L {full_r['n_long_bars']} S {full_r['n_short_bars']}")

    # Run all gates
    pass_a, _ = gate_a_lookahead_audit(onc, btc)
    z_b, pass_b, _, _ = gate_b_random_control(onc, btc)
    is_r, oos_r, pass_oos = is_oos_split(onc, btc)
    wf_df, pass_wf = walk_forward(onc, btc)
    ci = bootstrap_ci(full_r["rets"])
    mc = monte_carlo_shuffle(full_r["rets"])

    pass_trade_count = full_r["n_long_bars"] + full_r["n_short_bars"] >= 50
    pass_sharpe_floor = full_r["sharpe"] >= 1.0
    pass_beat_bh = full_r["sharpe"] > bh["sharpe"]

    print("\n" + "=" * 70)
    print("VERDICT GATES SUMMARY")
    print("=" * 70)
    gates = {
        "Gate A look-ahead audit": pass_a,
        "Gate B random control": pass_b,
        "IS/OOS": pass_oos,
        "Walk-forward": pass_wf,
        "Bootstrap CI Sharpe lower > 0": ci["pass"] if ci else False,
        "Monte Carlo PnL lower > 0": mc["pass"] if mc else False,
        "Trade count >= 50": pass_trade_count,
        "Sharpe floor >= 1.0": pass_sharpe_floor,
        "Beat buy-and-hold": pass_beat_bh,
    }
    for g, p in gates.items():
        print(f"  {'PASS' if p else 'FAIL':6s}  {g}")

    n_pass = sum(gates.values())
    n_total = len(gates)
    if n_pass == n_total:
        verdict = "ADOPT — production candidate"
    elif n_pass >= n_total - 1:
        verdict = f"PROVISIONAL — {n_pass}/{n_total} gates PASS"
    else:
        verdict = f"REJECT — only {n_pass}/{n_total} gates PASS"
    print(f"\nVERDICT: **{verdict}**")

    # Save report
    rep = OUT_DIR / "A2_FULL_VALIDATION_REPORT.md"
    lines = ["# A2 — Combined V3+V4 AVERAGE Full Validation",
             "",
             "## Strategy",
             "- Sub 4 (vol-regime LTH) signal × 0.5 + Sub 3 (LTH velocity) signal × 0.5",
             "- BTC daily, position-driven (long/short/flat with half-position averaging)",
             "- Costs: 0.04% commission + 0.02% slippage per side, applied on every position change",
             "",
             "## Full period",
             f"- Sharpe **{full_r['sharpe']:+.3f}**, Total **{full_r['total_pct']:+.1f}%**, "
             f"MDD **{full_r['mdd_pct']:+.2f}%**",
             f"- Long bars: {full_r['n_long_bars']}, Short bars: {full_r['n_short_bars']}, "
             f"Position changes: {full_r['n_pos_changes']}",
             f"- Buy-and-hold ref: Sharpe {bh['sharpe']:+.3f}, Total {bh['total_pct']:+.1f}%",
             "",
             "## IS/OOS 70/30",
             f"- IS  Sharpe {is_r['sharpe']:+.3f}, Total {is_r['total_pct']:+.1f}%",
             f"- OOS Sharpe {oos_r['sharpe']:+.3f}, Total {oos_r['total_pct']:+.1f}%",
             "",
             "## Walk-Forward 5-fold",
             "| Fold | Period | Sharpe | Total | MDD |",
             "|---|---|---|---|---|"]
    for _, r in wf_df.iterrows():
        lines.append(f"| {r['fold']} | {r['test_start']} -> {r['test_end']} | {r['sharpe']:+.3f} | "
                     f"{r['total_pct']:+.1f}% | {r['mdd_pct']:+.2f}% |")
    lines += [f"- Avg Sharpe: {wf_df['sharpe'].mean():+.3f}",
              "",
              "## Gates"]
    for g, p in gates.items():
        lines.append(f"- {g}: **{'PASS' if p else 'FAIL'}**")
    lines += ["", f"### **{verdict}**"]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
