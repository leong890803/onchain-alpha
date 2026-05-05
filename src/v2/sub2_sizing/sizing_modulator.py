"""Sub 2 — Position sizing modulator (NOT entry trigger).

Hypothesis: on-chain signals are too weak to time entries, but strong enough
to scale position size on entries provided by another mechanism.

Base strategy: monthly-DCA into BTC (deterministic, no on-chain signal)
On-chain modulator: scales the size of each monthly purchase based on factor state

Versions:
  V2a — LINEAR: size = base * (1 - alpha * MVRV_Z_norm)  (continuous)
  V2b — QUINTILE: 5 buckets on MVRV-Z; sizes [1.5, 1.2, 1.0, 0.7, 0.4]
  V2c — VOLTARGET: size = target_vol / realized_vol, with on-chain regime override

Validation:
  - Gate B: vs random size modulator at same monthly cadence (size shuffled)
  - Gate C: vs constant-size buy-and-hold + monthly DCA
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from v2.common.data import load_aligned
from v2.common.benchmarks import buy_and_hold_metrics, random_control_z

OUT_DIR = ROOT / "results" / "sub2"
OUT_DIR.mkdir(parents=True, exist_ok=True)

INITIAL = 10_000.0
DCA_DAY = 1  # day of month
DCA_MONTHS = 72  # cap on number of buy events
COMMISSION = 0.0004
SLIPPAGE = 0.0002
BARS_PER_YEAR = 365


def _z(s: pd.Series, win: int) -> pd.Series:
    return (s - s.rolling(win).mean()) / (s.rolling(win).std() + 1e-12)


def _pctl(s: pd.Series, win: int) -> pd.Series:
    return s.rolling(win, min_periods=int(win * 0.3)).rank(pct=True)


def get_dca_dates(idx: pd.DatetimeIndex):
    """First trading day of each month."""
    months = idx.to_series().resample("1ME").first()
    return [d for d in months if pd.notna(d) and d in idx]


def backtest_sized_dca(prices: pd.Series, sizes: pd.Series,
                        dca_dates, base_per_event: float = 200.0,
                        capital: float = INITIAL) -> dict:
    """DCA at dca_dates, size = sizes[date] * base_per_event.
    Hold all purchases until end. No exits.
    """
    cash = capital
    holdings = []  # list of (date, btc_qty)
    eq = []
    for dt in prices.index:
        if dt in dca_dates:
            mult = float(sizes.loc[dt]) if dt in sizes.index else 1.0
            usd = base_per_event * mult
            if cash >= usd > 0:
                px = prices.loc[dt] * (1 + SLIPPAGE)
                btc = usd / px
                comm = usd * COMMISSION
                cash -= (usd + comm)
                holdings.append((dt, btc, px))
        # mark equity
        e = cash + sum(b * prices.loc[dt] for _, b, _ in holdings)
        eq.append((dt, e))
    eq_df = pd.DataFrame(eq, columns=["dt", "eq"]).set_index("dt")

    # Apply final exit cost on remaining holdings
    final_btc = sum(b for _, b, _ in holdings)
    if final_btc > 0:
        final_px = prices.iloc[-1] * (1 - SLIPPAGE)
        gross = final_btc * final_px
        comm = gross * COMMISSION
        final_eq = cash + (gross - comm)
    else:
        final_eq = cash
    eq_df.iloc[-1, 0] = final_eq

    rets = eq_df["eq"].pct_change().dropna()
    sh = rets.mean() / (rets.std() + 1e-12) * np.sqrt(BARS_PER_YEAR) if rets.std() > 0 else 0
    total = (final_eq / capital - 1) * 100
    rm = eq_df["eq"].cummax()
    mdd = ((eq_df["eq"] - rm) / rm).min() * 100
    return {
        "sharpe": float(sh), "total_pct": float(total), "mdd_pct": float(mdd),
        "n_purchases": len(holdings),
        "final_eq": float(final_eq),
        "equity": eq_df,
    }


def make_sizes_v2a_linear(onc, idx, alpha=0.5):
    """size = max(0.1, 1 - alpha * MVRV_Z_normalized).
    MVRV_Z normalized to [-1,1] approx via sigmoid of z-score over 365d.
    """
    mvrv_z = _z(onc["btc_mvrv_z_score"], 365)
    sizes = (1.0 - alpha * np.tanh(mvrv_z / 2)).clip(lower=0.1, upper=2.0)
    return sizes.reindex(idx, method="ffill").fillna(1.0)


def make_sizes_v2b_quintile(onc, idx, sizes_by_q=(1.5, 1.2, 1.0, 0.7, 0.4)):
    """5-bucket on rolling 365d MVRV-Z percentile. Lower percentile -> bigger size."""
    pct = _pctl(onc["btc_mvrv_z_score"], 365)
    bucket = pd.cut(pct, bins=[-0.01, 0.2, 0.4, 0.6, 0.8, 1.01],
                    labels=False).astype(float)
    sizes = pd.Series(np.nan, index=onc.index)
    for q in range(5):
        sizes[bucket == q] = sizes_by_q[q]
    return sizes.reindex(idx, method="ffill").fillna(1.0)


def make_sizes_v2c_voltarget(onc, btc, idx, target_vol_ann=0.50,
                              cap=2.0, floor=0.2):
    """size scales with inverse volatility; on-chain MVRV-extreme override."""
    rets = btc["close"].pct_change()
    realized_vol = rets.rolling(30).std() * np.sqrt(365)
    base_size = (target_vol_ann / (realized_vol + 1e-6)).clip(lower=floor, upper=cap)
    # MVRV override: top 10% percentile -> halve size; bottom 10% -> 1.5x
    pct = _pctl(onc["btc_mvrv_z_score"], 365)
    override = pd.Series(1.0, index=base_size.index)
    override[pct > 0.90] = 0.5
    override[pct < 0.10] = 1.5
    sizes = base_size * override
    return sizes.reindex(idx, method="ffill").fillna(1.0).clip(lower=floor, upper=cap)


def random_size_control(idx, dca_dates, mean=1.0, std=0.4, seed=0):
    """Random sizes drawn from N(mean, std), clipped to [0.2, 2.0]."""
    rng = np.random.default_rng(seed)
    sizes = pd.Series(np.nan, index=idx)
    for d in dca_dates:
        sizes.loc[d] = float(np.clip(rng.normal(mean, std), 0.2, 2.0))
    return sizes.ffill().fillna(1.0)


def main():
    print("=" * 70)
    print("v2 SUB 2 — Sizing Modulator")
    print("=" * 70)
    btc, onc = load_aligned("1D")
    prices = btc["close"]
    dca_dates = get_dca_dates(btc.index)
    print(f"  Period {btc.index[0].date()} -> {btc.index[-1].date()}")
    print(f"  Total DCA dates: {len(dca_dates)} (~monthly)")

    # Constant-size baseline (Gate C)
    const_sizes = pd.Series(1.0, index=btc.index)
    base_const = backtest_sized_dca(prices, const_sizes, dca_dates)
    print(f"\n  CONSTANT-SIZE DCA: Sharpe {base_const['sharpe']:+.3f}  "
          f"Total {base_const['total_pct']:+.1f}%  MDD {base_const['mdd_pct']:+.2f}%  "
          f"N {base_const['n_purchases']}")

    # Buy-and-hold reference
    bh = buy_and_hold_metrics(prices)
    print(f"  BUY-AND-HOLD:      Sharpe {bh['sharpe']:+.3f}  "
          f"Total {bh['total_pct']:+.1f}%  MDD {bh['mdd_pct']:+.2f}%")

    rows = []
    print("\n[V2a LINEAR sizing — continuous MVRV-Z dampening]")
    for alpha in [0.3, 0.5, 0.7]:
        s = make_sizes_v2a_linear(onc, btc.index, alpha=alpha)
        r = backtest_sized_dca(prices, s, dca_dates)
        delta_const = r["sharpe"] - base_const["sharpe"]
        print(f"  alpha={alpha}: Sharpe {r['sharpe']:+.3f}  Total {r['total_pct']:+.1f}%  "
              f"MDD {r['mdd_pct']:+.2f}%  delta_const {delta_const:+.3f}")
        rows.append({"variant": f"v2a_alpha{alpha}", **{k: v for k, v in r.items() if k != "equity"},
                     "delta_const": delta_const})

    print("\n[V2b QUINTILE sizing]")
    quintile_specs = [
        ("aggressive", (1.5, 1.2, 1.0, 0.7, 0.4)),
        ("moderate", (1.3, 1.1, 1.0, 0.85, 0.6)),
        ("conservative", (1.1, 1.05, 1.0, 0.95, 0.85)),
    ]
    for name, qsizes in quintile_specs:
        s = make_sizes_v2b_quintile(onc, btc.index, sizes_by_q=qsizes)
        r = backtest_sized_dca(prices, s, dca_dates)
        delta_const = r["sharpe"] - base_const["sharpe"]
        print(f"  {name}: Sharpe {r['sharpe']:+.3f}  Total {r['total_pct']:+.1f}%  "
              f"MDD {r['mdd_pct']:+.2f}%  delta_const {delta_const:+.3f}")
        rows.append({"variant": f"v2b_{name}", **{k: v for k, v in r.items() if k != "equity"},
                     "delta_const": delta_const})

    print("\n[V2c VOL-TARGET + MVRV override]")
    for tv in [0.40, 0.60, 0.80]:
        s = make_sizes_v2c_voltarget(onc, btc, btc.index, target_vol_ann=tv)
        r = backtest_sized_dca(prices, s, dca_dates)
        delta_const = r["sharpe"] - base_const["sharpe"]
        print(f"  target_vol={tv}: Sharpe {r['sharpe']:+.3f}  Total {r['total_pct']:+.1f}%  "
              f"MDD {r['mdd_pct']:+.2f}%  delta_const {delta_const:+.3f}")
        rows.append({"variant": f"v2c_tv{tv}", **{k: v for k, v in r.items() if k != "equity"},
                     "delta_const": delta_const})

    # Random control: 20 random size modulators
    print("\n[GATE B — Random size modulator (20 seeds)]")
    rand_sharpes = []
    for seed in range(20):
        rs = random_size_control(btc.index, dca_dates, mean=1.0, std=0.4, seed=seed)
        r = backtest_sized_dca(prices, rs, dca_dates)
        rand_sharpes.append(r["sharpe"])
    rand_arr = np.array(rand_sharpes)
    print(f"  Random size mod: Sharpe {rand_arr.mean():+.3f} ± {rand_arr.std():.3f}")

    # z-score for each candidate
    print("\n[GATE B z-scores]")
    for row in rows:
        z = (row["sharpe"] - rand_arr.mean()) / (rand_arr.std() + 1e-12)
        row["z_vs_random"] = float(z)
        passed = "PASS" if z >= 1.96 else ("ONE-TAIL" if z >= 1.65 else "FAIL")
        print(f"  {row['variant']:<25} z={z:+.2f}  [{passed}]")

    # Save
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "sub2_sizing_results.csv", index=False)
    print(f"\nSaved: {OUT_DIR}/sub2_sizing_results.csv")

    # Best by sharpe
    best = df.loc[df["sharpe"].idxmax()]
    print(f"\nBEST variant: {best['variant']}  Sharpe {best['sharpe']:+.3f}  "
          f"z {best['z_vs_random']:+.2f}")

    # Summary table to MD
    rep = OUT_DIR / "SUB2_REPORT.md"
    lines = ["# Sub 2 — Position Sizing Modulator Results",
             "",
             f"## Baselines (period {btc.index[0].date()} -> {btc.index[-1].date()})",
             f"- CONST DCA (n={base_const['n_purchases']}): Sharpe **{base_const['sharpe']:+.3f}**, "
             f"Total {base_const['total_pct']:+.1f}%, MDD {base_const['mdd_pct']:+.2f}%",
             f"- BUY-AND-HOLD: Sharpe {bh['sharpe']:+.3f}, Total {bh['total_pct']:+.1f}%, "
             f"MDD {bh['mdd_pct']:+.2f}%",
             f"- RANDOM size modulator (n=20 seeds): Sharpe {rand_arr.mean():+.3f} ± {rand_arr.std():.3f}",
             "",
             "## Variants",
             "| Variant | Sharpe | Total% | MDD% | dConst | z vs random | Gate B |",
             "|---|---|---|---|---|---|---|"]
    for row in rows:
        z = row["z_vs_random"]
        gate = "PASS" if z >= 1.96 else ("ONE-TAIL" if z >= 1.65 else "FAIL")
        lines.append(f"| {row['variant']} | {row['sharpe']:+.3f} | {row['total_pct']:+.1f} | "
                     f"{row['mdd_pct']:+.2f} | {row['delta_const']:+.3f} | "
                     f"{z:+.2f} | {gate} |")
    lines += ["",
              f"## Best variant: **{best['variant']}**",
              f"- Sharpe **{best['sharpe']:+.3f}**, z = **{best['z_vs_random']:+.2f}**",
              "",
              "## Verdict",
              ""]
    sig_count = sum(1 for r in rows if r["z_vs_random"] >= 1.96)
    if sig_count >= 1:
        lines.append(f"**{sig_count} variant(s) PASS Gate B (z≥1.96)** — sizing alpha is real.")
    else:
        lines.append("**No variant passes Gate B.** Sizing modulation does not add factor alpha vs random size jitter.")
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
