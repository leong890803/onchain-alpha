"""5-gate validation: IS/OOS + Walk-Forward + Bootstrap CI + Monte Carlo + alpha-decay."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)


def is_oos_split(target: pd.Series, btc: pd.DataFrame, backtest_fn,
                 split_pct: float = 0.70):
    n = len(btc)
    split = btc.index[int(n * split_pct)]
    is_target = target.loc[target.index <= split]
    is_btc = btc.loc[btc.index <= split]
    oos_target = target.loc[target.index > split]
    oos_btc = btc.loc[btc.index > split]
    is_res = backtest_fn(is_target, is_btc)
    oos_res = backtest_fn(oos_target, oos_btc)
    return {"is": is_res, "oos": oos_res, "split": split}


def walk_forward(target: pd.Series, btc: pd.DataFrame, backtest_fn, n_folds: int = 5):
    n = len(btc)
    fold = n // (n_folds + 1)
    rows = []
    for i in range(n_folds):
        s = btc.index[fold * (i + 1)]
        e = btc.index[min(fold * (i + 2), n - 1)]
        t = target.loc[(target.index >= s) & (target.index <= e)]
        b = btc.loc[(btc.index >= s) & (btc.index <= e)]
        res = backtest_fn(t, b)
        rows.append({"fold": i + 1, "test_start": s.date(), "test_end": e.date(),
                     "result": res})
    return rows


def bootstrap_ci(equity: pd.DataFrame, n_resamples: int = 1000,
                 block_h: int = 30 * 24, alpha: float = 0.05) -> dict:
    if equity.empty or len(equity) < block_h * 2:
        return {}
    rets = equity["equity"].pct_change().dropna().values
    n = len(rets)
    sh = np.empty(n_resamples)
    pn = np.empty(n_resamples)
    md = np.empty(n_resamples)
    bars_yr = 365 * 24
    s_yr = np.sqrt(bars_yr)
    for i in range(n_resamples):
        nb = int(np.ceil(n / block_h))
        starts = RNG.integers(0, n - block_h + 1, size=nb)
        idx = np.concatenate([np.arange(st, st + block_h) for st in starts])[:n]
        sample = rets[idx]
        sh[i] = sample.mean() / (sample.std() + 1e-12) * s_yr
        cum = np.cumprod(1.0 + sample)
        pn[i] = (cum[-1] - 1) * 100
        peak = np.maximum.accumulate(cum)
        md[i] = ((cum - peak) / peak).min() * 100
    return {
        "sharpe": (float(sh.mean()), float(np.percentile(sh, alpha/2*100)),
                   float(np.percentile(sh, (1-alpha/2)*100)),
                   float((sh > 0).mean())),
        "pnl": (float(pn.mean()), float(np.percentile(pn, alpha/2*100)),
                float(np.percentile(pn, (1-alpha/2)*100))),
        "mdd": (float(md.mean()), float(np.percentile(md, alpha/2*100)),
                float(np.percentile(md, (1-alpha/2)*100))),
    }


def monte_carlo_shuffle(trades: pd.DataFrame, n_resamples: int = 1000,
                        balance: float = 10_000.0, alpha: float = 0.05) -> dict:
    if trades is None or trades.empty:
        return {}
    pnl = trades["pnl_usd"].values
    n = len(pnl)
    md = np.empty(n_resamples)
    final = np.empty(n_resamples)
    for i in range(n_resamples):
        sample = pnl[RNG.permutation(n)]
        cum = np.cumsum(sample)
        peak = np.maximum.accumulate(cum)
        md[i] = (peak - cum).max() / balance * 100
        final[i] = cum[-1] / balance * 100
    return {
        "mdd_shuffle": (float(md.mean()), float(np.percentile(md, alpha/2*100)),
                        float(np.percentile(md, (1-alpha/2)*100))),
        "pnl_shuffle": (float(final.mean()), float(np.percentile(final, alpha/2*100)),
                        float(np.percentile(final, (1-alpha/2)*100))),
    }


def evaluate_gates(full_metrics, is_metrics, oos_metrics, wf_results,
                    ci, mc, baseline_sharpe: float = 0.0,
                    delta_required: float = 0.10,
                    sharpe_floor: float = 1.5,
                    pf_floor: float = 1.4,
                    trade_floor: int = 50) -> dict:
    pass_oos = (oos_metrics.get("sharpe", 0) > 0
                and oos_metrics.get("sharpe", 0) >= 0.5 * is_metrics.get("sharpe", 1e9))
    wf_sharpes = [r["result_metrics"]["sharpe"] for r in wf_results]
    pass_wf = (sum(s > 0 for s in wf_sharpes) >= len(wf_sharpes) * 0.6
               and (np.mean(wf_sharpes) > 0 if wf_sharpes else False))
    pass_ci = bool(ci and ci["sharpe"][1] > 0)
    pass_mc = bool(mc and mc["pnl_shuffle"][1] > 0)
    pass_trades = full_metrics.get("n_trades", 0) >= trade_floor
    pass_sharpe_floor = full_metrics.get("sharpe", 0) >= sharpe_floor
    pass_pf_floor = full_metrics.get("pf", 0) >= pf_floor
    pass_delta = (full_metrics.get("sharpe", 0) - baseline_sharpe) >= delta_required

    # Alpha decay: fold5 / fold1
    if len(wf_sharpes) >= 5 and wf_sharpes[0] > 0:
        decay_ratio = wf_sharpes[-1] / wf_sharpes[0]
    else:
        decay_ratio = np.nan
    pass_decay = bool(decay_ratio >= 0.5) if not np.isnan(decay_ratio) else False

    gates = {
        "is_oos": pass_oos,
        "walk_forward": pass_wf,
        "bootstrap_ci": pass_ci,
        "monte_carlo": pass_mc,
        "trade_count": pass_trades,
        "sharpe_floor": pass_sharpe_floor,
        "pf_floor": pass_pf_floor,
        "delta_sharpe": pass_delta,
        "alpha_decay": pass_decay,
    }
    all_pass = all(gates.values())
    if all_pass:
        verdict = "ADOPT"
    elif pass_ci and not pass_delta:
        verdict = "REJECT (no Sharpe lift)"
    elif pass_ci and pass_oos:
        verdict = "PROVISIONAL"
    else:
        verdict = "REJECT"
    return {"gates": gates, "verdict": verdict, "decay_ratio": decay_ratio}
