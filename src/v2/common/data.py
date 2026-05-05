"""Shared data loaders for v2 sub-projects.
Applies +24h shift to daily-filled metrics by default."""
from __future__ import annotations
from pathlib import Path
import pandas as pd
import numpy as np

DATA_DIR = Path(r"C:\Users\Ray\Documents\Python\Historical data")
ONC_FP = DATA_DIR / "btc_12_metrics_1h_with_24h_filled.csv"
SSR_FP = DATA_DIR / "btc_ssr_1h.csv"

DAILY_FILLED = {"btc_nupl_account_based", "btc_lth_supply", "btc_sth_supply"}


def load_btc_ohlcv(timeframe="1D"):
    df = pd.read_csv(DATA_DIR / "BTC_USDT-1h.csv", parse_dates=["timestamp"]).set_index("timestamp").sort_index()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df = df[~df.index.duplicated(keep="first")]
    if timeframe == "1h":
        return df
    return df.resample(timeframe).agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum"
    }).dropna()


def load_eth_ohlcv(timeframe="1D"):
    fp = DATA_DIR / "ETH_USDT-1h.csv"
    if not fp.exists():
        return None
    df = pd.read_csv(fp, parse_dates=["timestamp"]).set_index("timestamp").sort_index()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df = df[~df.index.duplicated(keep="first")]
    if timeframe == "1h":
        return df
    return df.resample(timeframe).agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum"
    }).dropna()


def load_sol_ohlcv(timeframe="1D"):
    fp = DATA_DIR / "SOL_USDT-1h.csv"
    if not fp.exists():
        return None
    df = pd.read_csv(fp, parse_dates=["timestamp"]).set_index("timestamp").sort_index()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df = df[~df.index.duplicated(keep="first")]
    if timeframe == "1h":
        return df
    return df.resample(timeframe).agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum"
    }).dropna()


def load_onchain(timeframe="1D", apply_daily_shift=True):
    """Load on-chain. Applies +24h shift to daily-filled metrics by default."""
    onc = pd.read_csv(ONC_FP, parse_dates=["datetime_utc"]).set_index("datetime_utc").sort_index()
    if onc.index.tz is not None:
        onc.index = onc.index.tz_localize(None)
    ssr = pd.read_csv(SSR_FP, parse_dates=["datetime_utc"]).set_index("datetime_utc").sort_index()
    if ssr.index.tz is not None:
        ssr.index = ssr.index.tz_localize(None)
    onc["btc_ssr"] = ssr["btc_ssr"].reindex(onc.index)
    onc = onc[~onc.index.duplicated(keep="first")]

    # Apply daily-shift fix (this lives in the loader to prevent forgetting)
    if apply_daily_shift:
        for col in DAILY_FILLED:
            if col in onc.columns:
                onc[col] = onc[col].shift(24)  # 24 hours = 1 day at 1h freq

    if timeframe == "1h":
        return onc
    if timeframe == "1D":
        return onc.resample("1D").last()
    if timeframe == "1W":
        return onc.resample("1W").last()
    if timeframe == "1ME":
        return onc.resample("1ME").last()
    return onc.resample(timeframe).last()


def load_aligned(timeframe="1D"):
    """Load BTC OHLCV + on-chain, aligned to common index."""
    btc = load_btc_ohlcv(timeframe)
    onc = load_onchain(timeframe)
    common = btc.index.intersection(onc.index)
    return btc.reindex(common), onc.reindex(common)


if __name__ == "__main__":
    btc, onc = load_aligned("1D")
    print(f"Daily: {btc.shape}, {onc.shape}, {btc.index[0]} -> {btc.index[-1]}")
    btc, onc = load_aligned("1W")
    print(f"Weekly: {btc.shape}, {onc.shape}")
    eth = load_eth_ohlcv("1D")
    print(f"ETH: {eth.shape if eth is not None else 'NONE'}")
    sol = load_sol_ohlcv("1D")
    print(f"SOL: {sol.shape if sol is not None else 'NONE'}")
