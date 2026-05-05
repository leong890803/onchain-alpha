"""E1 — Paper trading engine for C3 Tuned.

Reads latest signal, compares to current paper position, executes trades.
State persisted to JSON; trades to CSV. Designed for daily cron call.

Usage:
    python paper_trader.py              # daily run
    python paper_trader.py --status     # print current state
    python paper_trader.py --reset      # reset state (DESTRUCTIVE)
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.production.live_signal import get_latest_signal

STATE_DIR = ROOT / "live_state"
STATE_DIR.mkdir(exist_ok=True)
STATE_FP = STATE_DIR / "paper_state.json"
TRADES_FP = STATE_DIR / "paper_trades.csv"
LOG_FP = STATE_DIR / "paper_log.txt"

INITIAL_CAPITAL = 10_000.0
POSITION_PCT = 1.0   # full position at +1 / -1 (no leverage)
COMMISSION_PCT = 0.0004
SLIPPAGE_PCT = 0.0002


def load_state() -> dict:
    if STATE_FP.exists():
        return json.loads(STATE_FP.read_text(encoding="utf-8"))
    # Initial state
    return {
        "capital": INITIAL_CAPITAL,
        "btc_qty": 0.0,
        "current_target": 0,    # -1, 0, +1
        "last_signal_date": None,
        "last_run": None,
    }


def save_state(state: dict):
    STATE_FP.write_text(json.dumps(state, indent=2), encoding="utf-8")


def log(msg: str):
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FP, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def append_trade(row: dict):
    import pandas as pd
    df = pd.DataFrame([row])
    if TRADES_FP.exists():
        df.to_csv(TRADES_FP, mode="a", header=False, index=False)
    else:
        df.to_csv(TRADES_FP, index=False)


def equity_value(state: dict, btc_price: float) -> float:
    return state["capital"] + state["btc_qty"] * btc_price


def execute_target_change(state: dict, new_target: int, btc_price: float, signal_date: str):
    """Move from current_target to new_target. Apply commission + slippage."""
    cur = state["current_target"]
    if cur == new_target:
        return state
    eq_before = equity_value(state, btc_price)

    # Close current position (if any)
    if cur != 0 and state["btc_qty"] != 0:
        if cur == 1:
            exit_px = btc_price * (1 - SLIPPAGE_PCT)
        else:
            exit_px = btc_price * (1 + SLIPPAGE_PCT)
        proceeds = state["btc_qty"] * exit_px
        comm = abs(proceeds) * COMMISSION_PCT
        state["capital"] += proceeds - comm
        log(f"  CLOSE  side={'long' if cur==1 else 'short'}  btc_qty={state['btc_qty']:+.6f}  "
            f"exit_px=${exit_px:.2f}  comm=${comm:.2f}  capital=${state['capital']:.2f}")
        append_trade({
            "timestamp": datetime.utcnow().isoformat(),
            "signal_date": signal_date,
            "action": "CLOSE", "side": "long" if cur == 1 else "short",
            "btc_qty": state["btc_qty"], "price": exit_px,
            "commission": comm, "capital_after": state["capital"],
        })
        state["btc_qty"] = 0.0

    # Open new position (if any)
    if new_target != 0:
        if new_target == 1:
            entry_px = btc_price * (1 + SLIPPAGE_PCT)
        else:
            entry_px = btc_price * (1 - SLIPPAGE_PCT)
        usd = state["capital"] * POSITION_PCT
        if usd < 100:
            log("  WARN: capital too low for new position")
        else:
            qty = usd / entry_px * (1 if new_target == 1 else -1)
            comm = usd * COMMISSION_PCT
            state["capital"] -= comm
            state["btc_qty"] = qty
            log(f"  OPEN   side={'long' if new_target==1 else 'short'}  btc_qty={qty:+.6f}  "
                f"entry_px=${entry_px:.2f}  notional=${usd:.2f}  comm=${comm:.2f}")
            append_trade({
                "timestamp": datetime.utcnow().isoformat(),
                "signal_date": signal_date,
                "action": "OPEN", "side": "long" if new_target == 1 else "short",
                "btc_qty": qty, "price": entry_px,
                "commission": comm, "capital_after": state["capital"],
            })

    state["current_target"] = new_target
    return state


def daily_run() -> dict:
    sig = get_latest_signal()
    state = load_state()
    log(f"--- daily run ---")
    log(f"  signal date: {sig['date']}, regime: {sig['regime']}, "
        f"lth_z: {sig['lth_z']:+.3f}, target: {sig['target_executable']:+d}")
    log(f"  current state: target={state['current_target']:+d}, "
        f"btc_qty={state['btc_qty']:+.6f}, capital=${state['capital']:.2f}")

    new_target = sig["target_executable"]
    btc_price = sig["btc_close"]

    if state["last_signal_date"] == sig["date"]:
        log("  same signal date as last run - skip execution")
    else:
        state = execute_target_change(state, new_target, btc_price, sig["date"])
        state["last_signal_date"] = sig["date"]

    state["last_run"] = datetime.utcnow().isoformat()
    save_state(state)

    eq = equity_value(state, btc_price)
    log(f"  equity now: ${eq:.2f}  (capital ${state['capital']:.2f} + btc_qty * ${btc_price:.2f})")
    return {"signal": sig, "state": state, "equity": eq}


def status():
    state = load_state()
    sig = get_latest_signal()
    eq = equity_value(state, sig["btc_close"])
    print(json.dumps({
        "state": state,
        "latest_signal": sig,
        "current_equity": eq,
        "pct_return": (eq / INITIAL_CAPITAL - 1) * 100,
    }, indent=2))


def reset():
    if STATE_FP.exists():
        STATE_FP.unlink()
    if TRADES_FP.exists():
        TRADES_FP.unlink()
    log("State reset.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    if args.status:
        status()
    elif args.reset:
        reset()
    else:
        daily_run()


if __name__ == "__main__":
    main()
