"""Phase 2 — Factor selection + cross-correlation orthogonalization."""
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

OUT_DIR = ROOT / "results"


def select_factors(diag_csv: str = None,
                   icir_min: float = 0.5,
                   t_min: float = 3.0,
                   require_stable: bool = True,
                   max_factors: int = 12,
                   max_correlation: float = 0.6) -> dict:
    if diag_csv is None:
        diag_csv = OUT_DIR / "phase1_diagnostics_table.csv"
    res = pd.read_csv(diag_csv)

    # Step 1 — apply quality filters
    sub = res.copy()
    sub = sub[sub["icir"].abs() >= icir_min]
    sub = sub[sub["t_stat"].abs() >= t_min]
    if require_stable:
        sub = sub[sub["regime"] == "STABLE"]
    sub = sub.dropna(subset=["ic", "icir"])
    sub["abs_ic"] = sub["ic"].abs()
    print(f"After quality filter: {len(sub)} (factor, horizon) cells, "
          f"{sub['factor'].nunique()} unique factors")

    # Best horizon per factor
    sub = sub.sort_values("abs_ic", ascending=False)
    best = sub.groupby("factor").head(1).sort_values("abs_ic", ascending=False)
    print(f"Best-horizon-per-factor candidates: {len(best)}")

    if best.empty:
        return {"selected": [], "metadata": []}

    # Step 2 — cross-correlation orthogonalization
    onc, btc = load_aligned()
    F = build_factor_library(onc, btc["close"])
    cand_names = best["factor"].tolist()
    F_cand = F[cand_names].dropna(how="all")
    corr = F_cand.corr().abs()

    # Step 2.5 — pre-pass: limit max factors per source metric (diversity)
    METRIC_PREFIXES = [
        "btc_mvrv_z_score", "btc_sopr_adjusted",
        "btc_realized_cap_usd", "btc_realized_price_usd",
        "btc_exchange_netflow", "btc_cdd",
        "btc_reserve_risk", "btc_ssr",
        "btc_perp_open_interest_usd", "btc_nupl_account_based",
        "btc_lth_supply", "btc_sth_supply",
    ]
    MAX_PER_METRIC = 2

    def metric_of(fac: str) -> str:
        for p in METRIC_PREFIXES:
            if fac.startswith(p):
                return p
        return "cross"

    selected = []
    metadata = []
    metric_counts = {}
    for _, row in best.iterrows():
        fac = row["factor"]
        m = metric_of(fac)
        # Per-metric cap (cross-metric ratios are exempt)
        if m != "cross" and metric_counts.get(m, 0) >= MAX_PER_METRIC:
            continue
        # Cross-correlation gate
        if any(corr.loc[fac, sel] > max_correlation for sel in selected):
            continue
        selected.append(fac)
        metric_counts[m] = metric_counts.get(m, 0) + 1
        metadata.append({
            "factor": fac, "horizon": row["horizon"],
            "ic": row["ic"], "icir": row["icir"],
            "t_stat": row["t_stat"], "regime": row["regime"],
            "ic_sign": int(np.sign(row["ic"])),
            "metric": m,
        })
        if len(selected) >= max_factors:
            break

    return {"selected": selected, "metadata": metadata,
            "correlation_matrix": corr.loc[selected, selected].to_dict()}


def main():
    sel = select_factors()
    out_json = OUT_DIR / "phase2_selected_factors.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(sel, f, indent=2, default=str)
    print(f"\nSelected {len(sel['selected'])} factors:")
    for m in sel["metadata"]:
        print(f"  {m['factor']:<60} h={m['horizon']:<6} "
              f"IC={m['ic']:+.3f} ICIR={m['icir']:+.2f} sign={m['ic_sign']:+d}")
    print(f"\nSaved: {out_json}")


if __name__ == "__main__":
    main()
