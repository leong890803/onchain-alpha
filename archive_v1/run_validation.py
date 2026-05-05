"""Phase 4 — Run full 9-gate validation on best alpha version."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from factor_lab.data_loader import load_aligned
from factor_lab.factor_builder import build_factor_library
from alpha.signals import (v1_single_best, v2_icir_weighted, v3_pillar_count,
                            v4_regime_conditional, v5_ml_stacked)
from backtest.engine import backtest_target_position, metrics_from_result, INITIAL_BALANCE
from validation.framework import (is_oos_split, walk_forward, bootstrap_ci,
                                   monte_carlo_shuffle, evaluate_gates)

OUT_DIR = ROOT / "results"


def build_target(version: str, F: pd.DataFrame, btc, factor_meta: list,
                 K: int = 2, z_thr: float = 1.0) -> pd.Series:
    if version.startswith("v1"):
        best = factor_meta[0]
        return v1_single_best(F, best["factor"], best["ic_sign"],
                               z_long=-z_thr, z_short=z_thr)
    if version.startswith("v2"):
        specs = [(m["factor"], m["icir"], m["ic_sign"]) for m in factor_meta]
        return v2_icir_weighted(F, specs, z_thr=z_thr)
    if version.startswith("v3"):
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
        pillars_nonempty = {p: m for p, m in pillars.items() if m}
        return v3_pillar_count(F, pillars_nonempty,
                                K_long=K, K_short=K, z_thr=z_thr)
    if version.startswith("v4"):
        long_f = [(m["factor"], m["icir"], m["ic_sign"])
                  for m in factor_meta if m["ic_sign"] > 0][:5]
        short_f = [(m["factor"], m["icir"], m["ic_sign"])
                   for m in factor_meta if m["ic_sign"] < 0][:5]
        return v4_regime_conditional(F, factor_meta[0]["factor"],
                                      long_f, short_f, z_thr=z_thr)
    if version.startswith("v5"):
        names = [m["factor"] for m in factor_meta]
        return v5_ml_stacked(F, btc["close"], names,
                              forward_horizon_h=24, z_thr=z_thr)
    raise ValueError(version)


def bt_fn(target, btc):
    res = backtest_target_position(target, btc)
    return res


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="v3")
    parser.add_argument("--K", type=int, default=2)
    parser.add_argument("--z_thr", type=float, default=1.0)
    parser.add_argument("--label", default="best")
    args = parser.parse_args()

    print(f"Phase 4 — Validation: {args.version} K={args.K} z_thr={args.z_thr}")
    print("=" * 70)
    onc, btc = load_aligned()
    F = build_factor_library(onc, btc["close"])
    sel = json.loads((OUT_DIR / "phase2_selected_factors.json").read_text(encoding="utf-8"))
    factor_meta = sel["metadata"]

    target = build_target(args.version, F, btc, factor_meta,
                           K=args.K, z_thr=args.z_thr)

    print("\n[Full period]")
    full_res = bt_fn(target, btc)
    full_m = metrics_from_result(full_res)
    print(f"  Full: N {full_m['n_trades']}  Sharpe {full_m['sharpe']:+.3f}  "
          f"PnL {full_m['pnl_pct']:+.1f}%  DD {full_m['max_dd_pct']:.2f}%  "
          f"PF {full_m['pf']:.2f}")

    # Baseline = silent-bottom V3 reference. We don't reproduce it here, just
    # use its known Sharpe 3.42 as the "beat by +0.10" target.
    BASELINE_SHARPE = 3.42

    print("\n[IS/OOS 70/30]")
    io = is_oos_split(target, btc, bt_fn)
    is_m = metrics_from_result(io["is"])
    oos_m = metrics_from_result(io["oos"])
    print(f"  IS (...{io['split'].date()}): N {is_m['n_trades']}  "
          f"Sharpe {is_m['sharpe']:+.3f}  PnL {is_m['pnl_pct']:+.1f}%")
    print(f"  OOS({io['split'].date()}...): N {oos_m['n_trades']}  "
          f"Sharpe {oos_m['sharpe']:+.3f}  PnL {oos_m['pnl_pct']:+.1f}%")

    print("\n[Walk-Forward 5-fold]")
    wf = walk_forward(target, btc, bt_fn, n_folds=5)
    for r in wf:
        m = metrics_from_result(r["result"])
        r["result_metrics"] = m
        print(f"  fold {r['fold']} {r['test_start']} -> {r['test_end']}: "
              f"N {m['n_trades']}  Sharpe {m['sharpe']:+.3f}  "
              f"PnL {m['pnl_pct']:+.1f}%  DD {m['max_dd_pct']:.2f}%")
    wf_df = pd.DataFrame([{"fold": r["fold"], "test_start": r["test_start"],
                            "test_end": r["test_end"], **r["result_metrics"]}
                           for r in wf])
    wf_df.to_csv(OUT_DIR / f"phase4_{args.label}_walkforward.csv", index=False)

    print("\n[Bootstrap CI 1000x, 30d block]")
    ci = bootstrap_ci(full_res["equity"])
    if ci:
        sh = ci["sharpe"]; pn = ci["pnl"]; md = ci["mdd"]
        print(f"  Sharpe : mean {sh[0]:+.3f}  95% CI [{sh[1]:+.2f}, {sh[2]:+.2f}]  "
              f"P(>0)={sh[3]*100:.1f}%")
        print(f"  PnL %  : mean {pn[0]:+.1f}  95% CI [{pn[1]:+.1f}, {pn[2]:+.1f}]")
        print(f"  MDD %  : mean {md[0]:+.1f}  95% CI [{md[1]:+.1f}, {md[2]:+.1f}]")

    print("\n[Monte Carlo trade shuffle 1000x]")
    mc = monte_carlo_shuffle(full_res["trades"])
    if mc:
        md = mc["mdd_shuffle"]; pn = mc["pnl_shuffle"]
        print(f"  MDD shuffle    : mean {md[0]:.2f}  95% CI [{md[1]:.2f}, {md[2]:.2f}]")
        print(f"  PnL shuffle    : mean {pn[0]:.2f}  95% CI [{pn[1]:.2f}, {pn[2]:.2f}]")

    verdict = evaluate_gates(full_m, is_m, oos_m, wf, ci, mc,
                              baseline_sharpe=BASELINE_SHARPE,
                              delta_required=0.10,
                              sharpe_floor=1.5, pf_floor=1.4,
                              trade_floor=50)

    print("\n[VERDICT GATES]")
    for g, p in verdict["gates"].items():
        print(f"  {g:<22} : {'PASS' if p else 'FAIL'}")
    print(f"  alpha decay ratio  : {verdict['decay_ratio']:.2f}" if not np.isnan(verdict.get("decay_ratio", np.nan)) else "  alpha decay ratio  : nan")
    print(f"\nVERDICT: **{verdict['verdict']}**")

    # Write report
    rep = OUT_DIR / f"phase4_{args.label}_validation_report.md"
    lines = [f"# onchain-alpha Validation — {args.label}",
             f"\n## Setup",
             f"- Version: {args.version}, K={args.K}, z_thr={args.z_thr}",
             f"- Selected factors: {len(factor_meta)}",
             f"- Period: {btc.index[0].date()} -> {btc.index[-1].date()}",
             f"\n## Full-period",
             f"- Sharpe **{full_m['sharpe']:+.3f}**  PnL **{full_m['pnl_pct']:+.2f}%**  "
             f"DD **{full_m['max_dd_pct']:.2f}%**  N **{full_m['n_trades']}**  "
             f"PF **{full_m['pf']:.2f}**",
             f"- Baseline (silent-bottom V3 reference): Sharpe {BASELINE_SHARPE:+.3f}",
             f"- Delta Sharpe: **{full_m['sharpe'] - BASELINE_SHARPE:+.3f}**",
             "\n## IS/OOS",
             "| Slice | N | Sharpe | PnL | DD |",
             "|---|---|---|---|---|",
             f"| IS | {is_m['n_trades']} | {is_m['sharpe']:+.3f} | {is_m['pnl_pct']:+.1f}% | {is_m['max_dd_pct']:.2f}% |",
             f"| OOS | {oos_m['n_trades']} | {oos_m['sharpe']:+.3f} | {oos_m['pnl_pct']:+.1f}% | {oos_m['max_dd_pct']:.2f}% |",
             "\n## Walk-Forward",
             "| Fold | Period | N | Sharpe | PnL | DD |",
             "|---|---|---|---|---|---|"]
    for r in wf:
        m = r["result_metrics"]
        lines.append(f"| {r['fold']} | {r['test_start']} -> {r['test_end']} | "
                     f"{m['n_trades']} | {m['sharpe']:+.3f} | "
                     f"{m['pnl_pct']:+.1f}% | {m['max_dd_pct']:.2f}% |")
    if ci:
        sh, pn, md = ci["sharpe"], ci["pnl"], ci["mdd"]
        lines += ["\n## Bootstrap CI 1000x",
                  "| Metric | Mean | 95% CI |",
                  "|---|---|---|",
                  f"| Sharpe | {sh[0]:+.3f} | [{sh[1]:+.2f}, {sh[2]:+.2f}] |",
                  f"| PnL % | {pn[0]:+.2f} | [{pn[1]:+.2f}, {pn[2]:+.2f}] |",
                  f"| MDD % | {md[0]:+.2f} | [{md[1]:+.2f}, {md[2]:+.2f}] |",
                  f"- P(Sharpe > 0): **{sh[3]*100:.1f}%**"]
    if mc:
        md, pn = mc["mdd_shuffle"], mc["pnl_shuffle"]
        lines += ["\n## Monte Carlo 1000x",
                  "| Metric | Mean | 95% CI |",
                  "|---|---|---|",
                  f"| MDD shuffle % | {md[0]:.2f} | [{md[1]:.2f}, {md[2]:.2f}] |",
                  f"| PnL shuffle % | {pn[0]:.2f} | [{pn[1]:.2f}, {pn[2]:.2f}] |"]
    lines += ["\n## Gates"]
    for g, p in verdict["gates"].items():
        lines.append(f"- {g}: **{p}**")
    lines += [f"- alpha decay ratio: **{verdict['decay_ratio']:.2f}**" if not np.isnan(verdict.get("decay_ratio", np.nan)) else "- alpha decay ratio: nan",
              f"\n### **{verdict['verdict']}**"]
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
