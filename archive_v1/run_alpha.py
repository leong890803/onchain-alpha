"""Phase 3 — Run V1/V2/V3/V4/V5 alpha versions with sweep."""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from factor_lab.data_loader import load_aligned
from factor_lab.factor_builder import build_factor_library
from alpha.signals import (v1_single_best, v2_icir_weighted,
                            v3_pillar_count, v4_regime_conditional,
                            v5_ml_stacked)
from backtest.engine import backtest_target_position, metrics_from_result

OUT_DIR = ROOT / "results"


def run_version(name: str, target: pd.Series, btc: pd.DataFrame,
                max_hold_h: int = 168, stop_atr: float = 2.0,
                tp_atr: float = 3.0):
    res = backtest_target_position(target, btc, max_hold_h=max_hold_h,
                                   stop_atr=stop_atr, tp_atr=tp_atr)
    m = metrics_from_result(res)
    print(f"  {name:<30} N {m['n_trades']:>4}  Sharpe {m['sharpe']:+.3f}  "
          f"PnL {m['pnl_pct']:+8.1f}%  DD {m['max_dd_pct']:.2f}%  "
          f"WR {m['win_rate']:.1f}%  PF {m['pf']:.2f}")
    return m, res


def main():
    print("Phase 3 — onchain-alpha backtests")
    print("=" * 70)
    onc, btc = load_aligned()
    print(f"Data: {onc.shape}  {onc.index[0]} -> {onc.index[-1]}")

    print("Building factor library ...")
    F = build_factor_library(onc, btc["close"])

    # Load selected factors
    sel_path = OUT_DIR / "phase2_selected_factors.json"
    if not sel_path.exists():
        print(f"ERROR: {sel_path} not found. Run Phase 2 first.")
        return
    with open(sel_path, encoding="utf-8") as f:
        sel = json.load(f)
    factors_meta = sel["metadata"]
    factor_names = [m["factor"] for m in factors_meta]
    print(f"Selected: {len(factor_names)} factors\n")

    rows = []

    # V1 — single best
    print("[V1 single best factor]")
    best = factors_meta[0]
    for z_thr in [1.0, 1.5, 2.0]:
        target = v1_single_best(F, best["factor"], best["ic_sign"],
                                 z_long=-z_thr, z_short=z_thr)
        n_long = (target == 1).sum()
        n_short = (target == -1).sum()
        m, res = run_version(f"v1_z{z_thr}", target, btc)
        rows.append({"version": f"v1_z{z_thr}", **m,
                     "n_long_signals": int(n_long), "n_short_signals": int(n_short)})

    # V2 — ICIR-weighted ensemble
    print("\n[V2 ICIR-weighted]")
    specs = [(m["factor"], m["icir"], m["ic_sign"]) for m in factors_meta]
    for z_thr in [1.0, 1.5, 2.0]:
        target = v2_icir_weighted(F, specs, z_thr=z_thr)
        m, res = run_version(f"v2_z{z_thr}", target, btc)
        rows.append({"version": f"v2_z{z_thr}", **m})

    # V3 — pillar count (5-pillar with our metadata-derived assignment)
    print("\n[V3 pillar count]")
    # Auto-assign factors to pillars by metric prefix
    pillar_map = {
        "Valuation": ["mvrv", "realized", "reserve_risk"],
        "PnL": ["sopr", "nupl"],
        "Holder": ["lth", "sth", "cdd"],
        "Liquidity": ["ssr", "exchange"],
        "Leverage": ["perp_open", "oi"],
    }
    pillars = {p: [] for p in pillar_map}
    for m in factors_meta:
        fname = m["factor"]
        for pillar, keywords in pillar_map.items():
            if any(k in fname.lower() for k in keywords):
                # Determine bullish/bearish based on IC sign
                # +IC → bullish factor (high → up), -IC → bearish (high → down)
                pillars[pillar].append((fname, m["ic_sign"], "bullish"))
                pillars[pillar].append((fname, m["ic_sign"], "bearish"))
                break
    pillars_nonempty = {p: m for p, m in pillars.items() if m}
    print(f"  Pillars: {[(p, len(m)) for p, m in pillars_nonempty.items()]}")
    for K in [1, 2, 3]:
        for z_thr in [1.0, 1.5]:
            target = v3_pillar_count(F, pillars_nonempty,
                                      K_long=K, K_short=K, z_thr=z_thr)
            m, res = run_version(f"v3_K{K}_z{z_thr}", target, btc)
            rows.append({"version": f"v3_K{K}_z{z_thr}", **m})

    # V4 — regime conditional
    print("\n[V4 regime conditional]")
    # Use highest-ICIR factor as regime; long/short factors split by IC sign
    long_factors = [(m["factor"], m["icir"], m["ic_sign"])
                    for m in factors_meta if m["ic_sign"] > 0][:5]
    short_factors = [(m["factor"], m["icir"], m["ic_sign"])
                     for m in factors_meta if m["ic_sign"] < 0][:5]
    if long_factors and short_factors:
        regime_factor = factors_meta[0]["factor"]
        for z_thr in [1.0, 1.5]:
            target = v4_regime_conditional(F, regime_factor,
                                            long_factors, short_factors,
                                            z_thr=z_thr)
            m, res = run_version(f"v4_z{z_thr}", target, btc)
            rows.append({"version": f"v4_z{z_thr}", **m})
    else:
        print("  Skip — need both +IC and -IC factors")

    # V5 — ML stacked
    print("\n[V5 ML stacked]")
    try:
        for z_thr in [0.5, 1.0]:
            target = v5_ml_stacked(F, btc["close"], factor_names,
                                    forward_horizon_h=24, z_thr=z_thr)
            m, res = run_version(f"v5_z{z_thr}_h24", target, btc)
            rows.append({"version": f"v5_z{z_thr}_h24", **m})
    except Exception as e:
        print(f"  ERR: {e}")

    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "phase3_backtest_summary.csv", index=False)
    print(f"\nBest by Sharpe:")
    valid = df[df["n_trades"] >= 50].sort_values("sharpe", ascending=False).head(5)
    if not valid.empty:
        print(valid[["version", "n_trades", "sharpe", "pnl_pct",
                     "max_dd_pct", "win_rate", "pf"]].to_string(index=False))
    else:
        print(df.sort_values("sharpe", ascending=False).head(5)[
            ["version", "n_trades", "sharpe", "pnl_pct"]
        ].to_string(index=False))


if __name__ == "__main__":
    main()
