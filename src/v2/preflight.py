"""v2 Pre-flight: 3 checks
  1. Re-test silent-bottom V3 with +24h NUPL/LTH/STH shift
  2. Verify ETH/SOL data range overlap with BTC + on-chain
  3. Identify cycle anchor dates (BTC tops/bottoms 2020-2026)
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned, load_eth_ohlcv, load_sol_ohlcv, load_onchain
from v2.common.benchmarks import buy_and_hold_metrics, random_control_z

OUT_DIR = ROOT / "results" / "preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def check1_silent_bottom_v3_clean():
    """Re-run silent-bottom V3 logic but with +24h shift on daily-filled metrics."""
    print("\n[CHECK 1] silent-bottom V3 with clean data (+24h NUPL/LTH/STH shift)")
    print("-" * 70)
    btc, onc = load_aligned("1D")  # data loader auto-applies +24h shift

    df = btc.join(onc, how="left").dropna(subset=["close", "btc_mvrv_z_score"])

    # Replicate silent-bottom V3 pillar logic
    def _z(s, win):
        return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)

    df["P1"] = ((df["btc_mvrv_z_score"] < 0)
                | (df["close"] < df["btc_realized_price_usd"] * 1.10)
                | (df["btc_reserve_risk"] < df["btc_reserve_risk"].rolling(365).quantile(0.20))).fillna(False).astype(int)
    df["P2"] = ((df["btc_sopr_adjusted"] < 1.0)
                | (df["btc_nupl_account_based"] < 0.25)).fillna(False).astype(int)
    df["P3"] = ((df["btc_lth_supply"] > df["btc_lth_supply"].shift(30))
                | (_z(df["btc_cdd"], 168) < -0.5)).fillna(False).astype(int)
    flow_7d = df["btc_exchange_netflow"].rolling(7).sum()
    df["P4"] = ((_z(flow_7d, 90) < -1.0)
                | (_z(df["btc_ssr"], 365) < -1.0)).fillna(False).astype(int)
    df["P5"] = (_z(df["btc_perp_open_interest_usd"], 90) < -1.0).fillna(False).astype(int)
    df["pillars"] = df[["P1", "P2", "P3", "P4", "P5"]].sum(axis=1)
    df["entry"] = (df["pillars"] >= 2).astype(int)
    df["exit"] = (df["btc_mvrv_z_score"] > 3.0).astype(int)

    # DCA backtest (5 tranches, 6%/tranche, 30d gap, 90d cooldown, MVRV>3 exit, SL -25%, time-stop 365d)
    capital = 10_000.0
    cash = capital
    SLIPPAGE = 0.0002
    COMMISSION = 0.0004
    TRANCHE_PCT = 0.06
    DCA_GAP = 30  # days
    DCA_N = 5
    COOLDOWN = 90
    SL = -0.25
    TIME_STOP = 365

    last_signal_date = None
    open_pos = []  # list of dicts: {entry_date, entry_price, size}
    pending = []
    eq = []

    for dt, row in df.iterrows():
        # Process pending DCA
        new_pending = []
        for plan_date, idx in pending:
            if dt >= plan_date:
                size = capital * TRANCHE_PCT
                if cash > size:
                    px = row["close"] * (1 + SLIPPAGE)
                    comm = size * COMMISSION
                    cash -= (size + comm)
                    open_pos.append({"date": dt, "px": px, "size": size, "tag": f"T{idx}"})
            else:
                new_pending.append((plan_date, idx))
        pending = new_pending

        # Exits
        still = []
        for p in open_pos:
            held = (dt - p["date"]).days
            ret = (row["close"] - p["px"]) / p["px"]
            do_exit = (row["exit"] == 1) or (ret < SL) or (held > TIME_STOP)
            if do_exit:
                exit_px = row["close"] * (1 - SLIPPAGE)
                if ret < SL:
                    exit_px = p["px"] * (1 + SL) * (1 - SLIPPAGE)
                exit_notional = p["size"] * (exit_px / p["px"])
                exit_comm = exit_notional * COMMISSION
                cash += exit_notional - exit_comm
            else:
                still.append(p)
        open_pos = still

        # Entry
        if row["entry"] == 1:
            cooldown_ok = last_signal_date is None or (dt - last_signal_date).days > COOLDOWN
            if cooldown_ok and not pending:
                last_signal_date = dt
                size = capital * TRANCHE_PCT
                if cash > size:
                    px = row["close"] * (1 + SLIPPAGE)
                    comm = size * COMMISSION
                    cash -= (size + comm)
                    open_pos.append({"date": dt, "px": px, "size": size, "tag": "T0"})
                for i in range(1, DCA_N):
                    pending.append((dt + pd.Timedelta(days=i * DCA_GAP), i))

        # Mark equity
        equity = cash + sum(p["size"] * (row["close"] / p["px"]) for p in open_pos)
        eq.append((dt, equity))

    eq_df = pd.DataFrame(eq, columns=["dt", "equity"]).set_index("dt")
    rets = eq_df["equity"].pct_change().dropna()
    sh = rets.mean() / (rets.std() + 1e-12) * np.sqrt(365)
    total = (eq_df["equity"].iloc[-1] / capital - 1) * 100
    rm = eq_df["equity"].cummax()
    mdd = ((eq_df["equity"] - rm) / rm).min() * 100
    print(f"  V3 with +24h SHIFTED data: Sharpe {sh:+.3f}  Total {total:+.1f}%  MDD {mdd:+.2f}%")
    print(f"  (Compare to original V3: Sharpe +3.42, Total +846%)")

    # Random control
    rng = np.random.default_rng(42)
    target_per_year = 17  # match V3 freq
    p_daily = target_per_year / 365
    n_trials = 20
    rand_sharpes = []
    for trial in range(n_trials):
        df2 = df.copy()
        df2["entry"] = rng.choice([0, 1], size=len(df2), p=[1 - p_daily, p_daily]).astype(int)
        # Reuse same backtest engine (simplified — just compute Sharpe on engine equity)
        cash2 = capital
        op2, pen2 = [], []
        last2 = None
        eq2 = []
        for dt, row in df2.iterrows():
            new_p = []
            for pd_, idx in pen2:
                if dt >= pd_:
                    size = capital * TRANCHE_PCT
                    if cash2 > size:
                        px = row["close"] * (1 + SLIPPAGE)
                        cash2 -= size * (1 + COMMISSION)
                        op2.append({"date": dt, "px": px, "size": size})
                else:
                    new_p.append((pd_, idx))
            pen2 = new_p
            still2 = []
            for p in op2:
                held = (dt - p["date"]).days
                r = (row["close"] - p["px"]) / p["px"]
                do_e = (row["exit"] == 1) or (r < SL) or (held > TIME_STOP)
                if do_e:
                    expx = row["close"] * (1 - SLIPPAGE)
                    if r < SL:
                        expx = p["px"] * (1 + SL) * (1 - SLIPPAGE)
                    en = p["size"] * (expx / p["px"])
                    cash2 += en * (1 - COMMISSION)
                else:
                    still2.append(p)
            op2 = still2
            if row["entry"] == 1:
                ok = last2 is None or (dt - last2).days > COOLDOWN
                if ok and not pen2:
                    last2 = dt
                    size = capital * TRANCHE_PCT
                    if cash2 > size:
                        px = row["close"] * (1 + SLIPPAGE)
                        cash2 -= size * (1 + COMMISSION)
                        op2.append({"date": dt, "px": px, "size": size})
                    for i in range(1, DCA_N):
                        pen2.append((dt + pd.Timedelta(days=i * DCA_GAP), i))
            e = cash2 + sum(p["size"] * (row["close"] / p["px"]) for p in op2)
            eq2.append(e)
        rets2 = pd.Series(eq2).pct_change().dropna()
        sh2 = rets2.mean() / (rets2.std() + 1e-12) * np.sqrt(365)
        rand_sharpes.append(sh2)

    rand_arr = np.array(rand_sharpes)
    z = (sh - rand_arr.mean()) / (rand_arr.std() + 1e-12)
    print(f"  Random control (17/yr, n=20): Sharpe {rand_arr.mean():+.3f} ± {rand_arr.std():.3f}")
    print(f"  V3 z-score vs random: {z:+.2f}  ({'PASS 95% (z≥1.96)' if z >= 1.96 else 'FAIL 95%'})")
    return {"v3_sharpe": float(sh), "v3_total": float(total), "v3_mdd": float(mdd),
            "random_mean": float(rand_arr.mean()), "random_std": float(rand_arr.std()),
            "z_score": float(z), "pass_95": bool(z >= 1.96)}


def check2_eth_sol_overlap():
    print("\n[CHECK 2] ETH / SOL data overlap with BTC + on-chain")
    print("-" * 70)
    btc_d = load_aligned("1D")[0]
    eth = load_eth_ohlcv("1D")
    sol = load_sol_ohlcv("1D")
    print(f"  BTC + on-chain: {btc_d.index[0].date()} -> {btc_d.index[-1].date()}  ({len(btc_d)} bars)")
    print(f"  ETH:            {eth.index[0].date()} -> {eth.index[-1].date()}  ({len(eth)} bars)")
    print(f"  SOL:            {sol.index[0].date()} -> {sol.index[-1].date()}  ({len(sol)} bars)")
    common_btc_eth = btc_d.index.intersection(eth.index)
    common_btc_sol = btc_d.index.intersection(sol.index)
    common_all = common_btc_eth.intersection(common_btc_sol)
    print(f"  BTC + ETH:      {len(common_btc_eth)} bars")
    print(f"  BTC + SOL:      {len(common_btc_sol)} bars")
    print(f"  BTC + ETH + SOL: {len(common_all)} bars  ({common_all[0].date()} -> {common_all[-1].date()})")
    return {"btc_eth": len(common_btc_eth), "btc_sol": len(common_btc_sol),
            "all_three": len(common_all)}


def check3_cycle_anchors():
    print("\n[CHECK 3] BTC cycle anchor dates (rolling-max / rolling-min)")
    print("-" * 70)
    btc_d = load_aligned("1D")[0]
    px = btc_d["close"]

    # Rolling 60d max/min to identify peaks/troughs
    rolling_max_60 = px.rolling(180, center=True).max()
    rolling_min_60 = px.rolling(180, center=True).min()
    is_peak = (px == rolling_max_60) & (px > px.rolling(365).mean() * 1.5)
    is_trough = (px == rolling_min_60) & (px < px.rolling(365).mean() * 0.7)

    peaks = px[is_peak].dropna()
    troughs = px[is_trough].dropna()

    print(f"  Peaks (180d window, >1.5x 365d MA):")
    for dt, p in peaks.items():
        print(f"    {dt.date()}: ${p:,.0f}")
    print(f"  Troughs (180d window, <0.7x 365d MA):")
    for dt, p in troughs.items():
        print(f"    {dt.date()}: ${p:,.0f}")

    # Manual reference cycle dates
    print(f"\n  Manual reference (well-known BTC cycle points):")
    cycle_dates = {
        "2020-12-15 (start of 2021 bull)": pd.Timestamp("2020-12-15"),
        "2021-04-13 (1st peak)": pd.Timestamp("2021-04-13"),
        "2021-07-19 (mid-cycle bottom)": pd.Timestamp("2021-07-19"),
        "2021-11-09 (cycle top)": pd.Timestamp("2021-11-09"),
        "2022-06-18 (Luna crash low)": pd.Timestamp("2022-06-18"),
        "2022-11-22 (FTX collapse low)": pd.Timestamp("2022-11-22"),
        "2024-03-13 (2024 ATH)": pd.Timestamp("2024-03-13"),
    }
    for name, dt in cycle_dates.items():
        if dt in px.index:
            print(f"    {name}: ${px.loc[dt]:,.0f}")
    return {"manual_cycle": list(cycle_dates.keys())}


def main():
    print("=" * 70)
    print("v2 PRE-FLIGHT")
    print("=" * 70)

    r1 = check1_silent_bottom_v3_clean()
    r2 = check2_eth_sol_overlap()
    r3 = check3_cycle_anchors()

    # Save report
    rep = OUT_DIR / "preflight_report.md"
    lines = ["# v2 Pre-flight Report",
             "",
             "## Check 1 — silent-bottom V3 with cleaned data",
             f"- V3 Sharpe (+24h shift): **{r1['v3_sharpe']:+.3f}**",
             f"- V3 Total: {r1['v3_total']:+.1f}%, MDD {r1['v3_mdd']:+.2f}%",
             f"- Random control mean Sharpe: {r1['random_mean']:+.3f} ± {r1['random_std']:.3f}",
             f"- **z-score vs random**: **{r1['z_score']:+.2f}** ({'PASS' if r1['pass_95'] else 'FAIL'} 95% sig)",
             "",
             "## Check 2 — ETH/SOL data overlap",
             f"- BTC + ETH: {r2['btc_eth']} bars",
             f"- BTC + SOL: {r2['btc_sol']} bars",
             f"- All 3 common: {r2['all_three']} bars",
             "",
             "## Check 3 — Cycle anchor dates",
             "- See console output for peak/trough detection.",
             ""]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
