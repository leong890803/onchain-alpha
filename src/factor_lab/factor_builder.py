"""Generate ~250+ candidate factors from 12 on-chain metrics.

Factor families:
  F1 — Levels (raw + log)
  F2 — Z-scores (rolling 30/90/180/365 days)
  F3 — Percentile ranks (rolling 90/365 days)
  F4 — Changes / momentum (1/6/24/72/168/720 hour lags)
  F5 — Smoothed / mean-reversion (EWMA + MA deviation)
  F6 — Term-structure spreads (short - long horizon)
  F7 — Cross-metric ratios + composite stress
  F8 — Cross-metric divergence
  F9 — Statistical transforms (HP, fractional diff)
"""
from __future__ import annotations
import numpy as np
import pandas as pd

# ============================================================
# F1 — LEVELS
# ============================================================

def f_level(s: pd.Series) -> pd.Series:
    return s


def f_log(s: pd.Series) -> pd.Series:
    pos = s.where(s > 0)
    return np.log(pos)


# ============================================================
# F2 — Z-SCORES
# ============================================================

def f_zscore(s: pd.Series, win_h: int) -> pd.Series:
    m = s.rolling(win_h, min_periods=int(win_h * 0.3)).mean()
    sd = s.rolling(win_h, min_periods=int(win_h * 0.3)).std()
    return (s - m) / (sd + 1e-12)


def f_robust_zscore(s: pd.Series, win_h: int) -> pd.Series:
    median = s.rolling(win_h, min_periods=int(win_h * 0.3)).median()
    mad = (s - median).abs().rolling(win_h, min_periods=int(win_h * 0.3)).median()
    return (s - median) / (1.4826 * mad + 1e-12)


# ============================================================
# F3 — PERCENTILE RANKS
# ============================================================

def f_pctl(s: pd.Series, win_h: int) -> pd.Series:
    return s.rolling(win_h, min_periods=int(win_h * 0.3)).rank(pct=True)


# ============================================================
# F4 — CHANGES / MOMENTUM
# ============================================================

def f_diff(s: pd.Series, lag_h: int) -> pd.Series:
    return s - s.shift(lag_h)


def f_pct_change(s: pd.Series, lag_h: int) -> pd.Series:
    return s.pct_change(lag_h)


def f_log_return(s: pd.Series, lag_h: int) -> pd.Series:
    pos = s.where(s > 0)
    return np.log(pos / pos.shift(lag_h))


def f_accel(s: pd.Series, lag_h: int) -> pd.Series:
    """2nd derivative — acceleration."""
    d1 = f_diff(s, lag_h)
    d2 = f_diff(d1, lag_h)
    return d2


# ============================================================
# F5 — SMOOTHED / MEAN-REVERSION
# ============================================================

def f_ewma(s: pd.Series, alpha: float) -> pd.Series:
    return s.ewm(alpha=alpha, adjust=False).mean()


def f_ma_deviation(s: pd.Series, win_h: int) -> pd.Series:
    """metric_t / MA_W - 1 — relative deviation from MA."""
    ma = s.rolling(win_h, min_periods=int(win_h * 0.3)).mean()
    return s / (ma + 1e-12) - 1.0


def f_revert_signal(s: pd.Series, win_h: int) -> pd.Series:
    """metric - MA(W) — raw deviation."""
    ma = s.rolling(win_h, min_periods=int(win_h * 0.3)).mean()
    return s - ma


# ============================================================
# F6 — TERM-STRUCTURE SPREADS
# ============================================================

def f_zscore_spread(s: pd.Series, win_short_h: int, win_long_h: int) -> pd.Series:
    return f_zscore(s, win_short_h) - f_zscore(s, win_long_h)


def f_pctl_spread(s: pd.Series, win_short_h: int, win_long_h: int) -> pd.Series:
    return f_pctl(s, win_short_h) - f_pctl(s, win_long_h)


def f_macd_style(s: pd.Series, fast_alpha: float, slow_alpha: float) -> pd.Series:
    return f_ewma(s, fast_alpha) - f_ewma(s, slow_alpha)


# ============================================================
# F7 — CROSS-METRIC RATIOS + COMPOSITE STRESS
# ============================================================

def f_ratio(s1: pd.Series, s2: pd.Series) -> pd.Series:
    return s1 / (s2 + 1e-12)


def f_zscore_product(s1: pd.Series, s2: pd.Series, win_h: int) -> pd.Series:
    """Composite stress: zscore(A) × zscore(B)."""
    return f_zscore(s1, win_h) * f_zscore(s2, win_h)


def f_zscore_diff(s1: pd.Series, s2: pd.Series, win_h: int) -> pd.Series:
    return f_zscore(s1, win_h) - f_zscore(s2, win_h)


# ============================================================
# F8 — CROSS-METRIC DIVERGENCE (vs price)
# ============================================================

def f_price_metric_divergence(price: pd.Series, metric: pd.Series, lag_h: int) -> pd.Series:
    """price.diff > 0 AND metric.diff < 0 → bearish divergence (negative value)."""
    p_change = price.pct_change(lag_h)
    m_change = metric.pct_change(lag_h)
    sign_disagree = (np.sign(p_change) != np.sign(m_change)).astype(int)
    magnitude = (p_change.abs() + m_change.abs()) / 2
    return sign_disagree * magnitude * np.sign(p_change)


# ============================================================
# F9 — STATISTICAL TRANSFORMS
# ============================================================

def f_fractional_diff(s: pd.Series, d: float = 0.5, win_h: int = 200) -> pd.Series:
    """Fractional differentiation (Lopez de Prado).
    Preserves memory while making series stationary."""
    weights = [1.0]
    for k in range(1, win_h):
        w = -weights[-1] * (d - k + 1) / k
        if abs(w) < 1e-5:
            break
        weights.append(w)
    weights = np.array(weights[::-1])  # newest at end
    s_arr = s.values.astype(float)
    out = np.full_like(s_arr, np.nan)
    L = len(weights)
    for i in range(L - 1, len(s_arr)):
        w_slice = s_arr[i - L + 1: i + 1]
        if not np.isnan(w_slice).any():
            out[i] = np.dot(weights, w_slice)
    return pd.Series(out, index=s.index)


def f_hurst_rolling(s: pd.Series, win_h: int = 90 * 24) -> pd.Series:
    """Hurst exponent estimator (rolling). Uses R/S statistic."""
    def hurst_one(arr):
        arr = np.asarray(arr)
        if len(arr) < 50 or np.isnan(arr).any():
            return np.nan
        N = len(arr)
        # cumulative deviations
        m = arr.mean()
        z = np.cumsum(arr - m)
        R = z.max() - z.min()
        S = arr.std() + 1e-12
        rs = R / S
        return np.log(rs) / np.log(N) if rs > 0 else np.nan
    return s.rolling(win_h, min_periods=int(win_h * 0.5)).apply(hurst_one, raw=True)


# ============================================================
# FACTOR REGISTRY — generate all candidate factors
# ============================================================

METRIC_COLS = [
    "btc_mvrv_z_score", "btc_sopr_adjusted",
    "btc_realized_cap_usd", "btc_realized_price_usd",
    "btc_exchange_netflow", "btc_cdd",
    "btc_reserve_risk", "btc_ssr",
    "btc_perp_open_interest_usd", "btc_nupl_account_based",
    "btc_lth_supply", "btc_sth_supply",
]

LOG_METRICS = {
    "btc_realized_cap_usd", "btc_realized_price_usd",
    "btc_perp_open_interest_usd",
}

# Audit found these metrics are DAILY-resolution forward-filled in our CSV.
# To prevent end-of-day look-ahead (the daily value at 00:00 UTC encodes
# end-of-day-D close info), shift them by +24h so that the value at hour H
# of day D reflects the metric as known at start of day D (= end of day D-1).
DAILY_FILLED_METRICS = {
    "btc_nupl_account_based",
    "btc_lth_supply",
    "btc_sth_supply",
}
DAILY_LEAK_GUARD_H = 24

ZSCORE_WINS = [30 * 24, 90 * 24, 180 * 24, 365 * 24]
PCTL_WINS = [90 * 24, 365 * 24]
DIFF_LAGS = [1, 6, 24, 72, 168, 720]
EWMA_ALPHAS = [0.05, 0.1, 0.3]
MA_DEV_WINS = [24 * 7, 24 * 30, 24 * 90]
SPREAD_PAIRS = [(30 * 24, 365 * 24), (24 * 7, 24 * 90)]


def build_factor_library(onc: pd.DataFrame, btc_close: pd.Series,
                          extras_only: bool = False) -> pd.DataFrame:
    """Build a wide DataFrame of factors. Each column = one factor."""
    factors = {}

    if not extras_only:
        for m in METRIC_COLS:
            if m not in onc.columns:
                continue
            s = onc[m]
            # Apply daily-leak guard: forward-shift daily-filled metrics by +24h
            if m in DAILY_FILLED_METRICS:
                s = s.shift(DAILY_LEAK_GUARD_H)
            # F1
            factors[f"{m}__level"] = f_level(s)
            if m in LOG_METRICS:
                factors[f"{m}__log"] = f_log(s)
            # F2
            for w in ZSCORE_WINS:
                factors[f"{m}__zscore_{w//24}d"] = f_zscore(s, w)
                factors[f"{m}__rzscore_{w//24}d"] = f_robust_zscore(s, w)
            # F3
            for w in PCTL_WINS:
                factors[f"{m}__pctl_{w//24}d"] = f_pctl(s, w)
            # F4
            for lag in DIFF_LAGS:
                factors[f"{m}__diff_{lag}h"] = f_diff(s, lag)
                factors[f"{m}__pctchg_{lag}h"] = f_pct_change(s, lag)
                if m in LOG_METRICS:
                    factors[f"{m}__logret_{lag}h"] = f_log_return(s, lag)
                # accel only at coarser lags to save compute
                if lag in [24, 72, 168]:
                    factors[f"{m}__accel_{lag}h"] = f_accel(s, lag)
            # F5
            for a in EWMA_ALPHAS:
                factors[f"{m}__ewma_{a}"] = f_ewma(s, a)
            for w in MA_DEV_WINS:
                factors[f"{m}__madev_{w//24}d"] = f_ma_deviation(s, w)
                factors[f"{m}__revert_{w//24}d"] = f_revert_signal(s, w)
            # F6
            for ws, wl in SPREAD_PAIRS:
                factors[f"{m}__zspread_{ws//24}d_{wl//24}d"] = f_zscore_spread(s, ws, wl)
                factors[f"{m}__pspread_{ws//24}d_{wl//24}d"] = f_pctl_spread(s, ws, wl)
            factors[f"{m}__macd_0.05_0.1"] = f_macd_style(s, 0.05, 0.1)
            factors[f"{m}__macd_0.1_0.3"] = f_macd_style(s, 0.1, 0.3)

    # F7 — cross-metric ratios + composite stress
    # Apply daily-leak guard for any daily-filled metric used here
    def _shifted(col):
        s = onc[col]
        if col in DAILY_FILLED_METRICS:
            return s.shift(DAILY_LEAK_GUARD_H)
        return s

    if "btc_lth_supply" in onc and "btc_sth_supply" in onc:
        factors["lth_to_sth_ratio"] = f_ratio(_shifted("btc_lth_supply"),
                                                _shifted("btc_sth_supply"))
    if "btc_mvrv_z_score" in onc and "btc_nupl_account_based" in onc:
        factors["mvrvz_minus_nupl_z180d"] = f_zscore_diff(
            onc["btc_mvrv_z_score"], _shifted("btc_nupl_account_based"), 180 * 24)
    if "btc_perp_open_interest_usd" in onc and "btc_realized_cap_usd" in onc:
        factors["oi_to_realized_cap"] = f_ratio(
            onc["btc_perp_open_interest_usd"], onc["btc_realized_cap_usd"])
    if "btc_sopr_adjusted" in onc and "btc_nupl_account_based" in onc:
        factors["sopr_minus_nupl_z180d"] = f_zscore_diff(
            onc["btc_sopr_adjusted"], _shifted("btc_nupl_account_based"), 180 * 24)
    if "btc_cdd" in onc and "btc_sopr_adjusted" in onc:
        factors["cdd_to_sopr_ratio"] = f_ratio(onc["btc_cdd"], onc["btc_sopr_adjusted"] + 1)
    if "btc_exchange_netflow" in onc and "btc_perp_open_interest_usd" in onc:
        factors["netflow_to_oi_z180d"] = f_zscore_diff(
            onc["btc_exchange_netflow"].abs(),
            onc["btc_perp_open_interest_usd"], 180 * 24)
    if "btc_perp_open_interest_usd" in onc and "btc_nupl_account_based" in onc:
        factors["oi_x_nupl_stress_z180d"] = f_zscore_product(
            onc["btc_perp_open_interest_usd"],
            _shifted("btc_nupl_account_based"), 180 * 24)
    if "btc_reserve_risk" in onc and "btc_lth_supply" in onc:
        factors["rr_x_lth_change_z180d"] = (
            f_zscore(onc["btc_reserve_risk"], 180 * 24)
            * f_diff(_shifted("btc_lth_supply"), 168)
        )
    if "btc_ssr" in onc and "btc_mvrv_z_score" in onc:
        factors["ssr_minus_mvrvz_z180d"] = f_zscore_diff(
            onc["btc_ssr"], onc["btc_mvrv_z_score"], 180 * 24)

    # F8 — divergence (price vs metric)
    for m in ["btc_sopr_adjusted", "btc_nupl_account_based",
              "btc_perp_open_interest_usd", "btc_lth_supply"]:
        if m in onc.columns:
            metric_s = _shifted(m)
            for lag in [24, 72, 168]:
                factors[f"{m}__pricediv_{lag}h"] = f_price_metric_divergence(
                    btc_close, metric_s, lag)

    # F9 — statistical transforms
    fdiff_targets = ["btc_perp_open_interest_usd", "btc_reserve_risk",
                     "btc_ssr", "btc_sopr_adjusted", "btc_nupl_account_based"]
    for m in fdiff_targets:
        if m in onc.columns:
            metric_s = _shifted(m)
            for d_param in [0.3, 0.5, 0.7]:
                factors[f"{m}__fdiff_d{d_param}"] = f_fractional_diff(
                    metric_s, d=d_param, win_h=200)

    df = pd.DataFrame(factors, index=onc.index)
    return df


if __name__ == "__main__":
    from data_loader import load_aligned
    onc, btc = load_aligned()
    print(f"On-chain: {onc.shape}, BTC: {btc.shape}")
    F = build_factor_library(onc, btc["close"])
    print(f"Factor library shape: {F.shape}")
    print(f"Total factors: {F.shape[1]}")
    print(F.iloc[-3:, :5])
