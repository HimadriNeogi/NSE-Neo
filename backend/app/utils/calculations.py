from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


def calculate_percentage_return(start_price: float, end_price: float) -> Optional[float]:
    """Return percentage return from start_price to end_price, or None if invalid."""
    if start_price is None or end_price is None or start_price <= 0:
        return None
    return round(((end_price - start_price) / start_price) * 100.0, 2)


def calculate_cagr(start_price: float, end_price: float, years: float) -> Optional[float]:
    """Return Compound Annual Growth Rate (%) over `years`, or None if inputs invalid."""
    if start_price <= 0 or end_price <= 0 or years <= 0:
        return None
    return round((((end_price / start_price) ** (1.0 / years)) - 1.0) * 100.0, 2)


def calculate_moving_average(prices: Sequence[float], window: int) -> Optional[float]:
    """Compute simple moving average over the trailing `window` closing prices."""
    if window <= 0 or len(prices) < window:
        return None
    slice_vals = prices[-window:]
    return round(sum(slice_vals) / window, 2)


def calculate_annualized_volatility(prices: Sequence[float], trading_days: int = 252) -> Optional[float]:
    """Compute annualized volatility (%) from daily closing prices."""
    if len(prices) < 2:
        return None
    daily_returns: List[float] = []
    for prev, curr in zip(prices[:-1], prices[1:]):
        if prev > 0:
            daily_returns.append((curr - prev) / prev)
    if len(daily_returns) < 2:
        return None
    mean = sum(daily_returns) / len(daily_returns)
    variance = sum((r - mean) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
    daily_std = math.sqrt(variance)
    return round(daily_std * math.sqrt(trading_days) * 100.0, 2)


def calculate_max_drawdown(prices: Sequence[float]) -> Optional[float]:
    """Compute maximum peak-to-trough drawdown (%) as a negative percentage (e.g., -18.5)."""
    if len(prices) < 2:
        return None
    peak = prices[0]
    max_dd = 0.0
    for price in prices:
        if price > peak:
            peak = price
        if peak > 0:
            dd = ((price - peak) / peak) * 100.0
            if dd < max_dd:
                max_dd = dd
    return round(max_dd, 2)


def calculate_52w_position(current_price: float, low_52w: float, high_52w: float) -> Dict[str, Optional[float]]:
    """Calculate relative position (0-100%) and distance from 52-week high and low."""
    if high_52w <= low_52w or low_52w <= 0 or current_price <= 0:
        return {
            "position_in_range_pct": None,
            "from_52w_high_pct": None,
            "from_52w_low_pct": None,
        }
    pos = ((current_price - low_52w) / (high_52w - low_52w)) * 100.0
    from_high = ((current_price - high_52w) / high_52w) * 100.0
    from_low = ((current_price - low_52w) / low_52w) * 100.0
    return {
        "position_in_range_pct": round(pos, 2),
        "from_52w_high_pct": round(from_high, 2),
        "from_52w_low_pct": round(from_low, 2),
    }


def normalize_to_base_100(series: List[Dict[str, Any]], price_key: str = "close") -> List[Dict[str, Any]]:
    """Compute cumulative percentage return series from first valid price for comparisons."""
    if not series:
        return []
    base = None
    out: List[Dict[str, Any]] = []
    for row in series:
        val = row.get(price_key)
        if val is None:
            continue
        val_f = float(val)
        if base is None:
            if val_f <= 0:
                continue
            base = val_f
        pct = round(((val_f - base) / base) * 100.0, 2)
        out.append({**row, "return_pct": pct})
    return out
