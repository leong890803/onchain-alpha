"""Look-ahead bias audit — 6 tests:
  1. NUPL data resolution (is it really hourly, or daily forward-filled?)
  2. Random signal control (Sharpe should be ~0)
  3. shift(1) -> shift(24) -> shift(48) -> shift(168) factor lag sweep
  4. Future-date factor — deliberately inject look-ahead, see Sharpe go to ∞
  5. Cross-check: factor at H+0 vs H+1 — should differ if factor is intra-bar
  6. Realistic-execution backtest: enter at open[t+1] not open[t]
"""
from __future__ import annotations
import sys
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from factor_lab.data_loader import load_aligned
from factor_lab.factor_builder import build_factor_library, f_zscore, f_diff
from alpha.signals import v1_single_best, v3_pillar_count, normalize
from backtest.engine import backtest_target_position, metrics_from_result


def test_1_data_resolution(onc, btc):
    print("\n[TEST 1] On-chain data resolution check")
    print("-" * 60)
    for col in ["btc_nupl_account_based", "btc_mvrv_z_score",
                "btc_perp_open_interest_usd", "btc_sopr_adjusted",
                "btc_lth_supply", "btc_realized_price_usd",
                "btc_cdd", "btc_reserve_risk", "btc_ssr",
                "btc_exchange_netflow", "btc_sth_supply",
                "btc_realized_cap_usd"]:
        if col not in onc.columns:
            continue
        s = onc[col]
        diff_zero = (s.diff() == 0)
        max_run, cur_run = 0, 0
        for v in diff_zero.values:
            if v:
                cur_run += 1
                max_run = max(max_run, cur_run)
            else:
                cur_run = 0
        # When during the day does the value change?
        change_idx = s[s.diff() != 0].index
        change_hours = pd.Index(change_idx).hour.value_counts().head(3)
        chg_hour_str = ",".join(f"h{h}={c}" for h, c in change_hours.items())
        print(f"  {col:35s}  max_run={max_run:>4}h  "
              f"top_change_hours: {chg_hour_str}")
    # Also: when does NUPL value at hour 12 of day D get fixed?
    # Compare to BTC close of same day vs prior day vs next day
    print("\n  NUPL leak direction check:")
    nupl = onc["btc_nupl_account_based"]
    btc_c = btc["close"]
    daily_nupl = nupl.resample("1D").first()
    daily_btc = btc_c.resample("1D").last()  # end-of-day close
    # If NUPL[D] correlates with BTC close at end of D-1: no leak
    # If NUPL[D] correlates with BTC close at end of D itself: LEAK
    # If NUPL[D] correlates with BTC close at end of D+1: massive leak
    for shift_d in [-2, -1, 0, +1, +2]:
        c1 = daily_nupl.corr(daily_btc.shift(-shift_d))
        print(f"    corr(NUPL[D], BTC_close[D{shift_d:+d}]) = {c1:+.4f}")
    print("    Highest corr at shift=0 means NUPL uses CURRENT day's data (LEAK).")
    print("    Highest at shift=-1 means NUPL uses PRIOR day's data (clean).")


def test_2_random_signal_sharpe(btc, n_trials=10):
    print("\n[TEST 2] Random signal control — Sharpe should be ~0")
    print("-" * 60)
    rng = np.random.default_rng(42)
    sharpes = []
    for trial in range(n_trials):
        # Random target = -1, 0, +1 with equal prob
        idx = btc.index
        target = pd.Series(rng.choice([-1, 0, 1], size=len(idx),
                                        p=[0.05, 0.90, 0.05]),
                           index=idx).astype(int)
        res = backtest_target_position(target, btc)
        m = metrics_from_result(res)
        sharpes.append(m["sharpe"])
        print(f"  trial {trial+1}: N={m['n_trades']:>4}  "
              f"Sharpe {m['sharpe']:+.3f}  PnL {m['pnl_pct']:+.1f}%")
    print(f"  mean Sharpe over {n_trials} random trials: {np.mean(sharpes):+.3f}")
    print(f"  expected ~0; if significantly different from 0, suspicion of bug")


def test_3_factor_shift_sweep(F, btc, factor_meta):
    print("\n[TEST 3] Factor lag sensitivity — shift(1) vs shift(24) vs shift(168)")
    print("-" * 60)
    print("  If shift(24) Sharpe collapses vs shift(1), look-ahead at hourly level.")
    print("  If shift(1) and shift(24) similar, no hourly leakage.")
    # Use V3 K=2
    pillar_map = {
        "Valuation": ["mvrv", "realized", "reserve_risk"],
        "PnL": ["sopr", "nupl"],
        "Holder": ["lth", "sth", "cdd"],
        "Liquidity": ["ssr", "exchange"],
        "Leverage": ["perp_open", "oi"],
    }
    pillars = {p: [] for p in pillar_map}
    for m in factor_meta:
        fname = m["factor"]
        for pillar, keywords in pillar_map.items():
            if any(k in fname.lower() for k in keywords):
                pillars[pillar].append((fname, m["ic_sign"], "bullish"))
                pillars[pillar].append((fname, m["ic_sign"], "bearish"))
                break
    pillars = {p: m for p, m in pillars.items() if m}

    # Build pillar fires WITHOUT shift, then test multiple shifts
    z_thr = 1.0
    long_fires_raw = pd.DataFrame(index=F.index)
    short_fires_raw = pd.DataFrame(index=F.index)
    for pname, members in pillars.items():
        long_or = pd.Series(False, index=F.index)
        short_or = pd.Series(False, index=F.index)
        for fname, sign, _ in members:
            if fname not in F.columns:
                continue
            z = normalize(F[fname], 90 * 24)
            if sign > 0:
                long_or |= (z > z_thr)
                short_or |= (z < -z_thr)
            else:
                long_or |= (z < -z_thr)
                short_or |= (z > z_thr)
        long_fires_raw[pname] = long_or.astype(int)
        short_fires_raw[pname] = short_or.astype(int)
    long_count_raw = long_fires_raw.sum(axis=1)
    short_count_raw = short_fires_raw.sum(axis=1)

    K = 2
    for shift_h in [0, 1, 6, 24, 72, 168, 336]:
        long_count = long_count_raw.shift(shift_h)
        short_count = short_count_raw.shift(shift_h)
        target = pd.Series(0, index=F.index, dtype=int)
        target[long_count >= K] = 1
        target[short_count >= K] = -1
        target[(long_count >= K) & (short_count >= K)] = 0
        res = backtest_target_position(target, btc)
        m = metrics_from_result(res)
        print(f"  shift({shift_h:>3}h): N {m['n_trades']:>5}  "
              f"Sharpe {m['sharpe']:+.3f}  PnL {m['pnl_pct']:+.1f}%  "
              f"DD {m['max_dd_pct']:.2f}%")


def test_4_inject_lookahead(F, btc, factor_meta):
    print("\n[TEST 4] DELIBERATE look-ahead injection — Sharpe should explode")
    print("-" * 60)
    print("  Cheat: use forward return as 'signal'. If our infra is sane, Sharpe -> huge.")
    fwd = btc["close"].shift(-12) / btc["close"] - 1.0  # know future 12h return
    target = pd.Series(0, index=btc.index, dtype=int)
    target[fwd > 0.005] = 1  # know: will go up >0.5% in 12h -> long
    target[fwd < -0.005] = -1
    res = backtest_target_position(target, btc)
    m = metrics_from_result(res)
    print(f"  Cheat signal: N {m['n_trades']}  Sharpe {m['sharpe']:+.3f}  "
          f"PnL {m['pnl_pct']:+.1f}%  WR {m['win_rate']:.1f}%  PF {m['pf']:.2f}")
    print(f"  Expected: Sharpe >> 10, PnL >> 1000%, WR ~95%+ (if infra is leak-free)")


def test_5_factor_intrabar(F, onc, btc):
    print("\n[TEST 5] Factor intra-bar variability (can factor change within 1h?)")
    print("-" * 60)
    print("  If factor changes within 1h -> fine.")
    print("  If factor stays flat for >1h block -> daily-aggregated, possibly with lag bias.")
    for col in ["btc_nupl_account_based",
                "btc_mvrv_z_score",
                "btc_perp_open_interest_usd",
                "btc_realized_price_usd",
                "btc_sopr_adjusted",
                "btc_lth_supply",
                "btc_cdd",
                "btc_reserve_risk",
                "btc_ssr",
                "btc_exchange_netflow",
                "btc_sth_supply"]:
        if col not in onc.columns:
            continue
        s = onc[col]
        # How many unique values per 24h block (groupby day)?
        avg_uniq = s.resample("1D").apply(lambda x: x.nunique()).mean()
        # Variance ratio: variance over 1h vs over 24h
        var_1h = s.diff().var()
        var_24h = s.diff(24).var()
        print(f"  {col:35s}  avg_unique_per_day={avg_uniq:>5.2f}  "
              f"var(diff_1h)/var(diff_24h)={var_1h/(var_24h+1e-12):.3f}")


def test_6_realistic_execution(F, btc, factor_meta):
    print("\n[TEST 6] Realistic execution: enter at open[t+1] (1-bar gap)")
    print("-" * 60)
    print("  The current backtest enters at open[t] using target[t] = signal_built_from_factor[t-1].")
    print("  Truly realistic: order placed using signal at t-1's close, fills at open[t]. Same as current.")
    print("  But what if we add 1 more bar of execution lag? Sharpe should drop modestly, not crash.")
    pillar_map = {
        "Valuation": ["mvrv", "realized", "reserve_risk"],
        "PnL": ["sopr", "nupl"],
        "Holder": ["lth", "sth", "cdd"],
        "Liquidity": ["ssr", "exchange"],
        "Leverage": ["perp_open", "oi"],
    }
    pillars = {p: [] for p in pillar_map}
    for m in factor_meta:
        fname = m["factor"]
        for pillar, keywords in pillar_map.items():
            if any(k in fname.lower() for k in keywords):
                pillars[pillar].append((fname, m["ic_sign"], "bullish"))
                pillars[pillar].append((fname, m["ic_sign"], "bearish"))
                break
    pillars = {p: m for p, m in pillars.items() if m}
    target = v3_pillar_count(F, pillars, K_long=2, K_short=2, z_thr=1.0)
    target_lag2 = target.shift(1)  # add 1 more bar of lag (total: 2 bars from factor)
    res_orig = backtest_target_position(target, btc)
    res_lag2 = backtest_target_position(target_lag2, btc)
    m_orig = metrics_from_result(res_orig)
    m_lag2 = metrics_from_result(res_lag2)
    print(f"  Original:  N {m_orig['n_trades']}  Sharpe {m_orig['sharpe']:+.3f}  PnL {m_orig['pnl_pct']:+.1f}%")
    print(f"  +1 lag:    N {m_lag2['n_trades']}  Sharpe {m_lag2['sharpe']:+.3f}  PnL {m_lag2['pnl_pct']:+.1f}%")
    drop = m_orig['sharpe'] - m_lag2['sharpe']
    print(f"  Sharpe drop with +1 lag: {drop:+.3f}")
    print(f"  Big drop (>1.0) suggests hourly-level leakage; small drop = robust")


def main():
    print("=" * 70)
    print("LOOK-AHEAD AUDIT — onchain-alpha V3 K=2 z=1.0")
    print("=" * 70)
    onc, btc = load_aligned()
    F = build_factor_library(onc, btc["close"])
    sel = json.loads((ROOT / "results" / "phase2_selected_factors.json").read_text(encoding="utf-8"))
    factor_meta = sel["metadata"]
    print(f"  Data {onc.shape}  Factors {F.shape[1]}  Selected {len(factor_meta)}")

    test_1_data_resolution(onc, btc)
    test_5_factor_intrabar(F, onc, btc)
    test_2_random_signal_sharpe(btc)
    test_4_inject_lookahead(F, btc, factor_meta)
    test_6_realistic_execution(F, btc, factor_meta)
    test_3_factor_shift_sweep(F, btc, factor_meta)


if __name__ == "__main__":
    main()
