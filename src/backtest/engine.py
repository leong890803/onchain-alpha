"""Standalone position-driven backtester.

Input: target position series (-1, 0, +1) over time, BTC OHLCV.
Output: trades + equity curve + metrics.

Realistic costs: 0.04% commission + 0.02% slippage per side.
Position sizing: fixed 20% of equity. Max 1 concurrent position
(swap on direction change).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

INITIAL_BALANCE = 10_000.0
POSITION_PCT = 0.20  # 20% of equity per trade
COMMISSION_PCT = 0.0004
SLIPPAGE_PCT = 0.0002


def backtest_target_position(target: pd.Series, btc: pd.DataFrame,
                              max_hold_h: int = 168,
                              stop_atr: float = 2.0,
                              tp_atr: float = 3.0,
                              min_hold_h: int = 4) -> dict:
    """min_hold_h: minimum bars before any TARGET_FLIP exit. Prevents
    rapid flip-flop trades that bleed fees. Stop/TP/time still apply."""
    """Position-driven backtest.

    Rules:
      - When target changes from 0 -> +1: open long at next-bar open.
      - When target changes from 0 -> -1: open short at next-bar open.
      - When target changes from +1 -> 0: close long at next-bar open.
      - When target changes from -1 -> 0: close short at next-bar open.
      - When target changes direction (-1 <-> +1): close current, open new.
      - Stop loss: -stop_atr × ATR(14)
      - Take profit: +tp_atr × ATR(14)
      - Time stop: max_hold_h bars
    """
    df = btc.copy()
    # Compute ATR
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - df["close"].shift(1)).abs(),
        (df["low"] - df["close"].shift(1)).abs(),
    ], axis=1).max(axis=1)
    df["atr"] = tr.rolling(14).mean()
    df["target"] = target.reindex(df.index).fillna(0).astype(int)

    # Trade state
    in_pos = 0  # 0 = flat, 1 = long, -1 = short
    entry_idx = None
    entry_px = 0.0
    entry_atr = 0.0
    bal = INITIAL_BALANCE
    trades = []
    equity = []

    arr = df[["open", "high", "low", "close", "atr", "target"]].values
    idx = df.index
    n = len(arr)
    prev_target = 0

    for i in range(1, n):
        o, h, l, c, atr, target_t = arr[i]
        if np.isnan(atr) or atr <= 0:
            equity.append((idx[i], bal))
            continue

        # Check exit conditions for current position
        if in_pos != 0:
            bars_held = i - entry_idx
            exit_reason = None
            exit_px = None
            if in_pos == 1:
                if l <= entry_px - stop_atr * entry_atr:
                    exit_px = max(o, entry_px - stop_atr * entry_atr) * (1 - SLIPPAGE_PCT)
                    exit_reason = "STOP_LOSS"
                elif h >= entry_px + tp_atr * entry_atr:
                    exit_px = min(o, entry_px + tp_atr * entry_atr) * (1 - SLIPPAGE_PCT)
                    exit_reason = "TAKE_PROFIT"
                elif bars_held >= max_hold_h:
                    exit_px = c * (1 - SLIPPAGE_PCT)
                    exit_reason = "TIME_STOP"
                elif target_t != 1 and bars_held >= min_hold_h:
                    exit_px = c * (1 - SLIPPAGE_PCT)
                    exit_reason = "TARGET_FLIP"
            else:  # short
                if h >= entry_px + stop_atr * entry_atr:
                    exit_px = min(o, entry_px + stop_atr * entry_atr) * (1 + SLIPPAGE_PCT)
                    exit_reason = "STOP_LOSS"
                elif l <= entry_px - tp_atr * entry_atr:
                    exit_px = max(o, entry_px - tp_atr * entry_atr) * (1 + SLIPPAGE_PCT)
                    exit_reason = "TAKE_PROFIT"
                elif bars_held >= max_hold_h:
                    exit_px = c * (1 + SLIPPAGE_PCT)
                    exit_reason = "TIME_STOP"
                elif target_t != -1 and bars_held >= min_hold_h:
                    exit_px = c * (1 + SLIPPAGE_PCT)
                    exit_reason = "TARGET_FLIP"

            if exit_reason is not None:
                size_usd = bal * POSITION_PCT
                if in_pos == 1:
                    pnl_pct = (exit_px - entry_px) / entry_px
                else:
                    pnl_pct = (entry_px - exit_px) / entry_px
                pnl_pct -= 2 * COMMISSION_PCT  # entry + exit commission
                pnl_usd = size_usd * pnl_pct
                bal += pnl_usd
                trades.append({
                    "entry_time": idx[entry_idx], "exit_time": idx[i],
                    "side": "long" if in_pos == 1 else "short",
                    "entry_price": entry_px, "exit_price": exit_px,
                    "size_usd": size_usd, "pnl_pct": pnl_pct * 100,
                    "pnl_usd": pnl_usd, "exit_reason": exit_reason,
                    "duration_h": i - entry_idx, "balance": bal,
                })
                in_pos = 0
                entry_idx = None

        # Check entry condition (after potential exit)
        if in_pos == 0 and target_t != 0 and bal > 100:
            in_pos = int(target_t)
            entry_idx = i
            entry_px = o * (1 + SLIPPAGE_PCT) if in_pos == 1 else o * (1 - SLIPPAGE_PCT)
            entry_atr = atr

        # Track unrealized equity
        if in_pos != 0:
            size_usd = bal * POSITION_PCT
            if in_pos == 1:
                unreal = size_usd * (c - entry_px) / entry_px
            else:
                unreal = size_usd * (entry_px - c) / entry_px
            equity.append((idx[i], bal + unreal))
        else:
            equity.append((idx[i], bal))

        prev_target = target_t

    # Force-close at end
    if in_pos != 0:
        c = arr[-1, 3]
        size_usd = bal * POSITION_PCT
        exit_px = c * (1 - SLIPPAGE_PCT) if in_pos == 1 else c * (1 + SLIPPAGE_PCT)
        if in_pos == 1:
            pnl_pct = (exit_px - entry_px) / entry_px
        else:
            pnl_pct = (entry_px - exit_px) / entry_px
        pnl_pct -= 2 * COMMISSION_PCT
        pnl_usd = size_usd * pnl_pct
        bal += pnl_usd
        trades.append({
            "entry_time": idx[entry_idx], "exit_time": idx[-1],
            "side": "long" if in_pos == 1 else "short",
            "entry_price": entry_px, "exit_price": exit_px,
            "size_usd": size_usd, "pnl_pct": pnl_pct * 100,
            "pnl_usd": pnl_usd, "exit_reason": "END_OF_DATA",
            "duration_h": len(arr) - 1 - entry_idx, "balance": bal,
        })

    trades_df = pd.DataFrame(trades)
    equity_df = pd.DataFrame(equity, columns=["timestamp", "equity"]).set_index("timestamp")
    return {"trades": trades_df, "equity": equity_df, "final_balance": bal}


def metrics_from_result(result: dict, balance: float = INITIAL_BALANCE) -> dict:
    trades = result["trades"]
    equity = result["equity"]
    if trades.empty:
        return {"n_trades": 0, "sharpe": 0, "pnl_pct": 0, "max_dd_pct": 0,
                "win_rate": 0, "pf": 0, "avg_dur_h": 0}
    n = len(trades)
    pnl_pct = (result["final_balance"] / balance - 1) * 100
    wins = (trades["pnl_usd"] > 0).sum()
    wr = wins / n * 100
    gp = trades.loc[trades["pnl_usd"] > 0, "pnl_usd"].sum()
    gl = abs(trades.loc[trades["pnl_usd"] < 0, "pnl_usd"].sum())
    pf = gp / gl if gl > 0 else float("inf")
    if equity.empty:
        max_dd_pct = 0
        sh = 0
    else:
        eq = equity["equity"]
        rm = eq.cummax()
        max_dd_pct = float(((rm - eq) / rm).max() * 100)
        rets = eq.pct_change().dropna()
        if rets.std() > 0:
            bars_yr = 365 * 24
            sh = float(rets.mean() / rets.std() * np.sqrt(bars_yr))
        else:
            sh = 0
    avg_dur = float(trades["duration_h"].mean())
    return {"n_trades": n, "sharpe": sh, "pnl_pct": pnl_pct,
            "max_dd_pct": max_dd_pct, "win_rate": wr, "pf": pf,
            "avg_dur_h": avg_dur}
