"""A1 — Combined V3+V4 strategy.

Combines Sub 4 winner (vol-regime + LTH supply z) with Sub 3 winner
(LTH velocity z) into a single position-driven daily strategy.

Signal logic (all on day t-1, traded at t open):
  vol_regime_t = HIGH/MID/LOW based on rolling 30d realized vol percentile (180d window)
  lth_z_t = z-score of btc_lth_supply over 90d window
  lth_vel_z_t = z-score of btc_lth_supply.diff(7) over 180d window

  if vol_regime_t == HIGH and lth_z_t > +1.0: SHORT
  if lth_vel_z_t < -0.5: LONG (overrides any HIGH-vol short above
                                because falling LTH = LTH distributing = bullish reaction)
  else: FLAT

Backtest: position-driven, BTC daily, fees 0.04% + slippage 0.02% per side.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned

INITIAL = 10_000.0
COMMISSION = 0.0004
SLIPPAGE = 0.0002
BARS_PER_YEAR = 365


def _z(s, win):
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def compute_vol_regime(prices, vol_win=30, rank_win=180):
    rets = prices.pct_change()
    vol = rets.rolling(vol_win).std() * np.sqrt(BARS_PER_YEAR)
    pct = vol.rolling(rank_win, min_periods=int(rank_win * 0.3)).rank(pct=True)
    regime = pd.Series("MID", index=prices.index)
    regime[pct < 0.33] = "LOW"
    regime[pct > 0.67] = "HIGH"
    return regime


def signal_v4(onc, btc, lth_z_thr=1.0, vol_win=30, rank_win=180, lth_z_window=90):
    """Sub 4 winner: vol-regime LTH (long/short)."""
    regime = compute_vol_regime(btc["close"], vol_win, rank_win)
    lth = onc["btc_lth_supply"]
    lth_z = _z(lth, lth_z_window)
    target = pd.Series(0, index=btc.index, dtype=int)
    # IC sign in regime-conditional logic (from Sub 4):
    # LOW-vol IC: +0.036 (weak +) → high z → long
    # MID-vol IC: +0.059 (weak +) → high z → long
    # HIGH-vol IC: -0.258 (strong -) → high z → short
    target[(regime != "HIGH") & (lth_z > lth_z_thr)] = 1
    target[(regime != "HIGH") & (lth_z < -lth_z_thr)] = -1
    target[(regime == "HIGH") & (lth_z > lth_z_thr)] = -1
    target[(regime == "HIGH") & (lth_z < -lth_z_thr)] = 1
    return target.shift(1).fillna(0).astype(int)


def signal_v3(onc, btc, lth_vel_z_thr=0.5, lth_vel_window=180):
    """Sub 3 winner: LTH velocity z. Sign = -1 (high velocity = bearish)."""
    lth = onc["btc_lth_supply"]
    lth_vel_z = _z(lth.diff(7), lth_vel_window)
    target = pd.Series(0, index=btc.index, dtype=int)
    target[lth_vel_z > lth_vel_z_thr] = -1   # IC -0.165 → high → short
    target[lth_vel_z < -lth_vel_z_thr] = 1   # low → long
    return target.shift(1).fillna(0).astype(int)


def combine_average(t1: pd.Series, t2: pd.Series) -> pd.Series:
    """Average two targets. {-1, 0, +1} -> {-1, -0.5, 0, +0.5, +1} but rounded.
    Half-positions allowed via float target.
    """
    return (0.5 * t1 + 0.5 * t2)


def combine_intersect(t1: pd.Series, t2: pd.Series) -> pd.Series:
    """Only trade when both signals agree."""
    target = pd.Series(0.0, index=t1.index)
    target[(t1 == 1) & (t2 == 1)] = 1
    target[(t1 == -1) & (t2 == -1)] = -1
    return target


def combine_union(t1: pd.Series, t2: pd.Series) -> pd.Series:
    """Take t1 unless flat, then t2."""
    target = t1.astype(float).copy()
    target[t1 == 0] = t2[t1 == 0]
    return target.fillna(0)


def backtest_position_driven(target, prices, capital=INITIAL):
    """target can be float (-1..+1). Apply costs on changes."""
    rets = prices.pct_change().fillna(0)
    target = target.astype(float).fillna(0)
    target_change = target.diff().abs().fillna(target.abs())
    cost = target_change * (COMMISSION + SLIPPAGE)
    sret = target * rets - cost

    eq = capital * (1 + sret).cumprod()
    sr = sret.dropna()
    sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(BARS_PER_YEAR) if sr.std() > 0 else 0
    total = (eq.iloc[-1] / capital - 1) * 100
    rm = eq.cummax()
    mdd = ((eq - rm) / rm).min() * 100
    n_long = int((target > 0).sum())
    n_short = int((target < 0).sum())
    n_flat = int((target == 0).sum())
    n_changes = int((target.diff() != 0).sum())
    return {"sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd),
            "n_long_bars": n_long, "n_short_bars": n_short, "n_flat_bars": n_flat,
            "n_pos_changes": n_changes,
            "final_eq": float(eq.iloc[-1]),
            "equity": eq, "rets": sret}


def metrics_from_rets(rets: pd.Series, capital: float = INITIAL) -> dict:
    sr = rets.dropna()
    sh = sr.mean() / (sr.std() + 1e-12) * np.sqrt(BARS_PER_YEAR) if sr.std() > 0 else 0
    eq = capital * (1 + sr).cumprod()
    total = (eq.iloc[-1] / capital - 1) * 100 if len(eq) else 0
    rm = eq.cummax()
    mdd = ((eq - rm) / rm).min() * 100 if len(eq) else 0
    return {"sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd)}


if __name__ == "__main__":
    btc, onc = load_aligned("1D")
    px = btc["close"]

    print(f"Period: {btc.index[0].date()} -> {btc.index[-1].date()}\n")

    # V4 alone
    t4 = signal_v4(onc, btc)
    r4 = backtest_position_driven(t4, px)
    print(f"V4 alone (vol-regime LTH):")
    print(f"  Sharpe {r4['sharpe']:+.3f}  Total {r4['total_pct']:+.1f}%  MDD {r4['mdd_pct']:+.2f}%  "
          f"L {r4['n_long_bars']} S {r4['n_short_bars']} chg {r4['n_pos_changes']}\n")

    # V3 alone
    t3 = signal_v3(onc, btc)
    r3 = backtest_position_driven(t3, px)
    print(f"V3 alone (LTH velocity):")
    print(f"  Sharpe {r3['sharpe']:+.3f}  Total {r3['total_pct']:+.1f}%  MDD {r3['mdd_pct']:+.2f}%  "
          f"L {r3['n_long_bars']} S {r3['n_short_bars']} chg {r3['n_pos_changes']}\n")

    # Combine: AVERAGE
    t_avg = combine_average(t3, t4)
    r_avg = backtest_position_driven(t_avg, px)
    print(f"V3+V4 AVERAGE (50/50 half-positions):")
    print(f"  Sharpe {r_avg['sharpe']:+.3f}  Total {r_avg['total_pct']:+.1f}%  MDD {r_avg['mdd_pct']:+.2f}%  "
          f"L {r_avg['n_long_bars']} S {r_avg['n_short_bars']} chg {r_avg['n_pos_changes']}\n")

    # Combine: INTERSECT
    t_int = combine_intersect(t3, t4)
    r_int = backtest_position_driven(t_int, px)
    print(f"V3+V4 INTERSECT (only when both agree):")
    print(f"  Sharpe {r_int['sharpe']:+.3f}  Total {r_int['total_pct']:+.1f}%  MDD {r_int['mdd_pct']:+.2f}%  "
          f"L {r_int['n_long_bars']} S {r_int['n_short_bars']} chg {r_int['n_pos_changes']}\n")

    # Combine: UNION
    t_un = combine_union(t3, t4)
    r_un = backtest_position_driven(t_un, px)
    print(f"V3+V4 UNION (V3 default; V4 fills flat gaps):")
    print(f"  Sharpe {r_un['sharpe']:+.3f}  Total {r_un['total_pct']:+.1f}%  MDD {r_un['mdd_pct']:+.2f}%  "
          f"L {r_un['n_long_bars']} S {r_un['n_short_bars']} chg {r_un['n_pos_changes']}\n")

    # Best
    best_name, best_r = max(
        [("V4", r4), ("V3", r3), ("AVG", r_avg), ("INT", r_int), ("UN", r_un)],
        key=lambda x: x[1]["sharpe"]
    )
    print(f"BEST: {best_name}  Sharpe {best_r['sharpe']:+.3f}")
