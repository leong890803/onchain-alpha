"""E1 — Live signal generator for C3 Tuned strategy.

Computes the C3 Tuned target position {-1, 0, +1} for the latest available
date, given BTC OHLCV + on-chain CSVs (daily-shifted +24h on NUPL/LTH/STH).

Designed for daily call from a scheduler (cron). No strategy parameters
hardcoded outside the C3_PARAMS dict so user can tune.
"""
from __future__ import annotations
import sys
from pathlib import Path
import json
import numpy as np
import pandas as pd
from datetime import datetime

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned

# ============================================================
# Frozen production parameters (from C3 Tuned 9/9 gates ADOPT)
# ============================================================

C3_PARAMS = {
    "vol_win": 60,         # realized-vol rolling window
    "rank_win": 180,       # vol percentile rank window
    "vol_low_thr": 0.33,   # LOW regime if vol pctl < 0.33
    "vol_high_thr": 0.67,  # HIGH regime if vol pctl > 0.67
    "lth_z_win": 180,      # LTH z-score rolling window
    "lth_z_thr": 1.0,      # signal threshold
}


def compute_c3_signal(onc: pd.DataFrame, btc: pd.DataFrame,
                       params: dict = C3_PARAMS) -> pd.DataFrame:
    """Return DataFrame with regime, lth_z, and target columns indexed by date."""
    rets = btc["close"].pct_change()
    vol = rets.rolling(params["vol_win"]).std() * np.sqrt(365)
    vol_pct = vol.rolling(params["rank_win"],
                          min_periods=int(params["rank_win"] * 0.3)).rank(pct=True)
    regime = pd.Series("MID", index=btc.index)
    regime[vol_pct < params["vol_low_thr"]] = "LOW"
    regime[vol_pct > params["vol_high_thr"]] = "HIGH"

    lth = onc["btc_lth_supply"]
    lth_mu = lth.rolling(params["lth_z_win"]).mean()
    lth_sd = lth.rolling(params["lth_z_win"]).std()
    lth_z = (lth - lth_mu) / (lth_sd + 1e-12)

    target = pd.Series(0, index=btc.index, dtype=int)
    z_thr = params["lth_z_thr"]
    target[(regime != "HIGH") & (lth_z > z_thr)] = 1
    target[(regime != "HIGH") & (lth_z < -z_thr)] = -1
    target[(regime == "HIGH") & (lth_z > z_thr)] = -1
    target[(regime == "HIGH") & (lth_z < -z_thr)] = 1
    # Apply +1d execution lag (signal at t executes at t+1 open)
    target_executable = target.shift(1).fillna(0).astype(int)

    return pd.DataFrame({
        "close": btc["close"],
        "vol_pct": vol_pct,
        "regime": regime,
        "lth": lth,
        "lth_z": lth_z,
        "target_raw": target,
        "target_executable": target_executable,
    })


def get_latest_signal() -> dict:
    """Return signal for the most recent available date."""
    btc, onc = load_aligned("1D")
    sig = compute_c3_signal(onc, btc)
    last_date = sig.index[-1]
    last = sig.loc[last_date]
    return {
        "date": last_date.strftime("%Y-%m-%d"),
        "btc_close": float(last["close"]),
        "vol_pct": float(last["vol_pct"]) if pd.notna(last["vol_pct"]) else None,
        "regime": str(last["regime"]),
        "lth_supply": float(last["lth"]) if pd.notna(last["lth"]) else None,
        "lth_z": float(last["lth_z"]) if pd.notna(last["lth_z"]) else None,
        "target_executable": int(last["target_executable"]),
        "target_raw_today": int(last["target_raw"]),
        "params": C3_PARAMS,
    }


if __name__ == "__main__":
    sig = get_latest_signal()
    print(json.dumps(sig, indent=2))
