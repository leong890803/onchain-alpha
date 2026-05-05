"""E1 — Reconciliation: compare paper-trader executed PnL vs theoretical
backtest PnL on the same period.

Run after some paper trading days to verify executor matches expectation.
"""
from __future__ import annotations
import sys
from pathlib import Path
import json
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned
from v2.production.live_signal import compute_c3_signal
from v2.production.combined_strategy import backtest_position_driven, INITIAL

LIVE_DIR = ROOT / "live_state"
TRADES_FP = LIVE_DIR / "paper_trades.csv"


def main():
    if not TRADES_FP.exists():
        print("No paper trades yet; run paper_trader.py first.")
        return
    trades = pd.read_csv(TRADES_FP, parse_dates=["timestamp"])
    print(f"Paper trades: {len(trades)} executions")
    print(trades.tail(10))

    btc, onc = load_aligned("1D")
    sig = compute_c3_signal(onc, btc)

    # Theoretical paper-trade window
    if trades.empty:
        return
    first_signal = pd.to_datetime(trades["signal_date"]).min()
    last_signal = pd.to_datetime(trades["signal_date"]).max()
    sub = sig.loc[first_signal:last_signal]
    if len(sub) < 2:
        print("  not enough signal history yet")
        return

    bt_target = sub["target_executable"]
    bt_close = sub["close"]
    bt_res = backtest_position_driven(bt_target, bt_close, capital=INITIAL)
    print(f"\n[Theoretical backtest over paper window {first_signal.date()} -> {last_signal.date()}]")
    print(f"  Sharpe: {bt_res['sharpe']:+.3f}")
    print(f"  Total: {bt_res['total_pct']:+.2f}%")
    print(f"  MDD: {bt_res['mdd_pct']:+.2f}%")

    # Executed return
    last_capital = trades.iloc[-1]["capital_after"]
    last_qty = 0.0
    if "btc_qty" in trades.columns:
        # Last open trade qty (cumulative)
        opens = trades[trades["action"] == "OPEN"]
        closes = trades[trades["action"] == "CLOSE"]
        last_qty = opens["btc_qty"].sum() - closes["btc_qty"].sum() if len(closes) < len(opens) else 0
    last_price = sub["close"].iloc[-1]
    exec_eq = last_capital + last_qty * last_price
    exec_ret_pct = (exec_eq / INITIAL - 1) * 100
    print(f"\n[Executed paper-trade]")
    print(f"  Final equity: ${exec_eq:.2f}")
    print(f"  Total return: {exec_ret_pct:+.2f}%")
    drift = exec_ret_pct - bt_res["total_pct"]
    print(f"\n  Drift (executed - theoretical): {drift:+.2f}%")
    if abs(drift) > 5.0:
        print(f"  WARN: drift >5% — investigate execution slippage / fee accounting")
    else:
        print(f"  OK: drift within tolerance")


if __name__ == "__main__":
    main()
