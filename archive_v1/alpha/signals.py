"""Standalone alpha generators (V1 single-factor, V2 ICIR-weighted, V3 pillar,
V4 regime-conditional, V5 ML-stacked).

All generators take a factor DataFrame + factor metadata, return a Series of
target_position ∈ {-1, 0, +1} indexed on the factor timestamp."""
from __future__ import annotations
import json
from typing import Dict, List, Tuple
import numpy as np
import pandas as pd


def normalize(s: pd.Series, win_h: int = 90 * 24) -> pd.Series:
    """Rolling z-score for normalization (no look-ahead — uses .shift(1) caller)."""
    m = s.rolling(win_h, min_periods=int(win_h * 0.3)).mean()
    sd = s.rolling(win_h, min_periods=int(win_h * 0.3)).std()
    return (s - m) / (sd + 1e-12)


# ============================================================
# V1 — single best factor
# ============================================================

def v1_single_best(factors: pd.DataFrame, best_factor: str, ic_sign: int,
                   z_long: float = -1.0, z_short: float = 1.0,
                   normalize_win: int = 90 * 24) -> pd.Series:
    """Use the highest-ICIR factor.
    ic_sign = +1 means high factor predicts positive return → long when high.
    ic_sign = -1 means high factor predicts negative return → short when high.
    z_long/z_short: thresholds in z-score space (with sign applied).
    """
    f = factors[best_factor]
    z = normalize(f, normalize_win).shift(1)
    if ic_sign > 0:
        long_sig = (z > z_short).astype(int)   # high positive z → long
        short_sig = -(z < z_long).astype(int)  # very negative z → short
    else:
        long_sig = (z < z_long).astype(int)
        short_sig = -(z > z_short).astype(int)
    return (long_sig + short_sig).rename("target")


# ============================================================
# V2 — ICIR-weighted ensemble
# ============================================================

def v2_icir_weighted(factors: pd.DataFrame,
                     factor_specs: List[Tuple[str, float, int]],
                     z_thr: float = 1.0,
                     normalize_win: int = 90 * 24) -> pd.Series:
    """factor_specs: list of (factor_name, ICIR, ic_sign).
    alpha = sum_i ICIR_i * sign(IC_i) * zscore(factor_i_t)
    target = +1 if alpha > z_thr; -1 if alpha < -z_thr; 0 otherwise.
    """
    parts = []
    for name, icir, sign in factor_specs:
        if name not in factors.columns:
            continue
        z = normalize(factors[name], normalize_win)
        parts.append(abs(icir) * sign * z)
    if not parts:
        return pd.Series(0, index=factors.index, name="target")
    alpha = sum(parts).shift(1)
    target = pd.Series(0, index=alpha.index, dtype=int)
    target[alpha > z_thr] = 1
    target[alpha < -z_thr] = -1
    return target.rename("target")


# ============================================================
# V3 — pillar count (silent-bottom V3 proven design)
# ============================================================

def v3_pillar_count(factors: pd.DataFrame,
                    pillars: Dict[str, List[Tuple[str, int, str]]],
                    K_long: int = 3,
                    K_short: int = 3,
                    z_thr: float = 1.0,
                    normalize_win: int = 90 * 24) -> pd.Series:
    """pillars: dict of pillar_name -> list of (factor_name, ic_sign, direction)
    where direction is "bullish" or "bearish".
    A pillar fires LONG if any of its bullish-side factors' z exceeds threshold
    in the right direction. Same for SHORT.
    Trade if long_pillars >= K_long or short_pillars >= K_short.
    """
    long_fires = pd.DataFrame(index=factors.index)
    short_fires = pd.DataFrame(index=factors.index)
    for pname, members in pillars.items():
        # Combine member factors with OR
        long_or = pd.Series(False, index=factors.index)
        short_or = pd.Series(False, index=factors.index)
        for fname, sign, direction in members:
            if fname not in factors.columns:
                continue
            z = normalize(factors[fname], normalize_win)
            # If this factor is +IC (sign=+1), bullish side = z > z_thr (high → up)
            # If -IC (sign=-1), bullish side = z < -z_thr (low → up because high = down)
            if direction == "bullish":
                if sign > 0:
                    long_or |= (z > z_thr)
                else:
                    long_or |= (z < -z_thr)
            elif direction == "bearish":
                if sign > 0:
                    short_or |= (z < -z_thr)
                else:
                    short_or |= (z > z_thr)
        long_fires[pname] = long_or.astype(int)
        short_fires[pname] = short_or.astype(int)
    long_count = long_fires.sum(axis=1).shift(1)
    short_count = short_fires.sum(axis=1).shift(1)
    target = pd.Series(0, index=factors.index, dtype=int)
    target[long_count >= K_long] = 1
    target[short_count >= K_short] = -1
    # If both fire, prefer no trade (conflict)
    target[(long_count >= K_long) & (short_count >= K_short)] = 0
    return target.rename("target")


# ============================================================
# V4 — regime-conditional
# ============================================================

def v4_regime_conditional(factors: pd.DataFrame,
                          regime_factor: str,
                          long_factors: List[Tuple[str, float, int]],
                          short_factors: List[Tuple[str, float, int]],
                          z_thr: float = 1.0,
                          regime_top: float = 0.80,
                          regime_bottom: float = 0.20,
                          normalize_win: int = 90 * 24) -> pd.Series:
    """Use a regime gate (e.g., NUPL pctl) to decide direction:
       - top regime → only short alpha factors
       - bottom regime → only long alpha factors
       - middle → no trade
    """
    reg = factors[regime_factor].rolling(365 * 24, min_periods=90 * 24).rank(pct=True)
    is_top = (reg > regime_top)
    is_bottom = (reg < regime_bottom)

    # Build long alpha (when bottom)
    long_parts = []
    for name, icir, sign in long_factors:
        if name not in factors.columns:
            continue
        z = normalize(factors[name], normalize_win)
        long_parts.append(abs(icir) * sign * z)
    long_alpha = sum(long_parts) if long_parts else pd.Series(0, index=factors.index)

    short_parts = []
    for name, icir, sign in short_factors:
        if name not in factors.columns:
            continue
        z = normalize(factors[name], normalize_win)
        short_parts.append(abs(icir) * sign * z)
    short_alpha = sum(short_parts) if short_parts else pd.Series(0, index=factors.index)

    long_alpha = long_alpha.shift(1)
    short_alpha = short_alpha.shift(1)
    is_top = is_top.shift(1)
    is_bottom = is_bottom.shift(1)

    target = pd.Series(0, index=factors.index, dtype=int)
    target[is_bottom & (long_alpha > z_thr)] = 1
    target[is_top & (short_alpha < -z_thr)] = -1
    return target.rename("target")


# ============================================================
# V5 — ML-stacked (LightGBM)
# ============================================================

def v5_ml_stacked(factors: pd.DataFrame, btc_close: pd.Series,
                  selected_factors: List[str],
                  forward_horizon_h: int = 24,
                  is_split_pct: float = 0.7,
                  z_thr: float = 0.5) -> pd.Series:
    """Train LightGBM classifier on selected factors → P(forward return > 0).
    target = +1 if P > 0.5+z_thr*0.1; -1 if P < 0.5-z_thr*0.1.
    Trained on first 70% of data (IS); predicted on full set."""
    try:
        import lightgbm as lgb
    except ImportError:
        return pd.Series(0, index=factors.index, name="target")

    fwd = np.log(btc_close.shift(-forward_horizon_h) / btc_close)
    label = (fwd > 0).astype(int)
    feats = factors[selected_factors].copy()
    # Use shift(1) on features to avoid look-ahead at training time
    feats = feats.shift(1)

    df = pd.concat([feats, label.rename("y"), fwd.rename("fwd")], axis=1).dropna()
    n = len(df)
    split = int(n * is_split_pct)
    X_train = df.iloc[:split][selected_factors]
    y_train = df.iloc[:split]["y"]
    X_full = df[selected_factors]

    model = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05,
                                num_leaves=31, min_child_samples=50,
                                random_state=42, verbose=-1)
    model.fit(X_train, y_train)
    proba = pd.Series(model.predict_proba(X_full)[:, 1], index=df.index)
    proba = proba.reindex(factors.index)

    target = pd.Series(0, index=factors.index, dtype=int)
    target[proba > 0.5 + z_thr * 0.1] = 1
    target[proba < 0.5 - z_thr * 0.1] = -1
    return target.rename("target")
