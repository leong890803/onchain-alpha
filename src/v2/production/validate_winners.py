"""D1+D2 — Full 9-gate validation on C2 Trend_LTH + C3 Tuned.

Two strategies tested in parallel:
  C2 Trend_LTH: trend regime (px vs 200d MA + slope) + LTH z=1.0
  C3 Tuned:     vol regime (60d vol / 180d rank) + LTH z=1.0 with 180d z-window

For each: Gate A + Gate B + IS/OOS + WF 5-fold + Bootstrap CI + MC + trade count
+ Sharpe floor + beat B&H.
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
    backtest_position_driven, _z, INITIAL, BARS_PER_YEAR,
)

OUT_DIR = ROOT / "results" / "production"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(42)


# ============================================================
# Strategy signal builders
# ============================================================

def signal_c2_trend_lth(onc, btc, lth_z_thr=1.0):
    """C2 winner: Trend regime conditional LTH."""
    px = btc["close"]
    ma200 = px.rolling(200).mean()
    slope_30 = ma200.pct_change(30)
    regime = pd.Series("MID", index=px.index)
    regime[(px > ma200) & (slope_30 > 0)] = "BULL"
    regime[(px < ma200) & (slope_30 < 0)] = "BEAR"

    # IC sign by trend regime (from C2 results):
    # BULL: -0.051 (sign -1)  --> high LTH = short
    # MID: +0.104 (sign +1)   --> high LTH = long
    # BEAR: +0.019 (excluded < 0.05)
    lth_z = _z(onc["btc_lth_supply"], 90)
    target = pd.Series(0, index=btc.index, dtype=int)
    bull = regime == "BULL"
    mid = regime == "MID"
    target[bull & (lth_z > lth_z_thr)] = -1
    target[bull & (lth_z < -lth_z_thr)] = 1
    target[mid & (lth_z > lth_z_thr)] = 1
    target[mid & (lth_z < -lth_z_thr)] = -1
    return target.shift(1).fillna(0).astype(int)


def signal_c3_tuned(onc, btc, vol_win=60, rank_win=180,
                     lth_z_thr=1.0, lth_z_win=180):
    """C3 winner: tuned vol-regime LTH."""
    rets = btc["close"].pct_change()
    vol = rets.rolling(vol_win).std() * np.sqrt(365)
    pct = vol.rolling(rank_win, min_periods=int(rank_win * 0.3)).rank(pct=True)
    regime = pd.Series("MID", index=btc.index)
    regime[pct < 0.33] = "LOW"
    regime[pct > 0.67] = "HIGH"

    lth_z = _z(onc["btc_lth_supply"], lth_z_win)
    target = pd.Series(0, index=btc.index, dtype=int)
    target[(regime != "HIGH") & (lth_z > lth_z_thr)] = 1
    target[(regime != "HIGH") & (lth_z < -lth_z_thr)] = -1
    target[(regime == "HIGH") & (lth_z > lth_z_thr)] = -1
    target[(regime == "HIGH") & (lth_z < -lth_z_thr)] = 1
    return target.shift(1).fillna(0).astype(int)


# ============================================================
# Validation gates
# ============================================================

def gate_a_audit(target_fn, onc, btc, name):
    print(f"\n[Gate A — {name}] Look-ahead audit (factor shift sweep)")
    t_base = target_fn(onc, btc)
    out = {}
    for shift_d in [-1, 0, 1, 7, 30, 90]:
        t = t_base.shift(shift_d).fillna(0).astype(int)
        r = backtest_position_driven(t, btc["close"])
        out[shift_d] = r["sharpe"]
        print(f"    shift({shift_d:+3d}d): Sharpe {r['sharpe']:+.3f}")
    pass_a = (out[1] > 0) and (abs(out[1] - out[30]) < 1.0)
    print(f"    Gate A: {'PASS' if pass_a else 'WARN'}")
    return pass_a, out


def gate_b_random(target_fn, onc, btc, name, n_seeds=20):
    print(f"\n[Gate B — {name}] Random control")
    t = target_fn(onc, btc)
    long_pct = float((t > 0).sum()) / len(t)
    short_pct = float((t < 0).sum()) / len(t)
    real_r = backtest_position_driven(t, btc["close"])
    print(f"    Real Sharpe: {real_r['sharpe']:+.3f}  (long {long_pct*100:.1f}% / short {short_pct*100:.1f}%)")

    sharpes = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        rand_metric = pd.Series(rng.standard_normal(len(btc)).cumsum(), index=btc.index)
        rand_z = _z(rand_metric, 90)
        target = pd.Series(0, index=btc.index, dtype=int)
        target[rand_z > rand_z.quantile(1 - long_pct)] = 1
        target[rand_z < rand_z.quantile(short_pct)] = -1
        target = target.shift(1).fillna(0).astype(int)
        r = backtest_position_driven(target, btc["close"])
        sharpes.append(r["sharpe"])

    arr = np.array(sharpes)
    z = (real_r["sharpe"] - arr.mean()) / (arr.std() + 1e-12)
    print(f"    Random: {arr.mean():+.3f} ± {arr.std():.3f}")
    print(f"    z-score: {z:+.2f}  ({'PASS' if z >= 1.96 else 'FAIL'} 95%)")
    return float(z), bool(z >= 1.96), real_r


def is_oos(target_fn, onc, btc, split_pct=0.70):
    n = len(btc)
    split = btc.index[int(n * split_pct)]
    t = target_fn(onc, btc)
    is_t = t.loc[btc.index <= split]
    is_p = btc.loc[btc.index <= split, "close"]
    oos_t = t.loc[btc.index > split]
    oos_p = btc.loc[btc.index > split, "close"]
    is_r = backtest_position_driven(is_t, is_p)
    oos_r = backtest_position_driven(oos_t, oos_p)
    pass_oos = (oos_r["sharpe"] > 0
                and oos_r["sharpe"] >= 0.5 * is_r["sharpe"])
    print(f"\n[IS/OOS] split @ {split.date()}")
    print(f"    IS  Sharpe {is_r['sharpe']:+.3f}  Total {is_r['total_pct']:+.1f}%")
    print(f"    OOS Sharpe {oos_r['sharpe']:+.3f}  Total {oos_r['total_pct']:+.1f}%")
    print(f"    Gate: {'PASS' if pass_oos else 'FAIL'}")
    return is_r, oos_r, pass_oos


def walk_forward(target_fn, onc, btc, n_folds=5):
    n = len(btc)
    fold = n // (n_folds + 1)
    rows = []
    t = target_fn(onc, btc)
    for i in range(n_folds):
        s = btc.index[fold * (i + 1)]
        e = btc.index[min(fold * (i + 2), n - 1)]
        sub_t = t.loc[(t.index >= s) & (t.index <= e)]
        sub_p = btc.loc[(btc.index >= s) & (btc.index <= e), "close"]
        r = backtest_position_driven(sub_t, sub_p)
        rows.append({"fold": i + 1, "test_start": s.date(), "test_end": e.date(),
                     "sharpe": r["sharpe"], "total_pct": r["total_pct"],
                     "mdd_pct": r["mdd_pct"]})
    df = pd.DataFrame(rows)
    pass_wf = (df["sharpe"] > 0).sum() >= n_folds * 0.6 and df["sharpe"].mean() > 0
    print(f"\n[Walk-Forward {n_folds}-fold]")
    for _, r in df.iterrows():
        print(f"    fold {r['fold']} {r['test_start']} -> {r['test_end']}: "
              f"Sharpe {r['sharpe']:+.3f}  Total {r['total_pct']:+.1f}%  MDD {r['mdd_pct']:+.2f}%")
    print(f"    avg Sharpe {df['sharpe'].mean():+.3f}  positive folds {(df['sharpe']>0).sum()}/{n_folds}  "
          f"{'PASS' if pass_wf else 'FAIL'}")
    return df, pass_wf


def bootstrap_ci(rets, n=1000, block=30):
    rets = rets.dropna().values
    nn = len(rets)
    if nn < block * 2:
        return None
    sh = np.empty(n)
    s_yr = np.sqrt(BARS_PER_YEAR)
    for i in range(n):
        nb = int(np.ceil(nn / block))
        starts = RNG.integers(0, nn - block + 1, size=nb)
        idx = np.concatenate([np.arange(s, s + block) for s in starts])[:nn]
        sample = rets[idx]
        sh[i] = sample.mean() / (sample.std() + 1e-12) * s_yr
    lower = float(np.percentile(sh, 2.5))
    upper = float(np.percentile(sh, 97.5))
    p_pos = float((sh > 0).mean())
    print(f"\n[Bootstrap CI 1000x]")
    print(f"    Sharpe: 95% CI [{lower:+.2f}, {upper:+.2f}]  P(>0)={p_pos*100:.1f}%")
    pass_ci = lower > 0
    print(f"    Gate: {'PASS' if pass_ci else 'FAIL'}")
    return {"lower": lower, "upper": upper, "p_pos": p_pos, "pass": pass_ci}


def monte_carlo(rets, n=1000):
    rets = rets.dropna().values
    nn = len(rets)
    final = np.empty(n)
    for i in range(n):
        sample = rets[RNG.permutation(nn)]
        cum = np.cumprod(1.0 + sample)
        final[i] = (cum[-1] - 1) * 100
    lower = float(np.percentile(final, 2.5))
    print(f"\n[Monte Carlo 1000x]")
    print(f"    PnL shuffle: 95% CI [{lower:+.1f}%, {np.percentile(final, 97.5):+.1f}%]")
    pass_mc = lower > 0
    print(f"    Gate: {'PASS' if pass_mc else 'FAIL'}")
    return {"lower": lower, "pass": pass_mc}


# ============================================================
# Run validation on a single strategy
# ============================================================

def run_validation(target_fn, name, onc, btc, bh):
    print("\n" + "=" * 70)
    print(f"VALIDATING: {name}")
    print("=" * 70)
    full_t = target_fn(onc, btc)
    full_r = backtest_position_driven(full_t, btc["close"])
    print(f"\n[Full period]")
    print(f"    Sharpe {full_r['sharpe']:+.3f}  Total {full_r['total_pct']:+.1f}%  "
          f"MDD {full_r['mdd_pct']:+.2f}%  L {full_r['n_long_bars']} S {full_r['n_short_bars']}")

    pass_a, _ = gate_a_audit(target_fn, onc, btc, name)
    z_b, pass_b, _ = gate_b_random(target_fn, onc, btc, name)
    is_r, oos_r, pass_oos = is_oos(target_fn, onc, btc)
    wf_df, pass_wf = walk_forward(target_fn, onc, btc)
    ci = bootstrap_ci(full_r["rets"])
    mc = monte_carlo(full_r["rets"])

    pass_trade = (full_r["n_long_bars"] + full_r["n_short_bars"]) >= 50
    pass_floor = full_r["sharpe"] >= 1.0
    pass_bh = full_r["sharpe"] > bh["sharpe"]

    gates = {
        "Gate A look-ahead": pass_a,
        "Gate B random control": pass_b,
        "IS/OOS": pass_oos,
        "Walk-forward": pass_wf,
        "Bootstrap CI Sharpe lower > 0": ci["pass"] if ci else False,
        "Monte Carlo PnL lower > 0": mc["pass"] if mc else False,
        "Trade count >= 50": pass_trade,
        "Sharpe floor >= 1.0": pass_floor,
        "Beat buy-and-hold": pass_bh,
    }
    n_pass = sum(gates.values())
    print(f"\n[VERDICT]")
    for g, p in gates.items():
        print(f"    {'PASS' if p else 'FAIL':4s}  {g}")
    print(f"\n    {n_pass}/{len(gates)} gates PASS")
    if n_pass == len(gates):
        verdict = "ADOPT"
    elif n_pass >= len(gates) - 1:
        verdict = "PROVISIONAL (1 fail)"
    elif n_pass >= len(gates) - 2:
        verdict = "PROVISIONAL (2 fails)"
    else:
        verdict = "REJECT"
    print(f"    Verdict: **{verdict}**")
    return {
        "name": name, "full": full_r, "is": is_r, "oos": oos_r,
        "wf": wf_df, "ci": ci, "mc": mc, "z_b": z_b, "gates": gates,
        "n_pass": n_pass, "verdict": verdict,
    }


def main():
    btc, onc = load_aligned("1D")
    bh = buy_and_hold_metrics(btc["close"])
    print(f"Period: {btc.index[0].date()} -> {btc.index[-1].date()}")
    print(f"Buy-and-hold: Sharpe {bh['sharpe']:+.3f}  Total {bh['total_pct']:+.1f}%")

    res_c2 = run_validation(signal_c2_trend_lth, "C2 Trend_LTH (z=1.0)", onc, btc, bh)
    res_c3 = run_validation(signal_c3_tuned, "C3 Tuned (60/180/1.0/180)", onc, btc, bh)

    # Write report
    rep = OUT_DIR / "WINNERS_VALIDATION_REPORT.md"
    lines = ["# D1+D2 — Full validation on v2.5 winners",
             f"\nPeriod: {btc.index[0].date()} -> {btc.index[-1].date()}",
             f"Buy-and-hold: Sharpe {bh['sharpe']:+.3f}, Total {bh['total_pct']:+.1f}%",
             ""]
    for res in [res_c2, res_c3]:
        lines += [f"## {res['name']}",
                  "",
                  f"### Full period",
                  f"- Sharpe **{res['full']['sharpe']:+.3f}**, Total {res['full']['total_pct']:+.1f}%, "
                  f"MDD {res['full']['mdd_pct']:+.2f}%",
                  f"- L {res['full']['n_long_bars']}, S {res['full']['n_short_bars']}",
                  "",
                  f"### IS/OOS",
                  f"- IS  Sharpe {res['is']['sharpe']:+.3f}, Total {res['is']['total_pct']:+.1f}%",
                  f"- OOS Sharpe {res['oos']['sharpe']:+.3f}, Total {res['oos']['total_pct']:+.1f}%",
                  "",
                  f"### Walk-Forward",
                  "| Fold | Period | Sharpe | Total | MDD |",
                  "|---|---|---|---|---|"]
        for _, r in res["wf"].iterrows():
            lines.append(f"| {r['fold']} | {r['test_start']} -> {r['test_end']} | "
                         f"{r['sharpe']:+.3f} | {r['total_pct']:+.1f}% | {r['mdd_pct']:+.2f}% |")
        lines += [f"- Avg Sharpe {res['wf']['sharpe'].mean():+.3f}",
                  f"- Positive folds: {(res['wf']['sharpe']>0).sum()}/{len(res['wf'])}",
                  "",
                  f"### Bootstrap CI Sharpe 95% [{res['ci']['lower']:+.2f}, {res['ci']['upper']:+.2f}]",
                  f"P(>0)={res['ci']['p_pos']*100:.1f}%",
                  "",
                  f"### Gate B z-score: **{res['z_b']:+.2f}**",
                  "",
                  f"### Gates ({res['n_pass']}/{len(res['gates'])})"]
        for g, p in res['gates'].items():
            lines.append(f"- {g}: **{'PASS' if p else 'FAIL'}**")
        lines += [f"\n### **{res['verdict']}**", "", "---", ""]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n\nReport: {rep}")

    print("\n" + "=" * 70)
    print("OVERALL")
    print("=" * 70)
    print(f"  C2 Trend_LTH: {res_c2['n_pass']}/9 gates --> {res_c2['verdict']}")
    print(f"  C3 Tuned:     {res_c3['n_pass']}/9 gates --> {res_c3['verdict']}")


if __name__ == "__main__":
    main()
