"""Centralized loader for BTC on-chain CSV + spot price."""
from __future__ import annotations
import os
from pathlib import Path
import pandas as pd
import numpy as np

DATA_DIR = Path(r"C:\Users\Ray\Documents\Python\Historical data")
ONC_FP = DATA_DIR / "btc_12_metrics_1h_with_24h_filled.csv"
SSR_FP = DATA_DIR / "btc_ssr_1h.csv"
BTC_OHLCV_FP = DATA_DIR / "BTC_USDT-1h.csv"

METRIC_COLS = [
    "btc_mvrv_z_score",
    "btc_sopr_adjusted",
    "btc_realized_cap_usd",
    "btc_realized_price_usd",
    "btc_exchange_netflow",
    "btc_cdd",
    "btc_reserve_risk",
    "btc_ssr",
    "btc_perp_open_interest_usd",
    "btc_nupl_account_based",
    "btc_lth_supply",
    "btc_sth_supply",
]


def load_onchain_1h() -> pd.DataFrame:
    """Load all 12 metrics aligned to 1h timestamp grid."""
    onc = pd.read_csv(ONC_FP, parse_dates=["datetime_utc"]).set_index("datetime_utc").sort_index()
    if onc.index.tz is not None:
        onc.index = onc.index.tz_localize(None)
    ssr = pd.read_csv(SSR_FP, parse_dates=["datetime_utc"]).set_index("datetime_utc").sort_index()
    if ssr.index.tz is not None:
        ssr.index = ssr.index.tz_localize(None)
    onc["btc_ssr"] = ssr["btc_ssr"].reindex(onc.index)
    onc = onc[~onc.index.duplicated(keep="first")]
    return onc


def load_btc_price_1h() -> pd.DataFrame:
    """Load BTC OHLCV at 1h."""
    df = pd.read_csv(BTC_OHLCV_FP, parse_dates=["timestamp"]).set_index("timestamp").sort_index()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    return df[~df.index.duplicated(keep="first")]


def load_aligned() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (onchain, btc) DataFrames sharing the same index."""
    onc = load_onchain_1h()
    btc = load_btc_price_1h()
    common = onc.index.intersection(btc.index)
    onc = onc.reindex(common)
    btc = btc.reindex(common)
    return onc, btc
