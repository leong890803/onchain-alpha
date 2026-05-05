"""Phase 1 — Run Layer A diagnostics (IC/ICIR/decile/t-stat/regime)
across all factors × horizons. Produces ranked table for selection."""
from __future__ import annotations
import os
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from factor_lab.data_loader import load_aligned, METRIC_COLS
from factor_lab.factor_builder import build_factor_library

OUT_DIR = ROOT / "results"
OUT_DIR.mkdir(exist_ok=True)

HORIZONS_H = {"12h": 12, "24h": 24, "72h": 72, "168h": 168, "720h": 720}

IC_MIN = 0.05
ICIR_MIN = 0.30
SPREAD_MIN = 0.015
T_MIN = 2.0
GRADE_PASS = {"A_KEEP": 4, "B_FILTER": 2}


def fwd_log_return(close: pd.Series, h: int) -> pd.Series:
    return np.log(close.shift(-h) / close)


from scipy.stats import rankdata


def spearman_ic(x: np.ndarray, y: np.ndarray) -> float:
    """Vectorized Spearman correlation via scipy rankdata (fast)."""
    mask = np.isfinite(x) & np.isfinite(y)
    if mask.sum() < 50:
        return np.nan
    rx = rankdata(x[mask]).astype(float)
    ry = rankdata(y[mask]).astype(float)
    rx -= rx.mean()
    ry -= ry.mean()
    denom = np.sqrt((rx * rx).sum() * (ry * ry).sum())
    if denom == 0:
        return np.nan
    return float((rx * ry).sum() / denom)


def rolling_ic_panel(x: pd.Series, y: pd.Series, win_h: int, step_h: int) -> pd.Series:
    """Rolling IC using Pearson on rank-transformed series (Spearman approx).
    Use cumulative rank cache + chunked sampling."""
    aligned = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
    n = len(aligned)
    if n < win_h * 2:
        return pd.Series(dtype=float)
    rx_full = aligned["x"].rank().values.astype(float)
    ry_full = aligned["y"].rank().values.astype(float)
    icr = []
    for i in range(win_h, n, step_h):
        rx = rx_full[i - win_h:i]
        ry = ry_full[i - win_h:i]
        rxc = rx - rx.mean()
        ryc = ry - ry.mean()
        denom = np.sqrt((rxc * rxc).sum() * (ryc * ryc).sum())
        if denom == 0:
            continue
        icr.append((rxc * ryc).sum() / denom)
    return pd.Series(icr)


def decile_spread(x: np.ndarray, y: np.ndarray) -> float:
    mask = np.isfinite(x) & np.isfinite(y)
    if mask.sum() < 200:
        return np.nan
    xv = x[mask]
    yv = y[mask]
    try:
        deciles = pd.qcut(xv, 10, labels=False, duplicates="drop")
    except Exception:
        return np.nan
    if len(np.unique(deciles)) < 5:
        return np.nan
    df = pd.DataFrame({"d": deciles, "y": yv})
    g = df.groupby("d")["y"].mean()
    return float(g.iloc[-1] - g.iloc[0])


def regime_stability(x: pd.Series, y: pd.Series, btc_close: pd.Series) -> str:
    sma200 = btc_close.rolling(200 * 24).mean()
    ret_30d = btc_close.pct_change(30 * 24)
    bull = (btc_close > sma200) & (ret_30d > 0.05)
    bear = (btc_close < sma200) & (ret_30d < -0.05)
    chop = (~bull) & (~bear)
    signs = []
    for mask in [bull, bear, chop]:
        ic = spearman_ic(x[mask].values, y[mask].values)
        signs.append(0 if pd.isna(ic) else (1 if ic > 0 else -1))
    if signs.count(0) >= 2:
        return "UNSTABLE"
    nz = [s for s in signs if s != 0]
    return "STABLE" if all(s == nz[0] for s in nz) else "UNSTABLE"


def grade_factor(factor: pd.Series, btc_close: pd.Series, name: str) -> list:
    rows = []
    for hl, hh in HORIZONS_H.items():
        y = fwd_log_return(btc_close, hh)
        ic = spearman_ic(factor.values, y.values)
        n_valid = int((np.isfinite(factor) & np.isfinite(y)).sum())
        t = ic * np.sqrt(n_valid) if pd.notna(ic) else np.nan
        # rolling ICIR — sample weekly for speed (~330 windows over 6yr)
        win = 90 * 24
        ic_roll = rolling_ic_panel(factor, y, win, step_h=24 * 7)
        icir = ic_roll.mean() / (ic_roll.std() + 1e-12) if len(ic_roll) > 5 else np.nan
        spread = decile_spread(factor.values, y.values)
        regime = regime_stability(factor, y, btc_close)
        passed = sum([
            abs(ic) > IC_MIN if pd.notna(ic) else 0,
            abs(icir) > ICIR_MIN if pd.notna(icir) else 0,
            abs(spread) > SPREAD_MIN if pd.notna(spread) else 0,
            abs(t) > T_MIN if pd.notna(t) else 0,
            regime == "STABLE",
        ])
        if passed >= GRADE_PASS["A_KEEP"]:
            grade = "A_KEEP"
        elif passed >= GRADE_PASS["B_FILTER"]:
            grade = "B_FILTER"
        else:
            grade = "C_REJECT"
        rows.append({
            "factor": name, "horizon": hl,
            "ic": ic, "icir": icir, "decile_spread": spread,
            "t_stat": t, "regime": regime,
            "n": n_valid, "passed": passed, "grade": grade,
        })
    return rows


def main():
    print("Phase 1 — onchain-alpha factor diagnostics")
    print("=" * 70)
    print("Loading data ...")
    onc, btc = load_aligned()
    print(f"  on-chain {onc.shape}  btc {btc.shape}")

    print("Building factor library ...")
    t0 = time.time()
    F = build_factor_library(onc, btc["close"])
    print(f"  {F.shape[1]} factors built in {time.time()-t0:.1f}s")

    print(f"\nDiagnosing {F.shape[1]} factors x {len(HORIZONS_H)} horizons "
          f"= {F.shape[1] * len(HORIZONS_H)} (factor, horizon) cells ...")
    t0 = time.time()
    rows = []
    for i, fac in enumerate(F.columns):
        rows.extend(grade_factor(F[fac], btc["close"], fac))
        if (i + 1) % 50 == 0:
            elapsed = time.time() - t0
            rate = (i + 1) / elapsed
            eta = (F.shape[1] - i - 1) / rate
            print(f"  {i+1:>4}/{F.shape[1]}  rate {rate:.1f} fac/s  ETA {eta:.0f}s")
    res = pd.DataFrame(rows)
    res.to_csv(OUT_DIR / "phase1_diagnostics_table.csv", index=False)
    print(f"\nSaved table: {OUT_DIR / 'phase1_diagnostics_table.csv'}")

    # Best-horizon-per-factor summary
    sub = res.dropna(subset=["ic"]).copy()
    sub["abs_ic"] = sub["ic"].abs()
    best = sub.sort_values("abs_ic", ascending=False).groupby("factor").head(1)
    best = best.sort_values("abs_ic", ascending=False)
    best.to_csv(OUT_DIR / "phase1_best_per_factor.csv", index=False)

    a_keep = best[best["grade"] == "A_KEEP"]
    b_filter = best[best["grade"] == "B_FILTER"]
    c_reject = best[best["grade"] == "C_REJECT"]
    print(f"\nGrade summary at best horizon per factor:")
    print(f"  A_KEEP   : {len(a_keep):>4} ({len(a_keep)/len(best)*100:.1f}%)")
    print(f"  B_FILTER : {len(b_filter):>4}")
    print(f"  C_REJECT : {len(c_reject):>4}")
    print(f"\nTop 30 A_KEEP factors by |IC|:")
    print(a_keep.head(30)[["factor", "horizon", "ic", "icir", "t_stat", "regime"]]
          .to_string(index=False))

    # Markdown report
    out_md = OUT_DIR / "phase1_diagnostics_report.md"
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("# Phase 1 Diagnostics — onchain-alpha\n\n")
        f.write(f"- Total factors: {F.shape[1]}\n")
        f.write(f"- Horizons tested: {list(HORIZONS_H.keys())}\n")
        f.write(f"- Period: {onc.index[0]} -> {onc.index[-1]}\n")
        f.write(f"- A_KEEP: {len(a_keep)} | B_FILTER: {len(b_filter)} | C_REJECT: {len(c_reject)}\n\n")
        f.write("## Top 30 A_KEEP factors\n\n")
        f.write("| Factor | H | IC | ICIR | t | Regime |\n")
        f.write("|---|---|---|---|---|---|\n")
        for _, r in a_keep.head(30).iterrows():
            f.write(f"| {r['factor']} | {r['horizon']} | {r['ic']:+.3f} | "
                    f"{r['icir']:+.3f} | {r['t_stat']:+.1f} | {r['regime']} |\n")
        if len(a_keep) > 30:
            f.write(f"\n... {len(a_keep) - 30} more A_KEEP factors in CSV.\n")
    print(f"\nReport: {out_md}")


if __name__ == "__main__":
    main()
