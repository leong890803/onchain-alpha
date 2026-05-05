"""Shared benchmarks for Gate B (random control) and Gate C (buy-and-hold)."""
from __future__ import annotations
import numpy as np
import pandas as pd


def buy_and_hold_metrics(prices: pd.Series, capital: float = 10_000.0,
                          fee_pct: float = 0.0004, slip_pct: float = 0.0002,
                          bars_per_year: int = 365) -> dict:
    """Buy at first bar close, hold to last. Apply 1 entry + 1 exit cost."""
    px0, pxN = prices.iloc[0], prices.iloc[-1]
    raw_ret = pxN / px0 - 1
    cost = 2 * (fee_pct + slip_pct)
    net_ret = (1 + raw_ret) * (1 - cost) - 1
    final_eq = capital * (1 + net_ret)
    daily_ret = prices.pct_change().dropna()
    sharpe = daily_ret.mean() / (daily_ret.std() + 1e-12) * np.sqrt(bars_per_year) if daily_ret.std() > 0 else 0
    cum = (1 + daily_ret).cumprod()
    rm = cum.cummax()
    mdd = ((cum - rm) / rm).min() * 100
    return {
        "total_pct": net_ret * 100,
        "sharpe": float(sharpe),
        "mdd_pct": float(mdd),
        "final_eq": float(final_eq),
    }


def random_control_z(strategy_sharpe: float, random_sharpes: np.ndarray) -> dict:
    """Compute z-score of strategy vs random distribution."""
    mu = float(np.mean(random_sharpes))
    sd = float(np.std(random_sharpes))
    z = (strategy_sharpe - mu) / (sd + 1e-12)
    # Two-tailed p-value approx
    from scipy.stats import norm
    p_two = 2 * (1 - norm.cdf(abs(z)))
    return {"mean_sharpe": mu, "std_sharpe": sd, "z": z, "p_two_tailed": p_two,
            "pass_95ci": z >= 1.96, "pass_one_tailed_95": z >= 1.65,
            "n_random": len(random_sharpes)}
